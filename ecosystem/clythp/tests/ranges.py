#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise deterministic version choices through the installed CLI."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory


def run(cli, output):
    output.mkdir(parents=True, exist_ok=True)
    cases = []
    with TemporaryDirectory(dir=output) as temp:
        root = Path(temp)
        registry = root / "registry"
        lock = root / "app.lock"
        install = root / "installed"

        def invoke(*args, success=True):
            result = subprocess.run([cli, "--registry", registry, *args], cwd=root,
                                    capture_output=True, timeout=10)
            assert (result.returncode == 0) == success, (args, result.stderr)
            return result

        def publish(key, dependencies=()):
            name, version = key.split("@")
            package = root / key
            package.mkdir()
            (package / "module.clyth").write_text("int32 answer() { return 42; }\n")
            (package / "sources.txt").write_text("module.clyth\n")
            (package / "LICENSE").write_bytes((Path(__file__).resolve().parents[3] / "LICENSE").read_bytes())
            (package / "package.json").write_text(json.dumps(dict(name=name, version=version,
                dependencies=dependencies, license="MIT", credits=["Clyth project"])))
            invoke("publish", package)

        def resolve(requirement):
            invoke("lock", requirement, "-o", lock)
            header, *records = lock.read_text().splitlines()
            return header, [line.split("\t")[0] for line in records]

        for version in ["1.10.0", "0.0.4", "0.2.3", "1.2.3", "0.3.0", "1.9.0",
                        "0.0.3", "0.2.9", "1.2.9", "2.0.0"]:
            publish("base@" + version)
        for constraint, chosen in [("^1.2.3","1.10.0"), ("~1.2.3","1.2.9"), ("1.2.3","1.2.3"),
                                   ("^0.2.3","0.2.9"), ("^0.0.3","0.0.3"), ("~0.0.3","0.0.4")]:
            assert resolve("base@" + constraint) == ("clythp-index-v1", ["base@" + chosen])
        assert (registry/"index").read_text().startswith("clythp-index-v1\n")
        previous = lock.read_bytes()
        for invalid in ("1", "1.2", "^", "^1.02.3", "1.0.0-alpha", "~1.0.0@2", ">=1.0.0", "1.0.0+build"):
            invoke("lock", "base@" + invalid, "-o", lock, success=False)
            assert lock.read_bytes() == previous
        cases.append("numeric precedence, exact, caret, zero-major, tilde, invalid requirements and v1 locks")
        # Higher candidate versions fail on a missing dependency and a cycle.
        publish("tool@1.0.0", ["base@~1.2.3"])
        publish("tool@1.1.0", ["tool@1.1.0"])
        publish("tool@1.2.0", ["missing@^1.0.0"])
        publish("app@1.0.0", ["tool@^1.0.0", "base@1.2.3"])
        expected = ["base@1.2.3", "tool@1.0.0", "app@1.0.0"]
        assert resolve("app@1.0.0") == ("clythp-index-v2", expected)
        selected = lock.read_bytes()
        ordered = (registry/"index").read_text().splitlines()
        for seed in range(4):
            rows = ordered[1:]
            random.Random(seed).shuffle(rows)
            (registry/"index").write_text("\n".join([ordered[0], *rows]) + "\n")
            assert resolve("app@1.0.0")[1] == expected and lock.read_bytes() == selected
        for root_constraint in ("tool@^1.0.0","tool@~1.0.0"):
            assert resolve(root_constraint)[1] == ["base@1.2.9", "tool@1.0.0"]
        cases.append("root and transitive backtracking, diamonds, cycles, missing packages, registry permutations")
        publish("bad@1.0.0", ["tool@1.0.0", "base@2.0.0"])
        lock.write_bytes(selected)
        invoke("lock", "bad@1.0.0", "-o", lock, success=False)
        assert lock.read_bytes() == selected
        invoke("sync", lock, "--dest", install)
        release = (install/"current").resolve()
        publish("tool@1.3.0", ["base@1.2.3"])
        assert resolve("app@1.0.0")[1] == ["base@1.2.3", "tool@1.3.0", "app@1.0.0"]
        # A lock can be verified offline even after a newer compatible release exists.
        registry.rename(root/"offline-registry")
        lock.write_bytes(selected)
        invoke("sync", lock, "--dest", install)
        assert (install/"current").resolve() == release
        (root/"offline-registry").rename(registry)
        extra = next(row for row in ordered if row.startswith("base@1.9.0\t")).encode() + b"\n"
        forged = [selected.replace(b"tool@^1.0.0", b"tool@1.0.0"),
                  selected.replace(b"clythp-index-v2\n", b"clythp-index-v2\n" + extra),
                  selected.replace(b"clythp-index-v2", b"clythp-index-v1")]
        for changed in forged:
            lock.write_bytes(changed)
            invoke("sync", lock, "--dest", install, success=False)
            assert (install/"current").resolve() == release
        cases.append("immutable offline sync, repinning, unsatisfiable intersections, dishonest and non-closed locks")

        # Synthetic catalog only, exhaustively enumerate all eight possible
        # assignments independently of the native iterative search for 80 graphs.
        rng = random.Random(648923)
        digest = "a" * 64
        names = ["a", "b", "c"]
        for _ in range(80):
            rows, deps = [], {}
            for idx, name in enumerate(names):
                for ver in (0, 1):
                    chosen = [(child, rng.choice([0, 1, None])) for child in names[idx+1:] if rng.randrange(2)]
                    deps[name, ver] = chosen
                    fields = ",".join(n + ("@^1.0.0" if v is None else f"@1.{v}.0") for n,v in chosen)
                    rows.append(f"{name}@1.{ver}.0\t{digest}\t{digest}\t{fields or '-'}")
            rng.shuffle(rows)
            app = "app@1.0.0\t" + digest + "\t" + digest + "\t" + ",".join(n+"@^1.0.0" for n in names)
            (registry/"index").write_text("\n".join(["clythp-index-v2",*rows,app])+"\n")
            all_valid = []
            for assignment in itertools.product((0,1), repeat=len(names)):
                versions = dict(zip(names, assignment))
                if all(v is None or versions[child]==v for name in names for child,v in deps[name,versions[name]]):
                    all_valid.append(versions)
            if all_valid:
                _, picked = resolve("app@1.0.0")
                actual = {key.split("@")[0]: int(key.split(".")[1]) for key in picked[:-1]}
                assert actual in all_valid
            else:
                invoke("lock","app@1.0.0","-o",lock,success=False)
        cases.append("80 deterministic catalogs compared with exhaustive assignment enumeration")
    (output / "ranges.json").write_text(json.dumps(dict(checks=cases,
        cliSHA256=hashlib.sha256(cli.read_bytes()).hexdigest(),
        coreSHA256=hashlib.sha256((cli.parents[1]/"libexec/clythp-core").read_bytes()).hexdigest()),indent=2)+"\n")
    print("\n".join(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    run(options.cli.resolve(), options.out.resolve())
