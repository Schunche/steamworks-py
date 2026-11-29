"""Extract documentation comments from the user's own SDK headers.

The text is read from <sdk>/public/steam/*.h at build time and compiled into the extension (and so
into the .pyi stubs). We never ship it: it only ever exists in the user's build.

Handled forms:
  * `//` / `///` / `/* */` comment blocks directly above a declaration (no blank line in between),
  * a trailing `// comment` on the same line.
Targets: interface methods, interfaces, structs / callback structs and their fields, enums and enum values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

MAX_DOC = 6000

_JUNK = re.compile(r"^[\s\-=*_/#~]+$")
_CLASS = re.compile(r"^\s*class\s+(?:S_API\s+)?(\w+)\b[^;]*$")
_STRUCT = re.compile(r"^\s*struct\s+(?:S_API\s+)?(\w+)\s*(?::[^{]*)?\{?\s*$")
_ENUM = re.compile(r"^\s*enum\s+(?:class\s+)?(\w+)\s*(?::\s*[\w\s]+)?\{?\s*$")
_VIRTUAL = re.compile(r"^\s*virtual\s+[^()]*?\b(\w+)\s*\(")
_ENUM_VALUE = re.compile(r"^\s*(\w+)\s*(?:=\s*[^,/]+?)?\s*,?\s*(?://+\s*(.*))?$")
_FIELD = re.compile(r"^\s*(?:const\s+)?[\w:<>]+[\s\*&]+(\w+)\s*(?:\[[^\]]*\])?\s*(?:=[^;]*)?;\s*(?://+\s*(.*))?$")
_DEFINITION = re.compile(r"\b(?:struct|class)\s+(?:S_API\s+|STEAMNETWORKINGSOCKETS_INTERFACE\s+)?(\w+)\s*(?:final\s*)?(?::[^;{]*)?\{")
_TRAIL = re.compile(r"//+\s?(.*)$")


@dataclass
class Docs:
    methods: dict[str, str] = field(default_factory=dict)       # "ISteamUser::BLoggedOn"
    classes: dict[str, str] = field(default_factory=dict)       # interfaces and structs
    enums: dict[str, str] = field(default_factory=dict)
    enum_values: dict[str, str] = field(default_factory=dict)   # "EResult::k_EResultOK"
    fields: dict[str, str] = field(default_factory=dict)        # "SteamServersConnected_t::m_x"
    defined: set[str] = field(default_factory=set)              # structs/classes with a full definition

    def method(self, owner: str, name: str) -> str:
        return self.methods.get(f"{owner}::{name}", "")


def _clean_comment_line(line: str) -> str | None:
    s = line.strip()
    if s.startswith("///"):
        s = s[3:]
    elif s.startswith("//"):
        s = s[2:]
    elif s.startswith("/*"):
        s = s[2:]
    if s.endswith("*/"):
        s = s[:-2]
    s = s.strip()
    s = re.sub(r"^\*+\s?", "", s)
    if _JUNK.match(s) or not s:
        return ""
    return s


def _join(lines: list[str]) -> str:
    out: list[str] = []
    for ln in lines:
        c = _clean_comment_line(ln)
        if c is None:
            continue
        out.append(c)
    # drop leading/trailing blanks and collapse repeats
    text = "\n".join(out).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    # headers often mark lists with "Purpose:"; keep as is. Remove obvious doxygen markers.
    text = re.sub(r"^\s*(\\|@)(brief|note)\s*", "", text, flags=re.M)
    return text[:MAX_DOC]


def _is_comment(line: str) -> bool:
    s = line.strip()
    return s.startswith("//") or s.startswith("/*") or (s.startswith("*") and not s.startswith("*/"))


def parse_header(path: Path, docs: Docs) -> None:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return
    pending: list[str] = []
    in_block = False
    cur_class: str | None = None
    cur_struct: str | None = None
    cur_enum: str | None = None
    prev_virtual_doc = ""  # doc of the previous adjacent method, if it looks like a group header

    for raw in lines:
        s = raw.strip()
        if in_block:
            pending.append(raw)
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("/*") and "*/" not in s:
            in_block = True
            pending = pending if pending else []
            pending.append(raw)
            continue
        if _is_comment(raw):
            pending.append(raw)
            continue
        if not s:
            pending = []
            prev_virtual_doc = ""
            continue
        if re.match(r"^STEAM_[A-Z_]+\s*\(.*\)\s*$", s):  # annotation macro line: transparent
            continue
        if s.startswith("#") or s.startswith("STEAM_") and "(" not in s:
            pending = []
            continue

        doc = _join(pending)
        pending = []

        m = _ENUM.match(raw)
        if m and cur_enum is None:
            cur_enum = m.group(1)
            if doc:
                docs.enums[cur_enum] = doc
            if "}" in s:
                cur_enum = None
            continue
        if cur_enum:
            if s.startswith("}"):
                cur_enum = None
                continue
            m = _ENUM_VALUE.match(raw)
            if m and m.group(1) not in ("{",):
                d = doc or (m.group(2) or "").strip()
                if d:
                    docs.enum_values[f"{cur_enum}::{m.group(1)}"] = d
            continue

        m = _CLASS.match(raw)
        if m and not s.endswith(";") and m.group(1).startswith("ISteam"):
            cur_class = m.group(1)
            if doc:
                docs.classes[cur_class] = doc
            continue
        m = _STRUCT.match(raw)
        if m and not s.endswith(";"):
            cur_struct = m.group(1)
            if doc:
                docs.classes[cur_struct] = doc
            continue
        if s.startswith("};") or s == "}":
            cur_class = None if cur_struct is None else cur_class
            cur_struct = None
            continue

        if cur_class:
            m = _VIRTUAL.match(raw)
            if m:
                trailing = _TRAIL.search(raw)
                d = doc or (trailing.group(1).strip() if trailing else "") or prev_virtual_doc
                is_header = bool(doc) and "\n" not in doc and len(doc) < 50 and not doc.endswith(".")
                prev_virtual_doc = doc if is_header else (prev_virtual_doc if not doc else "")
                key = f"{cur_class}::{m.group(1)}"
                if d and key not in docs.methods:
                    docs.methods[key] = d
                continue
        if cur_struct:
            m = _FIELD.match(raw)
            if m:
                d = doc or (m.group(2) or "").strip()
                if d:
                    docs.fields[f"{cur_struct}::{m.group(1)}"] = d


def load(sdk_public_steam: Path) -> Docs:
    docs = Docs()
    for h in sorted(Path(sdk_public_steam).glob("*.h")):
        parse_header(h, docs)
        try:
            docs.defined.update(_DEFINITION.findall(h.read_text(encoding="utf-8", errors="replace")))
        except OSError:
            pass
    return docs


def cpp_literal(text: str) -> str:
    """A C++ raw string literal holding `text` (empty string if there is none)."""
    if not text:
        return ""
    tag = "swdoc"
    while f"){tag}\"" in text:
        tag += "x"
    return f'R"{tag}({text}){tag}"'
