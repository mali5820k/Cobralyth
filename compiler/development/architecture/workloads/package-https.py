#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Verify native/established clythp transports, release checksums, and offline use."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]
REGISTRY = "https://raw.githubusercontent.com/mali5820k/clythp-public-registry/main/clyth-repo-store.json"


def qualify(client, roots, work, release):
    work.mkdir(parents=True)
    # The established provider reads CLYTHP_CA_FILE. Force it to fail so
    # a successful native GET positively identifies the native path.
    bad = work / "unusable.pem"
    bad.write_text("not a trust anchor\n")
    env = dict(os.environ, HOME=str(work), CLYTHP_CA_FILE=str(bad), XDG_CACHE_HOME=str(work / "cache"))
    env.pop("CLYTHP_REGISTRY", None)
    steps = []
    def run(name, *args, fail=False):
        p = subprocess.run([client, *args], cwd=work, env=env, capture_output=True, text=True, timeout=90)
        (work / (name + ".log")).write_text(p.stdout + p.stderr)
        steps.append({"step": name, "argv": [str(a) for a in args], "exit": p.returncode})
        if (p.returncode != 0) != fail:
            raise ValueError(f"{name} exited {p.returncode}: {p.stderr}")
    pin = json.loads(release.read_bytes())
    if pin["name"] != "clyth-tls" or pin["dependencies"]:
        raise ValueError("supply the reviewed standalone clyth-tls release.json")
    common = ["--registry", REGISTRY, "lock", "clyth-tls@" + pin["version"]]
    run("established-provider-rejects-invalid-trust", *common, "-o", "wrong.lock", fail=True)
    run("native-rejects-invalid-trust", "--native-https-ca", bad, *common, "-o", "wrong.lock", fail=True)
    if (work / "wrong.lock").exists():
        raise ValueError("failed authentication published a lock")
    native = ["--native-https-ca", roots]
    run("native-lock", *native, *common, "-o", "clyth.lock")
    run("native-sync", *native, "--registry", REGISTRY, "sync", "clyth.lock", "--dest", ".clythp")
    run("offline-sync", "--offline", "sync", "clyth.lock", "--dest", ".clythp")
    run("verify", "verify", "clyth.lock", "--dest", ".clythp")
    pkg = work / ".clythp/current" / ("clyth-tls@" + pin["version"])
    archive = (pkg / "sources.zip").read_bytes()
    if hashlib.sha256(archive).hexdigest() != pin["sourceSha256"]:
        raise ValueError("installed bytes differ from the independently frozen published source")
    text = (work / "clyth.lock").read_text().splitlines()
    header, entry = text
    _, source_hash, license_hash, _, archive_url, _, _, _ = entry.split("\t")
    if (header != "clythp-lock-v3" or archive_url != pin["source"]
            or hashlib.blake2b(archive, digest_size=32).hexdigest() != source_hash
            or hashlib.blake2b((pkg / "sources.txt.licenses.json").read_bytes(), digest_size=32).hexdigest() != license_hash):
        raise ValueError("lock or license companion does not match installed source")
    (work / "result.json").write_text(json.dumps({"steps": steps, "archiveSha256": pin["sourceSha256"],
                 "lock": text, "coreSha256": hashlib.sha256((client.resolve().parents[1] / "libexec/clythp-core").read_bytes()).hexdigest()},
                 indent=2) + "\n")
    print("Native public registry, named GitHub release, license companion, offline sync and two failure controls passed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("clythp", type=Path)
    p.add_argument("roots", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("release", type=Path)
    a = p.parse_args()
    qualify(a.clythp.absolute(), a.roots.resolve(strict=True), a.work.resolve(), a.release.resolve(strict=True))
