#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise source-only target installation and package resolution through the SDK's actual CLI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sdk", type=Path, required=True)
    ap.add_argument("--cli", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    opts = ap.parse_args()
    repo = Path(__file__).resolve().parents[1]
    sdk = opts.sdk.resolve(strict=True)
    clythc = sdk / "bin/clythc"
    cli = opts.cli.resolve(strict=True)
    w = opts.work.resolve()
    w.mkdir(parents=True)
    env = os.environ | {"XDG_DATA_HOME": str(w / "user data"), "TMPDIR": str(w),
                        "PATH": str(cli.parent) + ":" + os.environ["PATH"]}
    checks = []

    def run(label, *cmd, cwd=w, stdout=None, error=None):
        cmd = list(map(str, cmd))
        result = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True)
        (w / (label + ".log")).write_text(json.dumps(cmd) + "\n" + result.stdout + result.stderr)
        if error is None:
            if result.returncode or stdout is not None and stdout != result.stdout:
                raise ValueError(f"{label} exit {result.returncode}\n{result.stdout}{result.stderr}")
        elif result.returncode == 0 or error not in result.stdout + result.stderr:
            raise ValueError(f"{label} expected rejection containing {error!r}\n{result.stdout}{result.stderr}")
        checks.append(label)
        write(w / "checks.json", checks)
        return result.stdout.strip()

    catalog = w / "catalog"
    registry = [cli, "--registry", catalog]
    offline = [cli, "--offline", "--registry", catalog]
    run("publish-independent-source", *registry, "publish", repo)
    run("generate-registry-index", *registry, "export", ".")
    version = json.loads((repo / "package.json").read_bytes())["version"]
    run("lock-stdlib-source", *registry, "lock", "clyth-stdlib@" + version)
    run("install-stdlib-source", *offline, "sync", "clyth.lock", "--dest", "installed")
    run("verify-locked-stdlib-source", *offline, "verify", "clyth.lock", "--dest", "installed")
    lock = w / "clyth.lock"
    snapshot = w / "installed/releases" / hashlib.blake2b(lock.read_bytes(), digest_size=32).hexdigest()
    package = snapshot / ("clyth-stdlib@" + version)
    target = w / "assembled"
    run("build-from-verified-installed-sources", sys.executable, "-B", package / "build-target.py",
        "--sdk", sdk, "--out", target)
    ref = (sdk / "target-library.json").resolve().parent
    for name in ("prelude", "native", "notices", "manifest.json"):
        assert (ref / name).read_bytes() == (target / name).read_bytes(), name
    program = w / "hello"
    run("new-project-with-stdlib-lock", clythc, "new", program)
    shutil.copy2(repo / "examples/collections.clyth", program / "main.clyth")
    flags = ["--package-dir", w / "installed", "--package-lock", lock]
    out = w / "out"
    run("target-skipped-as-ordinary-module", clythc, "build", program, *flags, "-o", out)
    run("run-source-target-program", out, stdout="sum = 55\n")
    run("target-as-module-rejected", clythc, "build", "@clyth-stdlib", *flags, "-o", out,
        error="target library is selected")
    run("no-packages", clythc, "build", program, "--no-packages", "-o", out)
    run("run-no-packages", out, stdout="sum = 55\n")

    # A target change must reach packages compiled through the normal lock
    # resolver. This dependency uses an API available only in the new prelude.
    custom = w / "custom"; shutil.copytree(target, custom)
    with (custom / "prelude").open("ab") as fp:
        fp.write(b"\nint32 packagePreludeMarker() { return 61; }\n")
    manifest = custom / "manifest.json"; doc = json.loads(manifest.read_bytes())
    doc["prelude"] = hashlib.sha256((custom / "prelude").read_bytes()).hexdigest()
    doc["implementation"] = "stdlib-workflow-probe"
    write(manifest, doc)
    pin = hashlib.sha256(manifest.read_bytes()).hexdigest()
    run("install-alternate", clythc, "install-stdlib", manifest, pin)
    project = program / "project.json"
    config = json.loads(project.read_bytes()); config["Build"]["StandardLibrary"] = pin
    config["Build"]["ModuleSemantics"] = "share-by-default"; write(project, config)
    dep = w / "helper"; dep.mkdir()
    shutil.copy2(repo / "LICENSE", dep)
    (dep / "sources.txt").write_text("helper.clyth\n")
    box = ("struct MarkerBox : Protocols(Copyable<MarkerBox>) { int32 value; "
           "MarkerBox deepCopy() { MarkerBox r=new MarkerBox(); r.value=this.value; return r; } }\n"
           "int32 observeAssignment() { MarkerBox a=new MarkerBox(); a.value=3; "
           "MarkerBox b=a; b.value=9; return a.value; }\n")
    (dep / "helper.clyth").write_text(box + "int32 marker() { return packagePreludeMarker(); }\n")
    depmeta = {"name": "marker", "version": "0.1.0", "license": "MIT", "dependencies": [],
               "credits": ["Muhammad H. Ali"], "requiredRuntimeFeatures": ["utc-clock"]}
    write(dep / "package.json", depmeta)
    run("publish-dependent-module", *registry, "publish", dep)
    run("resolve-dependent-module", *registry, "lock", "marker@0.1.0", cwd=program)
    run("install-dependent-module", *offline, "sync", "clyth.lock", cwd=program)
    (program / "main.clyth").write_text("import marker\nint32 main() { emitNumber(marker()); emitByte(32); emitNumber(observeAssignment()); emitByte(10); return 0; }\n")
    run("compile-project-and-package-on-alternate", clythc, "build", program, "-o", out, cwd=program)
    run("run-alternate-dependent-program", out, stdout="61 3\n", cwd=program)

    # Old installed modules keep their own defaults. An explicitly shared
    # package also keeps its mode when the application is copy-by-default.
    separate = w / "shared-module"
    shutil.copytree(dep, separate)
    (separate / "helper.clyth").write_text(box)
    write(separate / "project.json", {"Build": {"ModuleSemantics": "share-by-default"}})
    write(separate / "package.json", {**depmeta, "name": "sharedmarker", "resources": ["project.json"]})
    run("publish-explicitly-shared", *registry, "publish", separate)
    inverse = w / "copy consumer"
    run("new-copy-consumer", clythc, "new", inverse)
    inverse_config = inverse / "project.json"
    settings = json.loads(inverse_config.read_bytes())
    assert settings["Build"]["ModuleSemantics"] == "share-by-default"
    settings["Build"]["ModuleSemantics"] = "copy-by-default"
    write(inverse_config, settings)
    run("lock-explicitly-shared", *registry, "lock", "sharedmarker@0.1.0", cwd=inverse)
    run("sync-explicitly-shared", *offline, "sync", "clyth.lock", cwd=inverse)
    (inverse / "main.clyth").write_text("import sharedmarker\nint32 main() { emitNumber(observeAssignment()); emitByte(10); return 0; }\n")
    run("compile-copy-consumer-share-library", clythc, "build", inverse, "-o", out, cwd=inverse)
    run("share-package-observation", out, stdout="9\n", cwd=inverse)
    # A nested manual-source package is a new boundary even inside another
    # package. Saved module metadata includes only that module's effective mode.
    inner = separate / "nested"
    shutil.copytree(dep, inner)
    (inner / "helper.clyth").write_text(box)
    first = w / "inner.cmod"
    run("nested-package-default", clythc, "build-module", inner, "--name", "inner", "--no-packages", "-o", first)
    assert json.loads(Path(str(first) + ".target.json").read_bytes())["moduleSemantics"] == "copy-by-default"
    prior = first.read_bytes()
    # Modules in an existing compiled closure must be rebuilt if the imported
    # package's effective semantics change, even when its Clyth source is identical.
    forwarder = w / "forwarder.clyth"
    forwarder.write_text("import inner\nint32 forwarded() { return observeAssignment(); }\n")
    cmod = w / "forwarder.cmod"
    run("compile-nested-dependent", clythc, "build-module", forwarder, "--name", "forwarder",
        "--no-packages", "--module", "inner=" + str(first), "-o", cmod)
    main = w / "consumer.clyth"
    main.write_text("import forwarder\nint32 main() { emitNumber(forwarded()); emitByte(10); return 0; }\n")
    use = ["build", main, "--no-packages", "--module", "inner=" + str(first), "--module", "forwarder=" + str(cmod), "-o", out]
    run("execute-closure-build", clythc, *use)
    run("nested-default-value", out, stdout="3\n")
    write(inner / "project.json", {"Build": {"ModuleSemantics": "share-by-default"}})
    run("rebuild-changed-nested-package", clythc, "build-module", inner, "--name", "inner",
        "--no-packages", "-o", first)
    assert first.read_bytes() != prior
    assert json.loads(Path(str(first) + ".target.json").read_bytes())["moduleSemantics"] == "share-by-default"
    run("reject-stale-dependent", clythc, *use, error="Missing or mismatched dependency of forwarder: inner")
    run("rebuild-dependent", clythc, "build-module", forwarder, "--name", "forwarder", "--no-packages",
        "--module", "inner=" + str(first), "-o", cmod)
    run("compile-updated-closure", clythc, *use)
    run("nested-shared-value", out, stdout="9\n")
    # The same family/version can ship an alternate target lacking this
    # package's required runtime capability. Fail before module compilation.
    doc["runtimeFeatures"] = []
    write(manifest, doc)
    pin = hashlib.sha256(manifest.read_bytes()).hexdigest()
    run("install-limited-target", clythc, "install-stdlib", manifest, pin)
    config["Build"]["StandardLibrary"] = pin; write(project, config)
    run("missing-locked-package-capability", clythc, "build", program, "-o", out, cwd=program,
        error="locked package marker needs target runtime feature utc-clock")
    print(f"{len(checks)} registry workflow checks passed; {w / 'checks.json'}")


if __name__ == "__main__":
    main()
