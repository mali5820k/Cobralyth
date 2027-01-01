#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Verify checked native constructor cleanup using the existing frozen conformance audit."""
import argparse
import json
import os
import re
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[4]


def check_pointer_fields(sdk, fixture, work, env, logs, audit_ir):
    """Test prelude declarations without installing another trusted target.

    The driver has a separate check for application source. Only this fixture
    invokes the target frontend directly to vary its approved source bytes.
    """
    base = (sdk / "target-library.json").resolve().parent
    prelude = (base / "prelude").read_text()
    program = (fixture / "native-pair.clyth").read_bytes()
    wire = b"\0A1\nmain %d C\n" % len(program) + program

    def compile_case(label, text, error=None):
        source = work / (label + ".prelude")
        source.write_text(text)
        result = subprocess.run([sdk / "libexec/frontend"], cwd=work, input=wire,
                                env=env | {"CLYTH_EXPERIMENTAL_PRELUDE": str(source)},
                                capture_output=True, timeout=60)
        diagnostics = result.stderr.decode()
        (work / (label + ".log")).write_text(diagnostics)
        if error is None:
            if result.returncode:
                raise ValueError(f"{label}: {diagnostics}")
        elif result.returncode != 1 or error not in diagnostics:
            raise ValueError(f"{label}: expected {error}, got {diagnostics}")
        logs.append(label)
        return result.stdout

    def native_ir(ir):
        # Token offsets in unrelated functions and literal symbols shift
        # with the prelude. Compare all adapter layouts and complete bodies.
        layouts = re.findall(rb"^%T\.(?:NativeCell(?:Pair)?|DMABuffer) = type .*?$", ir, re.M)
        bodies = re.findall(rb"^define internal (?:i1|void) @(?:construct|drop)\."
                            rb"(?:NativeCell(?:Pair)?|DMABuffer)\(ptr %base\).*?^\}",
                            ir, re.M | re.S)
        if len(layouts) != 3 or len(bodies) != 6:
            raise ValueError("missing native adapters in generated LLVM")
        return layouts, bodies

    spelling = "CPointer<int32>"
    if spelling not in prelude:
        raise ValueError("default target must exercise CPointer")
    legacy = prelude.replace(spelling, "int32*")
    canonical = native_ir(compile_case("typed", prelude))
    if native_ir(compile_case("legacy", legacy)) != canonical:
        raise ValueError("the two pointer spellings lowered differently")

    # Replay the V1 adapter contract rather than testing the raw type
    # against only the new destructor. Both must lower to the same code.
    inline = re.sub(r"    void on_free\(\) \{\s+(?:\w+\(this\.\w+\);\s+)+\}",
                    "", legacy)
    for field, provider, release in [
        ("first", "clyth_acquire_cell", "clyth_release_cell"),
        ("second", "clyth_acquire_cell", "clyth_release_cell"),
        ("memory", "clyth_acquire_cell", "clyth_release_cell"),
        ("memory", "acquireDMARegion", "releaseDMARegion"),
    ]:
        init = f"        {field} = {provider}();"
        inline = inline.replace(init, init + f"\n        intrinsic_OnFree({field}, {release});")
    if inline == legacy or native_ir(compile_case("inline", inline)) != canonical:
        raise ValueError("legacy cleanup registration lowered differently")

    # The view is declared first, but constructed between the acquisitions.
    # The third injected failure unwinds a view and one live pointer.
    declaration = "    CPointer<int32> first;"
    acquire = "        first = clyth_acquire_cell();"
    assignment = "        observed = first;"
    source = prelude.replace(declaration, "    view<CPointer<int32>> observed;\n" + declaration, 1)
    source = source.replace("        second = clyth_acquire_cell();",
                            assignment + "\n        second = clyth_acquire_cell();", 1)
    fields = compile_case("field", source)
    if b"%T.NativeCellPair = type {ptr, ptr, ptr}" not in fields:
        raise ValueError("borrowed field needs a single pointer slot")
    ir = work / "with-field.ll"
    ir.write_bytes(fields)
    audit_ir("borrowed", ir)
    before = source.replace(assignment, "").replace(acquire, assignment + "\n" + acquire)
    compile_case("early", before, "native view lacks live backing")
    compile_case("self", source.replace(assignment, "        observed = observed;"),
                 "native view requires an owning CPointer field")
    compile_case("uninitialised", source.replace(assignment, ""), "incomplete native initialization")
    compile_case("twice", source.replace(assignment, assignment + "\n" + assignment),
                 "duplicate initialization")
    compile_case("pointee", source.replace(declaration, "    CPointer<uint8> first;"),
                 "this native contract requires CPointer<int32>")
    first = "clyth_release_cell(this.first);"
    second = "clyth_release_cell(this.second);"
    compile_case("mismatch", source.replace("releaseDMARegion(this.memory);",
                                          "clyth_release_cell(this.memory);"),
                 "release does not match acquisition provenance")
    compile_case("unbound", source.replace(first, ""), "missing native cleanup binding")
    compile_case("nonowner", source.replace(first, "clyth_release_cell(this.observed);"),
                 "cannot release a borrowed CPointer")
    compile_case("order", source.replace(second, first),
                 "release each pointer once in reverse acquisition order")
    compile_case("extra", source.replace(first, first + first),
                 "unexpected operation after native releases")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True)
    sdk = args.sdk.resolve(strict=True)
    cli = sdk / "bin/clythc"
    link = sdk / "libexec/zig-c.sh"
    fixture = ROOT / "tests/conformance"
    env = os.environ | {"TMPDIR": str(work), "ZIG_GLOBAL_CACHE_DIR": str(work / ".build/clythc/zig-global"),
                        "ZIG_LOCAL_CACHE_DIR": str(work / ".build/clythc/zig-local")}
    logs = []

    def run(label, command, *, rc=0, environment=env, require=()):
        args = list(map(str, command))
        result = subprocess.run(args, cwd=work, env=environment, capture_output=True, text=True)
        output = result.stdout + result.stderr
        log = json.dumps(args) + "\n" + output
        (work / (label + ".log")).write_text(log)
        if result.returncode != rc or any(text not in output for text in require):
            raise ValueError(f"{label}: wanted {rc} and {require}, observed {result.returncode}\n{output}")
        logs.append(label)

    def observed(label, src, names, descriptors=False):
        path = work / (label + ".o")
        options = []
        for name in names:
            prefix = "__wrap_descriptor_" if descriptors and name in ("malloc", "calloc") else "__wrap_"
            options.extend(("--redefine-sym", name + "=" + prefix + name))
        run(label, ["objcopy", *options, src, path])
        return path

    # Intercept only the allocation/cleanup calls of the translation under
    # test. The real implementations remain linked once, unmodified.
    memory = ["malloc", "free", "calloc", "realloc"]
    raw = ["clyth_acquire_cell", "clyth_release_cell"]
    run("compile-program", [cli, "build", fixture / "native-pair.clyth", "--emit-llvm", work / "program.ll",
                             "-o", work / "ordinary"])
    run("execute-program", [work / "ordinary"])
    def audit_ir(label, ir):
        """Check successful construction and failure at each acquisition."""
        directory = work / label
        directory.mkdir()
        def check(step, *args, **kwargs):
            run(label + "-" + step, *args, **kwargs)

        check("compile-callers", [link, "-c", "-g0", ir, "-o", directory / "callers.o"])
        program = observed(label + "-callers", directory / "callers.o", memory + raw, True)
        platform = observed(label + "-platform", sdk / "lib/platform.o", memory)
        audit = directory / "audit"
        check("link-audit", [link, "-g0", program, platform, sdk / "lib/standard.o", sdk / "lib/allocator.o",
                           fixture / "audit.c", "-o", audit])
        for fail, expected, acquired, attempts, order in (
            (0, 0, 4, 4, " 1 3 2 4"), (1, 1, 0, 1, ""), (2, 1, 1, 2, " 1"),
            (3, 1, 2, 3, " 2 1"), (4, 1, 3, 4, " 3 2 1")
        ):
            check("fail-" + str(fail), [audit], rc=expected,
                environment=env | {"CLYTH_AUDIT_FAIL_AT": str(fail)},
                require=(f"CLEANUP live=0 acquired={acquired} released={acquired} attempts={attempts}\n",
                         "release-order" + order + "\n"))

    audit_ir("plain", work / "program.ll")
    check_pointer_fields(sdk, fixture, work, env, logs, audit_ir)
    provider = work / "dma.o"
    run("build-test-provider", [link, "-g0", "-c", fixture / "dma-provider.c", "-o", provider])
    run("build-dma", [cli, "build", fixture / "dma.clyth", "--link-object", provider, "-o", work / "dma"])
    run("run-dma-transfer", [work / "dma"], require=("provider released original address",))
    run("reject-untrusted-foreign", [cli, "build", fixture / "native-forgery.clyth", "-o", work / "invalid"],
        rc=1, require=("trusted declaration outside compiler-owned library",))
    for name, field in (("owner", "CPointer<int32>"), ("view", "view<CPointer<int32>>")):
        path = work / (name + ".clyth")
        path.write_text(f"struct Untrusted {{ {field} memory; }}\nint32 main() {{ return 0; }}\n")
        run("reject-application-" + name, [cli, "build", path, "-o", work / "invalid"],
            rc=1, require=("CPointer requires an approved native adapter",))
    (work / "checks.json").write_text(json.dumps(logs, indent=2) + "\n")
    print(f"{len(logs)} native resource checks passed")


if __name__ == "__main__":
    main()
