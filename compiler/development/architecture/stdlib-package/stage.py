#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Stage an independent, reproducible source repository from the compiler maintenance inputs."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
spec = importlib.util.spec_from_file_location("target_library", HERE.parent / "target-library.py")
target = importlib.util.module_from_spec(spec)
spec.loader.exec_module(target)


def write_json(path, data):
    path.write_bytes((json.dumps(data, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode())


def stage(repo):
    repo = repo.resolve()
    if repo.exists():
        raise ValueError("choose a new package checkout directory")
    repo.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=repo.parent) as temp:
        inputs = Path(temp) / "inputs"
        target.prepare_inputs(ROOT, inputs)
        _, sources = target.target_sources(inputs)
    for name, data in sources.items():
        source = repo / "src" / name
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_bytes(data)
        adjacent = ROOT / "stdlib" / (name + ".license")
        if adjacent.is_file():
            shutil.copy2(adjacent, source.with_suffix(".clyth.license"))
        elif b"SPDX-License-Identifier:" not in data or b"SPDX-FileCopyrightText:" not in data:
            raise ValueError("missing source licensing: " + name)
    (repo / "sources.txt").write_text("".join("src/" + name + "\n" for name in sources))
    shutil.copy2(ROOT / "LICENSE", repo)
    for name in ("build-target.py", "build-release.py", "README.md"):
        shutil.copy2(HERE / name, repo)
    (repo / "scripts").mkdir()
    shutil.copy2(HERE / "render-licenses.py", repo / "scripts")
    (repo / "tests").mkdir()
    for script in ("check.py", "registry-check.py"):
        shutil.copy2(HERE / script, repo / "tests")
    (repo / "examples").mkdir()
    shutil.copy2(HERE / "smoke.clyth", repo / "examples/collections.clyth")
    (repo / ".gitignore").write_text("/.build/\n/build/\n/artifacts/\n__pycache__/\n")
    write_json(repo / "target-contract.json", target.TARGET_CONTRACT)
    registry = target.stdlib_licenses(ROOT)
    write_json(repo / "ExternalLicenses.json", registry)
    # clythp contributes the package MIT notice from LICENSE during publish.
    write_json(repo / "sources.txt.licenses.json", {"schemaVersion": 1, "components": registry["components"]})
    for record in registry["components"]:
        for path, notice in zip(registry["implementationProvenance"][record["id"]]["licensePaths"], record["licenseFiles"], strict=True):
            dest = repo / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(notice["text"].encode())
    subprocess.run([sys.executable, "-B", repo / "scripts/render-licenses.py"], check=True)
    (repo / "THIRD_PARTY_PROVENANCE.md").write_text(
        "The source headers refer to the [component and implementation provenance](UPSTREAM_PROVENANCE.md).\n")
    package = {"name": "clyth-stdlib", "version": target.STDLIB_VERSION, "license": "MIT",
               "credits": ["Muhammad H. Ali (mali5820k)"], "dependencies": [],
               "repository": "https://github.com/mali5820k/clyth-stdlib", "compiler": "1.1.0",
               "kind": "target-library", "requiredCompilerFeatures": target.TARGET_CONTRACT["requiredCompilerFeatures"]}
    write_json(repo / "official-package.json", {"repository": package["repository"], "repositoryName": "clyth-stdlib",
               "status": "v1.1.0", "scope": "Trusted native Clyth target standard library"})
    reserved = {"LICENSE", "sources.txt", "sources.txt.licenses.json", ".gitignore", *("src/" + name for name in sources)}
    package["resources"] = sorted(str(f.relative_to(repo)) for f in repo.rglob("*")
                                  if f.is_file() and str(f.relative_to(repo)) not in reserved)
    write_json(repo / "package.json", package)
    print(repo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    stage(parser.parse_args().out)
