#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check bare, constrained and pinned root requests against both local registry formats."""
from pathlib import Path
import argparse
import json
import subprocess
import tempfile


def check(tool, store, work):
    index = store / "clyth-repo-store.json"
    rows = json.loads(index.read_bytes())["packages"]
    pins = sorted({row["name"] + "@" + row["version"] for row in rows})
    assert len(pins) == len(rows) and pins
    latest = {}
    for row in rows:
        key = row["name"]
        latest[key] = max(latest.get(key, ()), tuple(map(int, row["version"].split("."))))

    def run(registry, *args, reject=None):
        command = [tool, "--registry", registry, *args]
        result = subprocess.run(command, cwd=work, text=True, capture_output=True)
        assert (result.returncode != 0) == bool(reject), (args, result.stdout, result.stderr)
        if reject:
            assert result.returncode > 0 and reject in result.stderr, result.stderr
        return result.stdout

    def lock(registry, name):
        path = work / "resolved.lock"
        path.unlink(missing_ok=True)
        run(registry, "lock", name, "-o", path)
        return path.read_bytes()

    def identity(data):
        return data.decode().splitlines()[-1].split("\t")[0]

    current = {name + "@" + ".".join(map(str, parts)) for name, parts in latest.items()}
    for registry in (store, index):
        assert set(run(registry, "search").splitlines()) == current
        for key in latest:
            resolved = lock(registry, key)
            pin = identity(resolved)
            assert pin in current and resolved == lock(registry, pin), key
            assert all(line.split("\t")[0] in current for line in resolved.decode().splitlines()[1:])
        for pin in set(pins) - current:
            run(registry, "lock", pin, "-o", work / "invalid.lock", reject="excludes newest")
        for invalid in ("web@", "web@latest", "@0.1.0", "web@*", "web@01.0.1", "-web", "web-", "a--b"):
            run(registry, "lock", invalid, "-o", work / "invalid.lock", reject="invalid package requirement")

    # Resolution-only catalogs. None of their object locations exist.
    example = next(row for row in rows if not row["dependencies"])
    synthetic = work / "numeric.json"
    samples = [dict(example, name="test-sample", version=v) for v in ("1.10.0", "1.9.0", "0.9.0")]

    def catalog(rows):
        synthetic.write_text(json.dumps({"schemaVersion": 1, "packages": rows}))

    catalog(samples[1:])
    pinned = work / "old.lock"
    before = lock(synthetic, "test-sample")
    pinned.write_bytes(before)
    for order in (samples, list(reversed(samples))):
        catalog(order)
        assert run(synthetic, "search", "test-") == "test-sample@1.10.0\n"
        assert identity(lock(synthetic, "test-sample")) == "test-sample@1.10.0"
        assert identity(lock(synthetic, "test-sample@^1.9.0")) == "test-sample@1.10.0"
        for name in ("test-sample@1.9.0", "test-sample@~1.9.0"):
            run(synthetic, "install", name, "--dest", work / "old", reject="excludes newest")
        run(synthetic, "sync", pinned, "--dest", work / "old", reject="excludes newest")
        assert not (work / "old/current").exists() and pinned.read_bytes() == before
    for extra, error in ((dict(compiler="99.0.0"), "incompatible Clyth SDK"),
                         (dict(dependencies=["absent@1.0.0"]), "missing dependency")):
        catalog(samples + [dict(samples[0], version="2.0.0", **extra)])
        run(synthetic, "install", "test-sample", reject=error)
    catalog(samples + [dict(example, name="consumer", dependencies=["test-sample@1.9.0"])])
    run(synthetic, "install", "consumer", reject="excludes newest")
    # A pre-existing lock may select an obsolete dependency even if the
    # root version is current. Reject this before contacting an asset host.
    consumer = dict(example, name="consumer", dependencies=["test-sample@^1.9.0"])
    catalog(samples[1:] + [consumer])
    pinned.write_bytes(lock(synthetic, "consumer"))
    catalog(samples + [consumer])
    run(synthetic, "sync", pinned, "--dest", work / "old", reject="package lock mismatch")
    # Existing installed bytes can be verified and reused fully offline.
    key = example["name"]
    pinned.write_bytes(lock(store, key))
    run(store, "install", key, "--dest", work / "new")
    for op in ("sync", "verify"):
        run(work / "absent", "--offline", op, pinned, "--dest", work / "new")
    print(f"{len(latest)} newest-only identities in both formats. Numeric order, old direct and transitive "
          "requirements, stale locks, unavailable latest releases and offline reuse passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tool", type=Path)
    parser.add_argument("store", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.work.resolve()) as tmp:
        check(args.tool.absolute(), args.store.resolve(), Path(tmp))
