#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Inventory Clyth modules without deleting or rewriting them.

The explicit bootstrap_string module serves recovery. Native string operations
live in string. DMA retains its platform binding for volatile MMIO.
"""
import json
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1]
module_root = root / "module-src"
rows = []
for project_path in sorted(module_root.rglob("project.json")):
    module_dir = project_path.parent
    try:
        project = json.loads(project_path.read_text())
    except Exception as exc:
        print(f"error reading {project_path}: {exc}", file=sys.stderr)
        raise SystemExit(1)
    rel = module_dir.relative_to(module_root).as_posix()
    name = project.get("ProjectName", module_dir.name)
    build = project.get("Build") or {}
    classification = "vendor" if rel.startswith("vendor/") else "native"
    if module_dir.name == "bootstrap_string":
        classification = "bootstrap-compatibility"
    elif module_dir.name == "dma":
        classification = "native+platform-binding"
    elif any((module_dir / "c-binding" / "src").glob("*.c")) and classification == "native":
        classification = "native+platform-binding"
    rows.append({
        "path": rel,
        "name": name,
        "type": project.get("ProjectType", ""),
        "classification": classification,
        "build_tool": build.get("BuildTool", ""),
        "has_c_binding": any((module_dir / "c-binding" / "src").glob("*.c")),
        "outputs": project.get("Outputs", []),
        "targets": project.get("TargetArchitectures", []),
        "license": project.get("License", ""),
    })

if "--json" in sys.argv:
    print(json.dumps({"modules": rows}, indent=2))
else:
    print(f"{'MODULE':24} {'CLASS':28} {'BUILD':8} {'C-BIND':6} LICENSE")
    for r in rows:
        print(f"{r['name'][:24]:24} {r['classification'][:28]:28} {r['build_tool'][:8]:8} {str(r['has_c_binding']):6} {r['license']}")
    print("\nbootstrap-compatibility is retained for self-host/bootstrap users; native+platform-binding is a supported runtime module.")
