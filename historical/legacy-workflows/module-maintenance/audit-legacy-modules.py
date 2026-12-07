#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Audit Phase 3 compatibility-review modules without deleting them.

The report is intentionally structural: importers, public Clyth surface, C ABI
surface, and whether functionality has a native-language replacement today.
"""
from __future__ import annotations
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = {
    "string": ROOT / "module-src/runtime/string",
    "dma": ROOT / "module-src/runtime/dma",
}
IMPORT_RE = lambda name: re.compile(rf"(?m)^\s*import\s+{re.escape(name)}(?:\s|$)")
EXTERN_RE = re.compile(r"(?m)^\s*extern\s+C\s+([^\n]+)")
FUNC_RE = re.compile(r"(?m)^\s*(?:[A-Za-z_]\w*(?:\s*<[^>]+>)?(?:\s*\*)?\s+)+([A-Za-z_]\w*)\s*\([^\n{;]*\)\s*\{")


def source_files():
    for base in [ROOT / "compiler", ROOT / "module-src", ROOT / "sample-clyth-programs"]:
        if not base.exists():
            continue
        yield from base.rglob("*.clyth")


def main() -> int:
    print("Phase 3 legacy-module audit")
    for name, path in MODULES.items():
        src = path / "src" / f"{name}.clyth"
        text = src.read_text(encoding="utf-8") if src.exists() else ""
        importers = []
        rx = IMPORT_RE(name)
        for f in source_files():
            try: data = f.read_text(encoding="utf-8")
            except UnicodeDecodeError: continue
            if rx.search(data): importers.append(f.relative_to(ROOT).as_posix())
        externs = [m.group(1).strip() for m in EXTERN_RE.finditer(text)]
        funcs = [m.group(1) for m in FUNC_RE.finditer(text)]
        print(f"\n{name}:")
        print(f"  importers: {len(importers)}")
        for importer in importers[:24]: print(f"    - {importer}")
        if len(importers) > 24: print(f"    ... {len(importers)-24} more")
        print(f"  extern C declarations: {len(externs)}")
        print(f"  Clyth wrapper functions: {', '.join(funcs) if funcs else '(none)'}")
        if name == "string":
            print("  disposition: KEEP AS BOOTSTRAP COMPATIBILITY for V1")
            print("  rationale: canonical self-hosted compiler still imports bootstrap_string_* helpers widely")
        else:
            print("  disposition: KEEP AS SYSTEMS/PLATFORM MODULE for V1")
            print("  rationale: volatile MMIO semantics are not equivalent to ordinary native T* loads/stores")
    return 0

if __name__ == "__main__": raise SystemExit(main())
