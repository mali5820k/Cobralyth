#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the normal v1.1.0 SDK driver against packaged and alternate targets."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_bytes((json.dumps(data, sort_keys=True, indent=2) + "\n").encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True, help="a fresh directory for receipts and diagnostics")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    sdk = args.sdk.resolve(strict=True)
    work = args.work.resolve()
    work.mkdir(parents=True)
    compiler = sdk / "bin/clythc"
    link = sdk / "libexec/zig-c.sh"
    target = work / "stock target"
    checks = []
    env = os.environ | {"XDG_DATA_HOME": str(work / "user data"), "TMPDIR": str(work),
                        "ZIG_GLOBAL_CACHE_DIR": str(work / ".build/clythc/zig-global"),
                        "ZIG_LOCAL_CACHE_DIR": str(work / ".build/clythc/zig-local")}

    def run(name, *command, stdout=None, error=None, cwd=work):
        command = list(map(str, command))
        result = subprocess.run(command, cwd=cwd, capture_output=True, env=env)
        out = result.stdout.decode(errors="replace")
        err = result.stderr.decode(errors="replace")
        (work / (name + ".log")).write_text(json.dumps(command) + "\n" + out + err)
        if error is None:
            if result.returncode or (stdout is not None and out != stdout):
                raise ValueError(f"{name}: exit {result.returncode}\n{out}{err}")
        elif result.returncode == 0 or error not in out + err:
            raise ValueError(f"{name}: expected rejection containing {error!r}\n{out}{err}")
        checks.append(name)
        write(work / "checks.json", checks)
        return out

    def install(name, folder):
        manifest = folder / "manifest.json"
        run(name, compiler, "install-stdlib", manifest, sha(manifest))
        return sha(manifest)

    run("compiler-version", compiler, "--version", stdout="Clyth v1.1.0\n")
    meta = json.loads(run("compiler-metadata", compiler, "--metadata"))
    assert meta["release"] == "v1.1.0" and meta["compilerRevision"] == 1
    assert meta["defaultTargetManifestSha256"] == sha(sdk / "target-library.json")
    assert meta["frontendSha256"] == sha(sdk / "libexec/frontend")
    prior = {path: sha(sdk / path) for path in ["bin/clythc", "libexec/frontend", "libexec/clythc-core"]}
    run("standalone-build", sys.executable, "-B", root / "build-target.py", "--sdk", sdk, "--out", target)
    ref = (sdk / "target-library.json").resolve().parent
    for name in ("manifest.json", "prelude", "native", "notices"):
        if (ref / name).read_bytes() != (target / name).read_bytes():
            raise ValueError("the SDK default and source repository build differ in " + name)
    checks.append("package-and-SDK-target-byte-identity")
    pin = install("install-for-user", target)
    install("idempotent-install", target)
    run("wrong-install-pin", compiler, "install-stdlib", target / "manifest.json", "0" * 64,
        error="does not match the supplied SHA-256")

    app = work / "app with spaces"
    run("new-project", compiler, "new", app)
    mainfile = app / "main.clyth"
    shutil.copy2(root / "examples/collections.clyth", mainfile)
    output = work / "collections"
    run("build-stock-default", compiler, "build", app, "-o", output)
    run("execute-stock-default", output, stdout="sum = 55\n")
    config = app / "project.json"
    project = json.loads(config.read_bytes())
    project["Build"]["StandardLibrary"] = pin
    write(config, project)
    run("build-project-selection", compiler, "build", app, "-o", output)
    run("execute-project-selection", output, stdout="sum = 55\n")
    receipt = json.loads(Path(str(output) + ".target.json").read_bytes())
    assert receipt["manifestSha256"] == pin
    notice = json.loads(Path(str(output) + ".licenses.json").read_bytes())
    ids = {c["id"] for c in notice["components"]}
    assert len(ids) == len(notice["components"]), "multiple license records for the same upstream id"
    assert {"clyth-stdlib@" + receipt["version"], "tables-boost-unordered", "tables-wyhash-lineage", "mimalloc", "musl"} <= ids
    # The test deliberately supplies a different implementation of the same
    # clock ABI entry. Production clock semantics are left alone.
    alt = work / "alternate target"
    shutil.copytree(target, alt)
    run("rename-test-clock", "objcopy", "--redefine-sym",
        "clyth_nativeMonotonicNanos=clyth_stock_clock", target / "native", work / "original.o")
    body = work / "clock.ll"
    body.write_text("define i64 @clyth_nativeMonotonicNanos() { ret i64 123456789 }\n")
    run("compile-test-clock", link, "-g0", "-c", body, "-o", work / "clock.o")
    run("link-test-runtime", "ld", "-r", work / "original.o", work / "clock.o", "-o", alt / "native")
    manifest = alt / "manifest.json"
    meta = json.loads(manifest.read_bytes())
    meta.update(native=sha(alt / "native"), implementation="test-clock")
    write(manifest, meta)
    run("unapproved-target", compiler, "check", mainfile, "--target-library", manifest,
        error="not approved")
    altpin = install("approve-clock", alt)
    unit = work / "numbers.clyth"
    unit.write_text("int32 number() { return 7; }\n")
    module = work / "numbers.cmod"
    run("compile-module-on-stock", compiler, "build-module", unit, "--name", "numbers", "-o", module)
    mainfile.write_text("import numbers\nint32 main() { if (number()!=7) { return 1; } "
                        "if (monotonicNanos()==cast<uint64>(123456789)) { emitText(\"alternate clock\\n\"); } "
                        "else { emitText(\"stock clock\\n\"); } return 0; }\n")
    flags = ["--module", "numbers=" + str(module)]
    run("stock-module-consumer", compiler, "build", app, "-o", output, *flags)
    run("stock-clock-output", output, stdout="stock clock\n")
    project["Build"]["StandardLibrary"] = altpin
    write(config, project)
    run("reuse-module-with-alternate-runtime", compiler, "build", app, "-o", output, *flags)
    run("alternate-clock-output", output, stdout="alternate clock\n")
    assert json.loads(Path(str(output) + ".target.json").read_bytes())["manifestSha256"] == altpin
    run("cli-selection-overrides-project", compiler, "build", app, "--target-library", target / "manifest.json",
        "-o", output, *flags)
    run("override-clock-output", output, stdout="stock clock\n")

    revised = work / "new interface"
    shutil.copytree(alt, revised)
    with (revised / "prelude").open("ab") as prelude:
        prelude.write(b"\nint32 stdlibRevisionProbe() { return 42; }\n")
    manifest = revised / "manifest.json"
    meta["prelude"] = sha(revised / "prelude")
    write(manifest, meta)
    install("approve-revised-interface", revised)
    run("stale-module", compiler, "build", app, "--target-library", manifest, "-o", output, *flags,
        error="Incompatible Clyth module")
    run("rebuild-module", compiler, "build-module", unit, "--name", "numbers", "-o", module,
        "--target-library", manifest)
    run("rebuilt-module-consumer", compiler, "build", app, "--target-library", manifest, "-o", output, *flags)
    run("rebuilt-module-output", output, stdout="alternate clock\n")

    project["Build"]["StandardLibrary"] = "1" * 64
    write(config, project)
    run("missing-project-target", compiler, "check", app, error="not installed")
    project["Build"]["StandardLibrary"] = pin
    project["Build"]["ModuleSemantics"] = "copy-by-default"
    write(config, project)
    # Leading license comments (including a commented-out declaration) and
    # CRLF must not disable the override or move the subsequent source span.
    box = ('struct Box : Protocols(Copyable<Box>) { int32 value; '
           'Box deepCopy() { Box result=new Box(); result.value=this.value; return result; } }\r\n'
           'int32 main() { Box a=new Box(); a.value=3; '
           'Box b=a; b.value=9; emitNumber(a.value); emitByte(10); return 0; }\r\n')
    header = "// SPDX-License-Identifier: MIT\r\n\r\n  // module-semantics: share-by-default\r\n"
    mainfile.write_bytes((header + box).encode())
    run("comment-is-not-a-mode", compiler, "build", app, "-o", output)
    run("copy-box", output, stdout="3\n")
    mainfile.write_bytes((header + "  module-semantics: share-by-default // override\r\n" + box).encode())
    run("module-override-after-comments", compiler, "build", app, "-o", output)
    run("shared-box", output, stdout="9\n")
    src = work / "untrusted.clyth"
    src.write_text("struct Fake { void freeStorage() { intrinsic_SpanFree(cast<uint64>(0)); } }\n"
                   "int32 main() { Fake box=new Fake(); box.freeStorage(); return 0; }\n")
    run("untrusted-library-operation", compiler, "build", src, "-o", work / "invalid-program",
        error="compiler-reserved")
    legacy_src = work / "legacy.clyth"
    legacy_src.write_text("intrinsic_struct Legacy { private int32 value; }\nint32 main() { return 0; }\n")
    run("retired-user-declaration", compiler, "build", legacy_src, "-o", work / "legacy",
        error="intrinsic_struct is retired")
    old_target = work / "legacy target"
    shutil.copytree(target, old_target)
    with (old_target / "prelude").open("ab") as prelude:
        prelude.write(b"\nintrinsic_struct OldRow { private int32 value; }\n")
    old_meta = json.loads((old_target / "manifest.json").read_bytes())
    old_meta["prelude"] = sha(old_target / "prelude")
    write(old_target / "manifest.json", old_meta)
    install("approve-legacy-control", old_target)
    run("retired-trusted-declaration", compiler, "build", root / "examples/collections.clyth",
        "--target-library", old_target / "manifest.json", "-o", work / "legacy-target-app",
        error="intrinsic_struct is retired")
    for field in ("schema", "target", "abi", "semantics", "requiredCompilerFeatures"):
        original = json.loads((target / "manifest.json").read_bytes())
        original[field] = ["unknown"] if field == "requiredCompilerFeatures" else "unknown"
        write(manifest, original)
        run("unsupported-" + field, compiler, "install-stdlib", manifest, sha(manifest),
            error="unsupported" if field == "requiredCompilerFeatures" else "incompatible")
    with (alt / "native").open("ab") as native:
        native.write(b"unexpected")
    run("modified-native-object", compiler, "install-stdlib", alt / "manifest.json", altpin,
        error="stale target payload: native")
    assert prior == {path: sha(sdk / path) for path in prior}
    checks.append("compiler-and-driver-unmodified-across-all-selections")
    write(work / "checks.json", checks)
    print(f"{len(checks)} checks passed; {work / 'checks.json'}")


if __name__ == "__main__":
    main()
