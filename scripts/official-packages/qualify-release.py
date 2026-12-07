#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build and repeat-qualify a complete owner-neutral official package distribution."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
LABEL = "1.0.0-5"


def digest(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, record):
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")


def reproduce(args, stage, work):
    source_archive = stage / f"clyth-source-packages-{LABEL}.tar.gz"
    repositories = stage / f"clyth-package-repositories-{LABEL}.tar.gz"
    toolbase = [sys.executable, "-B"]
    source = [*toolbase, ROOT / "scripts/package-registry.py", "--cli", args.cli, "--compiler", args.compiler,
              "--out", source_archive]
    for name in ("previous_mirror", "service_tools", "renderer", "tls_preview", "previous_tls"):
        chosen = getattr(args, name)
        if chosen:
            source.extend(("--" + name.replace("_", "-"), chosen))
    repo = [*toolbase, ROOT / "scripts/stage-official-packages.py", "--cli", args.cli, "--archive", source_archive]
    def run(part, command):
        with (work / (part + ".log")).open("w") as log:
            subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT)
        print(part + " passed", flush=True)
    run("offline", [*source, "--store-dir", work / "mirror", "--receipt", work / "offline.json"])
    run("standalone", [*repo, "--out", work / "repositories", "--bundle", repositories])
    run("repeat-offline", [*source, "--receipt", work / "repeat-offline.json"])
    run("repeat-standalone", [*repo, "--out", work / "repeat-repositories", "--bundle", repositories])
    run("owner-binding", [*repo, "--owner", "clyth-qa-example", "--out", work / "private-owner-test"])
    mirror = work / "mirror"
    confirmed = read(work / "offline.json")
    staging = read(work / "repositories/qualification.json")
    owner_test = read(work / "private-owner-test/qualification.json")
    if confirmed != read(work / "repeat-offline.json") or staging != read(work / "repeat-repositories/qualification.json"):
        raise ValueError("independent qualification receipts differ")
    if staging["owner"] is not None or owner_test["owner"] != "clyth-qa-example":
        raise ValueError("incorrect owner bindings")
    matrix = read(mirror / "qualified-packages.json")
    source_index = read(mirror / "clyth-repo-store.json")
    items = {r["name"] + "@" + r["version"]: r for r in source_index["packages"]}
    if set(items) != set(confirmed["packages"]) or set(items) != set(staging["packages"]):
        raise ValueError("receipt and registry inventories differ")
    prior = read(ROOT / "scripts/official-packages/prior-releases.json")["releases"]
    carried = sorted(k for k, r in prior.items() if "lockSha256" in r)
    if not set(carried).issubset(items):
        raise ValueError("a previously qualified release is missing")
    for key in carried:
        for field, expected in prior[key].items():
            if items[key][field] != expected:
                raise ValueError(f"qualified identity changed: {key} {field}")
    shutil.copyfile(mirror / "qualified-packages.json", stage / "qualified-packages.json")
    shutil.copyfile(mirror / "README.md", stage / "README.md")
    write(stage / "qualification.json", {"schemaVersion":1, "sdkVersion":matrix["sdkVersion"],
          "packagingRevision":matrix["packagingRevision"], "productionSdk":matrix["productionSdk"], "registryOwner":None,
          "packageCount":len(items), "supplementCount":len(matrix["supplementalArtifacts"]),
          "archives":{p.name:digest(p) for p in (source_archive, repositories)},
          "historicalPackageIdentitiesVerified":carried, "supplementalArtifacts":matrix["supplementalArtifacts"],
          "offline":confirmed, "independentPublication":staging,
          "checks":["Repeat builds of both complete archives yielded identical SHA-256 digests.",
                    "All package sources and original notices reproduced from their standalone repositories.",
                    "Every package installed under an empty user configuration and compiled against its locked closure.",
                    "The optional owner binding resolved HTTPS release URLs with the native resolver and installed the same objects offline.",
                    "All complete source, notice and lock identities from the previous revision were retained."]})
    (stage / "SHA256SUMS").write_text("".join(digest(p) + "  " + p.name + "\n"
        for p in sorted(stage.iterdir()) if p.is_file() and p.name != "SHA256SUMS"))
    subprocess.run(["sha256sum", "--strict", "--check", "SHA256SUMS"], check=True, cwd=stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path)
    parser.add_argument("--compiler", type=Path, default=ROOT/"dist/clythc")
    parser.add_argument("--out", type=Path, default=ROOT/"dist/artifacts/official-ecosystem"/LABEL)
    parser.add_argument("--work", required=True, type=Path, help="new project-local directory for durable logs and staging evidence")
    for name in ("previous-mirror", "service-tools", "renderer", "tls-preview", "previous-tls"):
        parser.add_argument("--" + name, type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    official = args.out.resolve()
    if work.exists():
        parser.error("choose a fresh work directory")
    work.mkdir(parents=True)
    official.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=official.parent) as temporary:
        stage = Path(temporary) / "verified"
        stage.mkdir()
        reproduce(args, stage, work)
        if official.exists():
            if (official/"SHA256SUMS").read_bytes() != (stage/"SHA256SUMS").read_bytes():
                raise SystemExit("different release already exists at " + str(official))
            subprocess.run(["sha256sum", "--strict", "--check", "SHA256SUMS"], check=True, cwd=official)
        else:
            stage.rename(official)
    print("Verified release in", official)


if __name__ == "__main__":
    main()
