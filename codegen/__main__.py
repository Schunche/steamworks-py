"""python -m codegen --json <sdk>/public/steam/steam_api.json --out <dir> [--shards N]"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import docs as docs_mod
from .emit import generate
from .model import Api


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="codegen")
    ap.add_argument("--json", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--shards", type=int, default=1,
                    help="split the large generated files into this many .cpp files each (parallel builds)")
    a = ap.parse_args(argv)
    api = Api.load(a.json)
    docs = docs_mod.load(a.json.parent)  # comments from the same SDK's headers
    files, rep = generate(api, docs, max(1, a.shards))
    rep.note("docs", f"{len(docs.methods)} method, {len(docs.classes)} class/struct, {len(docs.enums)} enum docstrings")
    a.out.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        path = a.out / name
        # only rewrite when changed, so incremental builds stay incremental
        if not path.exists() or path.read_text(encoding="utf-8") != text:
            path.write_text(text, encoding="utf-8")
    (a.out / "codegen_report.txt").write_text(rep.render(), encoding="utf-8")
    if os.environ.get("STEAMWORKS_QUIET", "").lower() not in ("", "0", "false", "no"):
        return 0
    print(rep.render().split("\n\n")[0], file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
