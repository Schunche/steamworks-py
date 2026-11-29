// Shared helpers for the hand-written core and the generated bindings.
#pragma once

#if defined(_MSC_VER)
#pragma warning(disable : 4996)  // deprecated Steam APIs are still bound 1:1
#else
#pragma GCC diagnostic ignored "-Wdeprecated-declarations"
#endif

#include <nanobind/nanobind.h>
#include <nanobind/stl/array.h>
#include <nanobind/stl/optional.h>
#include <nanobind/stl/string.h>
#include <nanobind/stl/tuple.h>
#include <nanobind/stl/vector.h>

#include <algorithm>
#include <array>
#include <cstring>
#include <optional>
#include <string>
#include <type_traits>
#include <unordered_map>
#include <vector>

#include <steam/steam_api.h>
#include <steam/steam_gameserver.h>
#include <steam/steamnetworkingfakeip.h>

namespace nb = nanobind;

namespace swpy {

// Decode a possibly unterminated char buffer as UTF-8 (invalid bytes replaced).
inline nb::str to_str(const char *p, size_t cap) {
    size_t n = 0;
    while (n < cap && p[n]) ++n;
    PyObject *o = PyUnicode_DecodeUTF8(p, (Py_ssize_t)n, "replace");
    if (!o) throw nb::python_error();
    return nb::steal<nb::str>(o);
}

inline std::optional<std::string> opt_str(const char *p) {
    if (!p) return std::nullopt;
    return std::string(p);
}

// Bytes from an output buffer, trimmed to the number of bytes written.
inline nb::bytes to_bytes(const std::vector<uint8> &buf, long long written, long long cap) {
    long long n = std::max(0LL, std::min({written, cap, (long long)buf.size()}));
    return nb::bytes((const char *)buf.data(), (size_t)n);
}

// Selector for merged int/float overloads: int, float, or a ctypes type
// (c_int32, c_int64, c_float, c_double, ...). Returns 0 = integer, 1 = floating, -1 = invalid.
inline int type_kind(nb::handle t) {
    if (t.is((PyObject *)&PyFloat_Type)) return 1;
    if (t.is((PyObject *)&PyLong_Type)) return 0;
    if (nb::hasattr(t, "_type_")) {
        nb::object c = t.attr("_type_");
        if (nb::isinstance<nb::str>(c)) {
            std::string code = nb::cast<std::string>(c);
            if (code == "f" || code == "d" || code == "g") return 1;
            if (code.size() == 1 && std::strchr("bBhHiIlLqQ", code[0])) return 0;
        }
    }
    return -1;
}

// Output array trimmed to the number of valid elements.
template <class T>
std::vector<T> to_list(const std::vector<T> &buf, long long n) {
    n = std::max(0LL, std::min(n, (long long)buf.size()));
    return std::vector<T>(buf.begin(), buf.begin() + n);
}

// A copied callback struct plus owned copies of its `const char *` fields,
// which are only valid during the callback itself.
template <class T, size_t NS>
struct CbHolder {
    T v;
    std::array<std::optional<std::string>, NS> s{};
};

template <class T, class C>
void add_default_init(C &cls) {
    if constexpr (std::is_default_constructible_v<T>) cls.def(nb::init<>());
}

template <class T, class C>
void add_copy(C &cls) {
    if constexpr (std::is_copy_constructible_v<T>) {
        cls.def("__copy__", [](const T &self) { return T(self); });
    }
}

// "Name(field=value, ...)" using the class's __fields__ tuple.
inline nb::str struct_repr(nb::handle self) {
    nb::handle tp = self.type();
    nb::object fields = nb::getattr(tp, "__fields__", nb::none());
    std::string out = nb::cast<std::string>(nb::getattr(tp, "__name__")) + "(";
    if (!fields.is_none()) {
        bool first = true;
        for (nb::handle f : fields) {
            if (!first) out += ", ";
            first = false;
            out += nb::cast<std::string>(f) + "=" +
                   nb::cast<std::string>(nb::repr(nb::getattr(self, f)));
        }
    }
    return nb::str((out + ")").c_str());
}

// list[str] | None -> SteamParamStringArray_t* (valid for the duration of the call).
struct ParamStrings {
    std::vector<std::string> strs;
    std::vector<const char *> ptrs;
    SteamParamStringArray_t arr{};
    bool has = false;
    explicit ParamStrings(const std::optional<std::vector<std::string>> &v) {
        if (!v) return;
        has = true;
        strs = *v;
        for (auto &x : strs) ptrs.push_back(x.c_str());
        arr.m_ppStrings = ptrs.data();
        arr.m_nNumStrings = (int32)ptrs.size();
    }
    SteamParamStringArray_t *ptr() { return has ? &arr : nullptr; }
};

struct Converter {
    nb::object (*fn)(const void *);
    size_t size;
};
using ConverterMap = std::unordered_map<int, Converter>;

}  // namespace swpy

// Implemented in generated sources.
void swpy_bind_enums(nb::module_ &m);
void swpy_bind_consts(nb::module_ &m);
void swpy_bind_structs(nb::module_ &m);
void swpy_bind_callbacks(nb::module_ &m);
void swpy_bind_interfaces(nb::module_ &m);
void swpy_bind_hooks(nb::module_ &m);   // function-pointer hooks, hooks.cpp
nb::object swpy_convert(int callback_id, const void *data, size_t size);  // callback struct -> Python
void swpy_bind_matchmaking(nb::module_ &m);  // matchmaking.cpp
void swpy_clear_matchmaking();
void swpy_clear_hooks();                // drop all hook handlers (at exit)
void swpy_drain_posted();               // run Python handlers queued from Steam threads
void swpy_bind_extras(nb::module_ &m);  // hand-written wrappers, extras.cpp
void swpy_register_converters(swpy::ConverterMap &r, swpy::ConverterMap &gs);
