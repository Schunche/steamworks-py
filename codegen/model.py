"""Load steam_api.json and answer type questions about it."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ARITH = {
    "bool", "char", "signed char", "unsigned char", "short", "unsigned short",
    "int", "unsigned int", "long", "unsigned long", "long long", "unsigned long long",
    "float", "double",
    "int8_t", "uint8_t", "int16_t", "uint16_t", "int32_t", "uint32_t", "int64_t", "uint64_t",
    "intptr_t", "uintptr_t", "size_t",
}
INTEGER = ARITH - {"bool", "float", "double"}

_ARRAY_RE = re.compile(r"^(.*?)\s*\[(\d+)\]$")


@dataclass
class TypeInfo:
    """Parsed C++ type: base name plus qualifiers."""
    base: str
    const: bool = False
    ptr: int = 0         # number of '*'
    ref: bool = False
    array: int = 0       # fixed array size for fields, 0 if not an array

    @staticmethod
    def parse(t: str) -> "TypeInfo":
        t = t.strip()
        m = _ARRAY_RE.match(t)
        if m:
            inner = TypeInfo.parse(m.group(1))
            inner.array = int(m.group(2))
            return inner
        ref = t.endswith("&")
        t = t.rstrip("&").strip()
        ptr = len(t) - len(t.rstrip("*"))
        t = t.rstrip("*").strip()
        const = t.startswith("const ")
        if const:
            t = t[len("const "):].strip()
        return TypeInfo(t, const, ptr, ref)


@dataclass
class Api:
    data: dict
    typedefs: dict[str, str] = field(default_factory=dict)
    enums: dict[str, dict] = field(default_factory=dict)
    structs: dict[str, dict] = field(default_factory=dict)
    callbacks: dict[str, dict] = field(default_factory=dict)
    interfaces: dict[str, dict] = field(default_factory=dict)
    bound_structs: set[str] = field(default_factory=set)  # filled by the emitter

    @classmethod
    def load(cls, path: Path) -> "Api":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        api = cls(d)
        api.typedefs = {t["typedef"]: t["type"] for t in d["typedefs"]}
        api.enums = {e["enumname"]: e for e in d["enums"]}
        api.structs = {s["struct"]: s for s in d["structs"]}
        api.callbacks = {s["struct"]: s for s in d["callback_structs"]}
        api.interfaces = {i["classname"]: i for i in d["interfaces"]}
        return api

    def resolve(self, name: str) -> str:
        seen = 0
        while name in self.typedefs and seen < 20:
            name = self.typedefs[name]
            seen += 1
        return name

    def is_integer(self, name: str) -> bool:
        return self.resolve(name) in INTEGER

    def value_kind(self, name: str) -> str | None:
        """Kind of a plain (non-pointer) type, or None if we can't bind it."""
        if name in self.enums:
            return "enum"
        if name == "CSteamID":
            return "steamid"
        if name == "CGameID":
            return "gameid"
        if self.resolve(name) in ARITH:
            return "arith"
        if name in self.bound_structs:
            return "struct"
        return None
