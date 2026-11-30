"""Turn the parsed API into nanobind C++ source.

Generic rules (see README "API conventions"):
  * Names are the C++ names, 1:1. Overloads keep one Python name and dispatch
    on argument types (nanobind overloads).
  * Output pointer params are dropped from the arguments and returned; with a
    non-void return value the result is a tuple (ret, out1, out2, ...).
  * char* + capacity  -> capacity stays an argument, str is returned.
  * void* + capacity  -> capacity stays an argument, bytes are returned
    (trimmed to the "bytes written" out param when there is one).
  * const void* + size -> one bytes argument; size is filled in.
  * Anything else that can't be mapped is skipped and listed in the report.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import config
from .docs import Docs, cpp_literal
from .model import Api, TypeInfo


DOCS = Docs()  # set by generate(); documentation comments from the user's SDK headers


def _doc_arg(text: str) -> str:
    lit = cpp_literal(text)
    return f", {lit}" if lit else ""


class Unsupported(Exception):
    pass


@dataclass
class Report:
    lines: list[str] = field(default_factory=list)
    counts: dict[str, list[int]] = field(default_factory=dict)  # section -> [bound, skipped]

    def ok(self, section: str) -> None:
        self.counts.setdefault(section, [0, 0])[0] += 1

    def skip(self, section: str, what: str, why: str) -> None:
        self.counts.setdefault(section, [0, 0])[1] += 1
        self.lines.append(f"[{section}] skipped {what}: {why}")

    def note(self, section: str, what: str) -> None:
        self.lines.append(f"[{section}] note {what}")

    def render(self) -> str:
        head = [f"{k:<12} bound {v[0]:>4}  skipped {v[1]:>4}" for k, v in self.counts.items()]
        return "\n".join(head + [""] + self.lines) + "\n"


def cpp_value_type(api: Api, name: str) -> str:
    return name


_COUNT_NAME_RE2 = re.compile(r"(Count|Length|Num[A-Z]|Quantity)|^c[A-Z]|^n[A-Z]|^un[A-Z]")
_PREV_CNT_RE = re.compile(r"^(nOptions|nNumLanes)$")
_STRUCT_CNT_RE = re.compile(r"(Count|Length|Num[A-Z]|Quantity|Max|^nOptions$|^nLanes$)")
_COUNT_NAME_RE = re.compile(r"(Max|Sz$|Size$)|^cub[A-Z]")
_AMBIG_CNT_RE = re.compile(r"(Num[A-Z]|Count|Length|Quantity|Max|Sz$|Size$)")
_WRITTEN_RE = re.compile(r"^(pcb|pcub|pun)|written", re.IGNORECASE)


@dataclass
class Bound:
    decls: list[str] = field(default_factory=list)   # lambda parameter declarations
    args: list[str] = field(default_factory=list)    # nb::arg(...) specs
    pre: list[str] = field(default_factory=list)
    call: list[str] = field(default_factory=list)
    outs: list[str] = field(default_factory=list)    # expressions returned after the call
    pysig: list[str] = field(default_factory=list)   # for overload collision detection
    ret_len_buf: str | None = None
    call_names_out: set = field(default_factory=set)


def _is_byte_ptr(t: TypeInfo) -> bool:
    return t.ptr == 1 and not t.ref and t.base in ("void", "uint8", "unsigned char")


def bind_params(api: Api, key: str, params: list[dict]) -> Bound:
    ov = config.OVERRIDES.get(key, {})
    b = Bound()
    n = len(params)
    types = [TypeInfo.parse(p["paramtype"]) for p in params]
    names = [p["paramname"] for p in params]
    fixed_cap: dict[int, str] = {}
    hidden: dict[int, str] = {}  # param index -> C++ expression passed for it
    role: dict[int, str] = {}

    def is_int_val(j: int) -> bool:
        t = types[j]
        return j < n and t.ptr == 0 and not t.ref and api.is_integer(t.base)

    # Pass 1: buffers and their companion params.
    for i, (p, t) in enumerate(zip(params, types)):
        name = names[i]
        r = ov.get(name)
        nxt = i + 1 if i + 1 < n else None
        if r in ("in_bytes",) or (r is None and _is_byte_ptr(t) and t.const and nxt is not None
                                  and (is_int_val(nxt) or "buffer_count" in p)):
            if nxt is None or not is_int_val(nxt):
                raise Unsupported(f"{name}: in_bytes needs a following size param")
            role[i] = "in_bytes"
            hidden[nxt] = f"({types[nxt].base}){name}.size()"
        elif r in ("out_bytes", "out_bytes_ret_len") or (
                r is None and _is_byte_ptr(t) and not t.const and nxt is not None and is_int_val(nxt)):
            if nxt is None or not is_int_val(nxt):
                raise Unsupported(f"{name}: out_bytes needs a following capacity param")
            role[i] = r or "out_bytes"
            role[nxt] = f"cap:{i}"
        elif (t.const and t.ptr == 1 and not t.ref and i > 0 and is_int_val(i - 1)
              and _PREV_CNT_RE.search(names[i - 1]) and (api.value_kind(t.base) in ("arith", "enum", "struct"))
              and t.base not in ("char", "void") and "array_count" not in p):
            role[i] = "in_array_prev"
            if (i - 1) in hidden:  # shared count between several arrays: lengths must agree
                other = hidden[i - 1].split(")", 1)[1].rsplit(".size()", 1)[0]
                b.pre.append(f'if ({name}.size() != {other}.size()) '
                             f'throw nb::value_error("{name} and {other} must have the same length");')
            hidden[i - 1] = f"({types[i - 1].base}){name}.size()"
        elif "out_array_count" in p and not t.const and t.ptr == 1 and r is None:
            cnt = p["out_array_count"]
            if cnt in names or api.value_kind(t.base) is None:
                raise Unsupported(f"{name}: in/out array size '{cnt}'; needs a hand-written wrapper")
            role[i] = f"out_array:r"
            fixed_cap[i] = cnt
        elif (r or "").startswith("out_array") or (
                r is None and "array_count" not in p and nxt is not None and is_int_val(nxt)
                and not t.const and t.ptr == 1 and not t.ref
                and (api.value_kind(t.base) in ("arith", "enum", "steamid") and t.base not in ("char", "void"))
                and ("out_array_call" in p or _COUNT_NAME_RE.search(names[nxt]))):
            if nxt is None or not is_int_val(nxt):
                raise Unsupported(f"{name}: out_array needs a following count param")
            role[i] = r or "out_array"
            role[nxt] = f"cap:{i}"
        elif r == "out_string" or (r is None and t.base == "char" and t.ptr == 1 and not t.const and (
                "out_string_count" in p or (nxt is not None and is_int_val(nxt)))):
            cap = p.get("out_string_count")
            j = names.index(cap) if cap in names else nxt
            if j is None or not is_int_val(j):
                raise Unsupported(f"{name}: out_string needs a capacity param")
            role[i] = "out_string"
            role[j] = f"cap:{i}"

    # Pass 1b: bytes-written params for out buffers.
    for i in list(role):
        if role[i] != "out_bytes":
            continue
        for j in range(i + 1, n):
            t = types[j]
            if j in role or j in hidden:
                continue
            if (t.ptr == 1 or t.ref) and not t.const and api.is_integer(t.base) and _WRITTEN_RE.search(names[j]):
                role[j] = f"written:{i}"
                break

    # Pass 2: emit.
    for i, (p, t) in enumerate(zip(params, types)):
        name = names[i]
        r = role.get(i) or config.OVERRIDES.get(key, {}).get(name)
        if i in hidden:
            b.call.append(hidden[i])
            continue
        if r == "in_bytes":
            b.decls.append(f"nb::bytes {name}")
            b.args.append(f'nb::arg("{name}")')
            b.call.append(f"({'const ' if t.const else ''}{t.base} *){name}.c_str()")
            b.pysig.append("bytes")
            continue
        if r in ("out_bytes", "out_bytes_ret_len"):
            cap = names[i + 1]
            b.pre.append(f"std::vector<uint8> buf_{name}((size_t)std::max<long long>((long long){cap}, 0) + 1, 0);")
            b.call.append(f"({t.base} *)buf_{name}.data()")
            if r == "out_bytes_ret_len":
                b.ret_len_buf = name
            else:
                b.outs.append(f"OUTBUF:{name}:{cap}")
            continue
        if r == "in_array_prev":
            b.decls.append(f"std::vector<{t.base}> {name}")
            b.args.append(f'nb::arg("{name}")')
            b.call.append(f"(const {t.base} *){name}.data()")
            b.pysig.append(f"list[{t.base}]")
            continue
        if r and r.startswith("out_array"):
            cap = fixed_cap.get(i) or names[i + 1]
            expr = r.split(":", 1)[1] if ":" in r else f"(long long){cap}"
            b.pre.append(f"std::vector<{t.base}> arr_{name}((size_t)std::max<long long>((long long){cap}, 0));")
            b.call.append(f"arr_{name}.data()")
            b.outs.append(f"OUTARR:{name}:{expr}")
            b.call_names_out.add(name)
            continue
        if r == "out_string":
            b.pre.append(f"std::vector<char> buf_{name}((size_t)std::max<long long>((long long){_cap_of(role, names, i)}, 0) + 1, 0);")
            b.call.append(f"buf_{name}.data()")
            b.outs.append(f"swpy::to_str(buf_{name}.data(), buf_{name}.size())")
            continue
        if r and r.startswith("cap:"):
            b.decls.append(f"{t.base} {name}")
            b.args.append(f'nb::arg("{name}")')
            b.call.append(name)
            b.pysig.append("int")
            continue
        if r and r.startswith("written:"):
            buf = names[int(r.split(":")[1])]
            b.pre.append(f"{t.base} {name} = 0;")
            b.call.append(name if t.ref else f"&{name}")
            for k, o in enumerate(b.outs):
                if o.startswith(f"OUTBUF:{buf}:"):
                    b.outs[k] = o + f":{name}"
            # out-buffer may not be emitted yet if written comes first; handled at finish
            continue

        # array input: T* + array_count, or `const T *` followed by a count-like integer param
        implicit_cnt = (t.const and t.ptr == 1 and not t.ref and i + 1 < n and is_int_val(i + 1)
                        and api.value_kind(t.base) in ("arith", "enum", "steamid")
                        and t.base not in ("char", "void") and _COUNT_NAME_RE2.search(names[i + 1]))
        if t.ptr == 1 and not t.ref and ("array_count" in p or implicit_cnt or r == "in_array"):
            kind = api.value_kind(t.base)
            cnt = p.get("array_count") or (names[i + 1] if i + 1 < n else "")
            if kind is None or cnt not in names:
                raise Unsupported(f"{name}: array of {t.base}")
            j = names.index(cnt)
            if j < i:
                raise Unsupported(f"{name}: count param precedes the array")
            b.decls.append(f"std::vector<{t.base}> {name}")
            b.args.append(f'nb::arg("{name}")')
            b.call.append(f"({'const ' if t.const else ''}{t.base} *){name}.data()")
            b.pysig.append(f"list[{t.base}]")
            if j in hidden:  # several arrays share one count: lengths must agree
                other = hidden[j].split(")", 1)[1].rsplit(".size()", 1)[0]
                b.pre.append(f'if ({name}.size() != {other}.size()) '
                             f'throw nb::value_error("{name} and {other} must have the same length");')
            hidden[j] = f"({types[j].base}){name}.size()"
            continue

        if t.base == "SteamParamStringArray_t" and t.ptr == 1 and not t.ref:
            b.decls.append(f"std::optional<std::vector<std::string>> {name}")
            b.args.append(f'nb::arg("{name}").none()')
            b.pre.append(f"swpy::ParamStrings ps_{name}({name});")
            b.call.append(f"ps_{name}.ptr()")
            b.pysig.append("list[str]")
            continue
        if t.base == "char" and t.ptr == 2 and not t.const and not t.ref:
            b.pre.append(f"char *{name} = nullptr;")
            b.call.append(f"&{name}")
            b.outs.append(f"swpy::opt_str({name})")
            b.call_names_out.add(name)
            continue
        if t.base == "char" and t.const and t.ptr == 1 and not t.ref:
            b.decls.append(f"const char * {name}")
            b.args.append(f'nb::arg("{name}")')
            b.call.append(name)
            b.pysig.append("str")
            continue

        kind = api.value_kind(t.base)
        if kind is None:
            raise Unsupported(f"{name}: type '{p['paramtype']}'")
        if t.base == "char" and t.ptr == 1 and not t.const:
            raise Unsupported(f"{name}: char buffer without a capacity argument; needs a hand-written wrapper")
        if kind == "struct" and t.ptr == 1:
            for j in (i - 1, i + 1):
                if 0 <= j < n and is_int_val(j) and _STRUCT_CNT_RE.search(names[j]):
                    raise Unsupported(f"{name}: array of {t.base} (count '{names[j]}'); needs a hand-written wrapper")

        if t.ptr == 0 and not t.ref:
            b.decls.append(f"{t.base} {name}")
            b.args.append(f'nb::arg("{name}")')
            b.call.append(name)
            b.pysig.append(t.base if kind != "arith" else _py_arith(api, t.base))
        elif t.const and (t.ref or t.ptr == 1):
            if t.ref:
                b.decls.append(f"const {t.base} & {name}")
                b.args.append(f'nb::arg("{name}")')
                b.call.append(name)
            else:
                b.decls.append(f"const {t.base} * {name}")
                b.args.append(f'nb::arg("{name}").none()')
                b.call.append(name)
            b.pysig.append(t.base)
        elif not t.const and t.ptr == 1 and r is None and any(
                0 <= j < n and is_int_val(j) and _AMBIG_CNT_RE.search(names[j]) for j in (i + 1,)):
            raise Unsupported(f"{name}: pointer next to a count param; input or output array? "
                              f"set an override (in_array / out_array) in config.OVERRIDES")
        elif not t.const and (t.ref or t.ptr == 1) and (r in (None, "out")):
            b.pre.append(f"{t.base} {name}{{}};")
            b.call.append(name if t.ref else f"&{name}")
            b.outs.append(name)
            b.call_names_out.add(name)
        else:
            raise Unsupported(f"{name}: type '{p['paramtype']}'")

    # Finish out-buffers: trim to bytes-written if known.
    fixed = []
    for o in b.outs:
        if o.startswith("OUTBUF:"):
            parts = o.split(":")
            buf, cap = parts[1], parts[2]
            if len(parts) > 3:
                fixed.append(f"swpy::to_bytes(buf_{buf}, (long long){parts[3]}, (long long){cap})")
            else:
                fixed.append(f"swpy::to_bytes(buf_{buf}, (long long){cap}, (long long){cap})")
        elif o.startswith("OUTARR:"):
            _, buf, expr = o.split(":", 2)
            fixed.append(f"swpy::to_list(arr_{buf}, (long long)({expr}))")
        else:
            fixed.append(o)
    b.outs = fixed
    return b


def _cap_of(role: dict[int, str], names: list[str], i: int) -> str:
    for j, r in role.items():
        if r == f"cap:{i}":
            return names[j]
    raise Unsupported("capacity not found")


def _py_arith(api: Api, base: str) -> str:
    r = api.resolve(base)
    if r == "bool":
        return "bool"
    if r in ("float", "double"):
        return "float"
    return "int"


def return_expr(api: Api, rtype: str) -> tuple[str, str]:
    """(statement prefix to capture the call, expression to return) templates.

    The call expression replaces {call}.
    """
    t = TypeInfo.parse(rtype)
    if rtype == "void":
        return "{call};", ""
    if t.base == "char" and t.const and t.ptr == 1:
        return "auto r = swpy::opt_str({call});", "r"
    kind = api.value_kind(t.base)
    if kind and t.ptr == 0 and not t.ref:
        return "auto r = {call};", "r"
    if kind == "struct" and t.const and t.ptr == 1:
        return f"auto rp = {{call}}; std::optional<{t.base}> r; if (rp) r = *rp;", "r"
    raise Unsupported(f"return type '{rtype}'")


def emit_method(api: Api, self_type: str, owner: str, m: dict, rep: Report, section: str,
                sigs: dict[str, set[tuple]]) -> str | None:
    mname = m["methodname"]
    key = f"{owner}::{mname}"
    if key in config.EXCLUDE_METHODS:
        rep.skip(section, key, "excluded in config")
        return None
    if key in config.UNSUPPORTED and config.UNSUPPORTED_NEEDS.get(key) not in DOCS.defined:
        rep.counts.setdefault("unsupported", [0, 0])[1] += 1
        rep.lines.append(f"[unsupported] {key}: {config.UNSUPPORTED[key]}")
        return None
    if key in config.HAND_WRITTEN:
        rep.ok("hand-written")
        return None
    pyname = mname
    if mname.startswith("operator"):
        if mname == "operator==":
            pyname = "__eq__"
        else:
            rep.skip(section, key, "operator")
            return None
    try:
        b = bind_params(api, key, m["params"])
        cap_stmt, ret = return_expr(api, m["returntype"])
    except Unsupported as e:
        rep.skip(section, key, str(e))
        return None

    sig = tuple(b.pysig)
    first = sigs.setdefault("__first__", {})  # (pyname, sig) -> (def_string, parts, ret_type)
    collide = sig in sigs.setdefault(pyname, set())
    if collide and (pyname, sig) not in first:
        rep.skip(section, key, f"overload with identical Python signature {sig} (needs an override)")
        return None
    sigs[pyname].add(sig)

    call = f"self.{mname}({', '.join(b.call)})"
    if mname == "operator==":
        call = f"(self == {b.call[0]})"
    body = list(b.pre)
    body.append(cap_stmt.format(call=call))
    outs = list(b.outs)
    if b.ret_len_buf:
        buf = b.ret_len_buf
        cap = next(p["paramname"] for p in m["params"][1:]
                   if m["params"].index(p) == [q["paramname"] for q in m["params"]].index(buf) + 1)
        outs.insert(0, f"swpy::to_bytes(buf_{buf}, (long long)r, (long long){cap})")
    if ret and outs:
        body.append(f"return std::make_tuple({', '.join([ret] + outs)});")
    elif ret:
        body.append(f"return {ret};")
    elif len(outs) == 1:
        body.append(f"return {outs[0]};")
    elif outs:
        body.append(f"return std::make_tuple({', '.join(outs)});")
    params = ", ".join([f"{self_type} &self"] + b.decls)
    args = "".join(f", {a}" for a in b.args)
    inner = "\n            ".join(body)
    out_t = "|".join(m["params"][i]["paramtype"] for i in range(len(m["params"])) if
                     TypeInfo.parse(m["params"][i]["paramtype"]).ptr == 1 and
                     not TypeInfo.parse(m["params"][i]["paramtype"]).const and
                     m["params"][i]["paramname"] in b.call_names_out)
    if collide:
        return _merge_overloads(first, pyname, sig, self_type, params, args, body, out_t, rep, section, key)
    rep.ok(section)
    mdoc = DOCS.method(owner, mname)
    d = f'        .def("{pyname}", []({params}) {{\n            {inner}\n        }}{args}{_doc_arg(mdoc)})'
    first[(pyname, sig)] = (d, (params, args, body, out_t), None)
    return d


_FLOATISH = ("float", "double")


def _merge_overloads(first, pyname, sig, self_type, params, args, body, out_t, rep, section, key):
    """Two overloads that differ only in an output type (e.g. GetStat int32/float).

    Re-merged into one method taking `type=int` (or `float`, or a ctypes type) as a trailing argument.
    """
    d1, (p1, a1, b1, o1), merged = first[(pyname, sig)]
    if merged is not None or p1 != params or a1 != args:
        rep.skip(section, key, f"overload with identical Python signature {sig} (needs an override)")
        return None
    pair = {o1: b1, out_t: body}
    int_o = next((o for o in pair if not any(f in o for f in _FLOATISH)), None)
    flt_o = next((o for o in pair if any(f in o for f in _FLOATISH)), None)
    if len(pair) != 2 or int_o is None or flt_o is None:
        rep.skip(section, key, f"cannot merge overload with {sig}")
        return None

    def wrap(lines):
        out = []
        for l in lines:
            if l.lstrip().startswith("return std::make_tuple("):
                l = l.replace("return std::make_tuple(", "return nb::cast(std::make_tuple(", 1)[:-1] + ");"
            out.append(l)
        lines = out
        return "\n                ".join(lines)

    merged_def = (f'        .def("{pyname}", []({params}, nb::handle type) -> nb::object {{\n'
                  f'            int kind = swpy::type_kind(type);\n'
                  f'            if (kind == 1) {{\n                {wrap(pair[flt_o])}\n'
                  f'            }}\n            if (kind != 0)\n'
                  f'                throw nb::type_error("{pyname}: type must be int, float or a ctypes number type");\n'
                  f'            {{\n                {wrap(pair[int_o])}\n            }}\n'
                  f'        }}{a1}, nb::arg("type") = nb::borrow((PyObject *)&PyLong_Type){_doc_arg(DOCS.method(key.split("::")[0], pyname))})')
    first[(pyname, sig)] = (merged_def, (p1, a1, b1, o1), d1)
    rep.ok(section)
    rep.note(section, f"{key.split('::')[0]}::{pyname}: int/float overloads merged into {pyname}(..., type=int)")
    return merged_def


# --------------------------------------------------------------------------- fields

def field_getter(api: Api, f: dict, acc: str) -> tuple[str, bool] | None:
    """Return (getter body expression, settable) for a struct field, or None."""
    name = f["fieldname"]
    t = TypeInfo.parse(f["fieldtype"])
    if t.array:
        if t.base == "char":
            return f"swpy::to_str({acc}.{name}, {t.array})", False
        if t.base in ("uint8", "unsigned char"):
            return f"nb::bytes((const char *){acc}.{name}, {t.array})", False
        if api.value_kind(t.base) and t.ptr == 0:
            return f"std::vector<{t.base}>({acc}.{name}, {acc}.{name} + {t.array})", False
        return None
    if t.ptr or t.ref:
        return None
    kind = api.value_kind(t.base)
    if kind is None:
        return None
    return f"{acc}.{name}", kind != "struct"


def emit_struct(api: Api, s: dict, rep: Report, sigs_unused=None) -> str:
    name = s["struct"]
    lines = [f'    {{\n    auto cls = nb::class_<{name}>(m, "{name}"{_doc_arg(DOCS.classes.get(name, ""))});',
             f"    swpy::add_default_init<{name}>(cls);",
             f"    swpy::add_copy<{name}>(cls);"]
    for f in s["fields"]:
        if f"{name}.*" in config.EXCLUDE_FIELDS or f"{name}.{f['fieldname']}" in config.EXCLUDE_FIELDS:
            rep.skip("fields", f"{name}.{f['fieldname']}", "excluded in config")
            continue
        g = field_getter(api, f, "self")
        if g is None:
            rep.skip("fields", f"{name}.{f['fieldname']}", f"type '{f['fieldtype']}'")
            continue
        rep.ok("fields")
        expr, settable = g
        fn = f["fieldname"]
        t = TypeInfo.parse(f["fieldtype"])
        if settable:
            lines.append(f'    cls.def_prop_rw("{fn}", [](const {name} &self) {{ return {expr}; }}, '
                         f'[]({name} &self, {t.base} v) {{ self.{fn} = v; }}{_doc_arg(DOCS.fields.get(f"{name}::{fn}", ""))});')
        else:
            lines.append(f'    cls.def_prop_ro("{fn}", [](const {name} &self) {{ return {expr}; }}'
                         f'{_doc_arg(DOCS.fields.get(f"{name}::{fn}", ""))});')
    sigs: dict[str, set[tuple]] = {}
    meth = []
    for m in s.get("methods", []):
        out = emit_method(api, name, name, m, rep, "struct-meth", sigs)
        if out:
            meth.append(out)
    if meth:
        lines.append("    cls\n" + "\n".join(meth) + ";")
    lines.append("    }")
    return "\n".join(lines)


def emit_callback(api: Api, s: dict, rep: Report) -> tuple[str, str]:
    """Return (class binding code, converter function code)."""
    name = s["struct"]
    cstr = [f["fieldname"] for f in s["fields"] if TypeInfo.parse(f["fieldtype"]).base == "char"
            and TypeInfo.parse(f["fieldtype"]).ptr == 1]
    holder = f"swpy::CbHolder<{name}, {len(cstr)}>"
    lines = [f'    {{\n    auto cls = nb::class_<{holder}>(m, "{name}"{_doc_arg(DOCS.classes.get(name, ""))});',
             f'    cls.attr("k_iCallback") = (int){s["callback_id"]};',
             f'    cls.def("__repr__", [](nb::handle self) {{ return swpy::struct_repr(self); }});']
    fields_py = []
    for f in s["fields"]:
        fn = f["fieldname"]
        if fn in cstr:
            k = cstr.index(fn)
            lines.append(f'    cls.def_prop_ro("{fn}", [](const {holder} &self) {{ return self.s[{k}]; }}'
                         f'{_doc_arg(DOCS.fields.get(f"{name}::{fn}", ""))});')
            fields_py.append(fn)
            continue
        g = field_getter(api, f, "self.v")
        if g is None:
            rep.skip("cb-fields", f"{name}.{fn}", f"type '{f['fieldtype']}'")
            continue
        rep.ok("cb-fields")
        lines.append(f'    cls.def_prop_ro("{fn}", [](const {holder} &self) {{ return {g[0]}; }}'
                     f'{_doc_arg(DOCS.fields.get(f"{name}::{fn}", ""))});')
        fields_py.append(fn)
    flist = ", ".join(f'"{x}"' for x in fields_py)
    lines.append(f'    cls.attr("__fields__") = nb::make_tuple({flist});')
    lines.append("    }")
    conv = [f"static nb::object conv_{name}(const void *p) {{",
            f"    {holder} h{{*static_cast<const {name} *>(p)}};"]
    for k, fn in enumerate(cstr):
        conv.append(f"    h.s[{k}] = swpy::opt_str(h.v.{fn});")
    conv.append("    return nb::cast(std::move(h));\n}")
    return "\n".join(lines), "\n".join(conv)


# --------------------------------------------------------------------------- files

HEADER = """// GENERATED by codegen from steam_api.json. Do not edit.
#include "common.h"
"""


def _split(chunks: list, n: int, size) -> list[list]:
    """Split chunks into n contiguous groups of similar total size (order kept, groups may be empty)."""
    total = sum(size(c) for c in chunks) or 1
    groups: list[list] = [[] for _ in range(n)]
    acc = 0
    for c in chunks:
        k = min(n - 1, acc * n // total)
        groups[k].append(c)
        acc += size(c)
    return groups


def _sharded(files: dict[str, str], stem: str, fn: str, bodies: list[list[str]], pre: list[str] | None = None,
             extra: tuple[str, str, list[list[str]]] | None = None) -> None:
    """Write gen_<stem>_<k>.cpp shards, each with fn_<k>(m), and gen_<stem>.cpp calling them in order.

    The generated code is split so the compiler can build the pieces in parallel (MSVC builds one
    huge file on a single core). extra = (function name, parameter list, bodies) for a second
    function per shard, e.g. the callback converter registration."""
    n = len(bodies)
    decl, call, xdecl, xcall = [], [], [], []
    for k in range(n):
        out = [HEADER] + (pre[k:k + 1] if pre else []) + [f"void {fn}_{k}(nb::module_ &m) {{"] + bodies[k] + ["}\n"]
        decl.append(f"void {fn}_{k}(nb::module_ &m);")
        call.append(f"    {fn}_{k}(m);")
        if extra:
            xfn, xparams, xbodies = extra
            out += [f"void {xfn}_{k}({xparams}) {{"] + xbodies[k] + ["}\n"]
            xdecl.append(f"void {xfn}_{k}({xparams});")
            xcall.append(f"    {xfn}_{k}({', '.join(a.split()[-1].lstrip('&*') for a in xparams.split(','))});")
        files[f"gen_{stem}_{k}.cpp"] = "\n".join(out)
    top = [HEADER] + decl + xdecl + ["", f"void {fn}(nb::module_ &m) {{"] + call + ["}\n"]
    if extra:
        top += [f"void {extra[0]}({extra[1]}) {{"] + xcall + ["}\n"]
    files[f"gen_{stem}.cpp"] = "\n".join(top)


def generate(api: Api, docs: Docs | None = None, shards: int = 1) -> tuple[dict[str, str], Report]:
    global DOCS
    DOCS = docs or Docs()
    rep = Report()
    files: dict[str, str] = {}

    # ---- enums
    out = [HEADER, "void swpy_bind_enums(nb::module_ &m) {"]
    for name, e in api.enums.items():
        if name in config.EXCLUDE_ENUMS:
            rep.skip("enums", name, "excluded in config")
            continue
        out.append(f'    nb::enum_<{name}>(m, "{name}", nb::is_arithmetic(){_doc_arg(DOCS.enums.get(name, ""))})')
        for v in e["values"]:
            out.append(f'        .value("{v["name"]}", {v["name"]}{_doc_arg(DOCS.enum_values.get(f"{name}::{v["name"]}", ""))})')
        out.append("        .export_values();")
        rep.ok("enums")
    out.append("}\n")

    out.append("void swpy_bind_consts(nb::module_ &m) {")
    for c in api.data["consts"]:
        if c["constname"] in config.EXCLUDE_CONSTS:
            rep.skip("consts", c["constname"], "excluded in config")
            continue
        out.append(f'    m.attr("{c["constname"]}") = ({c["consttype"]})({c["constname"]});')
        rep.ok("consts")
    out.append("}\n")
    files["gen_enums.cpp"] = "\n".join(out)

    # ---- structs (two passes so struct-typed fields/params can refer to each other)
    api.bound_structs = {n for n in api.structs if n not in config.EXCLUDE_STRUCTS}
    chunks = []
    for name in sorted(api.bound_structs):
        chunks.append(emit_struct(api, api.structs[name], rep))
        rep.ok("structs")
    _sharded(files, "structs", "swpy_bind_structs", _split(chunks, shards, len))

    # ---- callbacks
    cbs = []
    seen_ids: dict[int, str] = {}
    for name, s in api.callbacks.items():
        if name in config.EXCLUDE_CALLBACKS:
            rep.skip("callbacks", name, "excluded in config")
            continue
        cid = s["callback_id"]
        gs_domain = cid in seen_ids  # same id reused by the game server domain
        if gs_domain:
            rep.note("callbacks", f"{name} shares id {cid} with {seen_ids[cid]}: registered for the game server pipe")
        else:
            seen_ids[cid] = name
        cls, conv = emit_callback(api, s, rep)
        reg = f"    {'gs' if gs_domain else 'r'}[{cid}] = swpy::Converter{{&conv_{name}, sizeof({name})}};"
        cbs.append((cls, conv, reg))
        rep.ok("callbacks")
    groups = _split(cbs, shards, lambda c: len(c[0]) + len(c[1]))
    _sharded(files, "callbacks", "swpy_bind_callbacks", [[c[0] for c in g] for g in groups],
             pre=["\n".join(c[1] for c in g) for g in groups],
             extra=("swpy_register_converters", "swpy::ConverterMap &r, swpy::ConverterMap &gs",
                    [[c[2] for c in g] for g in groups]))

    # ---- interfaces
    chunks = []
    for iname in config.INTERFACES:
        out = []
        itf = api.interfaces[iname]
        sigs: dict[str, set[tuple]] = {}
        meth = []
        for m in itf["methods"]:
            x = emit_method(api, iname, iname, m, rep, "methods", sigs)
            if not x:
                continue
            orig = next((v[2] for v in sigs.get("__first__", {}).values() if v[2] and v[0] == x), None)
            if orig in meth:
                meth[meth.index(orig)] = x  # replace the first overload with the merged method
            else:
                meth.append(x)
        out.append(f'    nb::class_<{iname}>(m, "{iname}"{_doc_arg(DOCS.classes.get(iname, ""))})')
        out.extend(meth)
        out[-1] += ";"
        for acc in itf.get("accessors", []):
            names_ = [acc["name"]]
            if acc["name"].endswith("_SteamAPI"):  # C++ users call SteamNetworkingSockets(); keep both
                names_.append(acc["name"][: -len("_SteamAPI")])
            for an in names_:
                out.append(f'    m.def("{an}", []() -> {iname} * {{ return {acc["name"]}(); }}, '
                           f'nb::rv_policy::reference, "Returns the {iname} interface, or None before init.");')
        chunks.append("\n".join(out))
        rep.ok("interfaces")
    _sharded(files, "interfaces", "swpy_bind_interfaces", _split(chunks, shards, len))
    return files, rep
