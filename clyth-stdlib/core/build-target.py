#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Assemble a versioned target prelude against a compatible SDK runtime object."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path, help="SDK root containing target-library.json")
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    package = json.loads((root / "package.json").read_bytes())
    api = json.loads((root / "target-contract.json").read_bytes())
    baseline = (args.sdk / "target-library.json").resolve(strict=True)
    sdk = json.loads(baseline.read_bytes())
    for key in ("schema", "abi", "semantics"):
        if sdk[key] != api[key]:
            parser.error("SDK has an incompatible target " + key)
    if not set(api["runtimeFeatures"]) <= set(sdk.get("runtimeFeatures", [])):
        parser.error("SDK runtime does not provide the platform operations required by this library")
    # Linux kernel, libc and threading ABI calls belong to the SDK runtime.
    # Building this source library does not compile a C binding or invoke a linker.
    native = (baseline.parent / "native").read_bytes()
    if not native or sha(native) != sdk["native"]:
        parser.error("SDK target runtime object differs from its manifest")
    sources = (root / "sources.txt").read_text().splitlines()
    expected = {str(p.relative_to(root)) for p in (root / "src").rglob("*.clyth")}
    if len(sources) != len(expected) or set(sources) != expected:
        parser.error("sources.txt must list each Clyth target source exactly once")
    prelude = b"\n".join((root / p).read_bytes() for p in sources)
    registry = json.loads((root / "ExternalLicenses.json").read_bytes())
    project = {k: registry["projectLicense"][k] for k in ("id", "credits", "spdx", "licenseFiles")}
    notices = sorted([project, *registry["components"]], key=lambda row: row["id"])
    bundle = {"schemaVersion": 1, "components": notices}
    notices = (json.dumps(bundle, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    manifest = {**api, "target": sdk["target"], "version": package["version"],
                "implementation": package["name"], "prelude": sha(prelude),
                "native": sha(native), "notices": sha(notices)}
    raw = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
    out = args.out.absolute()
    if out.exists():
        parser.error("choose a new output directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        staged = Path(temp) / "target"
        staged.mkdir()
        for name, data in (("prelude", prelude), ("native", native),
                           ("notices", notices), ("manifest.json", raw)):
            (staged / name).write_bytes(data)
        staged.rename(out)
    print(f"{sha(raw)}  {out / 'manifest.json'}")


if __name__ == "__main__":
    main()
