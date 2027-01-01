# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise a binary frame decoder against two independently compiled modules."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from exit_contracts import qualify as qualify_exit_contracts
from callback_contracts import qualify as qualify_callbacks, qualify_frame_visitor
from borrow_probes import qualify_borrows
from exception_probes import build_audit, qualify_edges

HERE = Path(__file__).resolve().parent


def qualify(sdk, work):
    work.mkdir(parents=True, exist_ok=True)
    compiler = sdk / "bin/clythc"
    bindings = []
    modules = []
    results = {}
    env = dict(os.environ, TMPDIR=str(work), CLYTH_ZIG_TARGET=os.uname().machine + "-linux-musl")

    env.setdefault("ZIG_GLOBAL_CACHE_DIR", str(work / "zig-global"))
    env.setdefault("ZIG_LOCAL_CACHE_DIR", str(work / "zig-local"))

    def run(*args, reject=None):
        result = subprocess.run(args, cwd=work, env=env, capture_output=True, text=True)
        if reject is None:
            if result.returncode:
                raise RuntimeError(f"{args}\n{result.stdout}{result.stderr}")
        elif not result.returncode or reject not in result.stderr + result.stdout:
            raise AssertionError(f"Expected {reject}: {args}\n{result.stderr}{result.stdout}")
        return result

    for name in ("samples", "dispatch"):
        module = work / (name + ".cmod")
        run(compiler, "build-module", HERE / (name + ".clyth"), "--name", name, *bindings, "-o", module)
        bindings.extend(("--module", f"{name}={module}"))
        obj = work / (name + ".o")
        obj.write_bytes(subprocess.check_output(["ar", "p", module, "unit.o"]))
        run("objcopy", "--redefine-sym", "free=frame_audit_free", obj)
        modules.append(obj)

    source = (HERE / "app/main.clyth").read_text()
    project_app = work / "project-frame"
    run(compiler, "build", HERE / "app", *bindings, "-o", project_app)
    frames = [(bytes([1, 1, 2, 0]), "520 261\n"), (bytes([4, 0, 255, 1]), "1032 517\n")]
    text_sections = []
    for style, mode in (("share", "share"), ("copy", "copy"), ("full", "copy")):
        binding = {"share": "Calibration prior=current;", "copy": "Calibration prior=view current;",
                   "full": "view<Calibration> prior=current;"}[style]
        mode_source = source.replace("Calibration prior=current;", binding)
        program = f"module-semantics: {mode}-by-default\n" + mode_source
        def build(label, content, *, rejection=None):
            path = work / f"{style}-{label}.clyth"
            path.write_text(content)
            binary = path.with_suffix("")
            ir = path.with_suffix(".ll")
            result = run(compiler, "build", path, *bindings, "--emit-llvm", ir, "-o", binary, reject=rejection)
            if rejection:
                path.with_suffix(".log").write_text(result.stdout + result.stderr)
            return binary, ir

        binary, ir = build("frame", program)
        for data, expected in frames:
            (work / "frame.bin").write_bytes(data)
            assert run(binary).stdout == expected
            assert run(project_app).stdout == expected
        native_text = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", binary, "/dev/stdout"])
        text_sections.append(native_text)
        llvm = ir.read_text()
        # Compare the emitted calls with a decoder that reads the current
        # owner directly on the preserving edge and never creates the alias.
        direct, direct_ir = build("direct", program.replace("    "+binding+"\n", "")
                                  .replace("gain=prior.gain;", "gain=current.gain;"))
        assert run(direct).stdout == frames[-1][1]
        direct_text = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", direct, "/dev/stdout"])
        assert native_text == direct_text, "borrow changed decoder executable code"
        if mode == "share":
            # The spelling cannot change destruction timing. On this
            # particular edge the old object dies at the assignment.
            for spelling, declaration in (("short", "Calibration prior=view current;"),
                                          ("full", "view<Calibration> prior=current;")):
                guarded, _ = build("guarded-"+spelling, program.replace(binding, declaration))
                assert run(guarded).stdout == frames[-1][1]
                assert subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text",
                                                guarded, "/dev/stdout"]) == direct_text

        def calls(text):
            body = re.search(r"^define internal [^\n]+ @k\.result\.decode\([^\n]+\n(.*?)^}", text, re.M | re.S)
            assert body
            return Counter(re.findall(r"\bcall [^\n@]+@([\w.]+)\(", body[1]))
        emitted = calls(llvm)
        assert emitted == calls(direct_ir.read_text())
        audit = work / f"{style}-audit"
        build_audit(run, sdk, ir, modules, 3, audit)
        assert run(audit).stdout == frames[-1][1]

        changes = {
            "flag-write": ("offset=offset+1;", "offset=offset+1; recalibrate=false;"),
            "same-edge": ("if (!recalibrate)", "if (recalibrate)"),
            "in-gap": ("int32 offset=1;", "int32 offset=prior.gain;"),
            "past-guard": ("int32 total=gain*", "gain=prior.gain; int32 total=gain*"),
            "after-forward": ("return total;", "return measured(first)+total;"),
        }
        # The decoder above never needs prior on the replacing edge. Its
        # old calibration must still drop immediately (12). When the edge
        # can actually use prior, share mode keeps it until scope exit
        # (21), including unwind. Projected elements never get this rule.
        retained = {"flag-write": "1032 1032", "same-edge": "517 1032",
                    "in-gap": "1033 518", "past-guard": "1032 1032"}
        for label, (original, replacement) in changes.items():
            changed = program.replace(original, replacement)
            if mode == "share" and label in retained:
                for spelling, declaration in (("plain", binding), ("short", "Calibration prior=view current;"),
                                               ("full", "view<Calibration> prior=current;")):
                    source_case = changed.replace(binding, declaration).replace("drops!=12", "drops!=21")
                    app, _ = build(label+"-"+spelling, source_case)
                    assert run(app).stdout == retained[label]+"\n", (label, spelling)
            else:
                build(label, changed, rejection="CLY2101")
        catch = "try { finishSamples(rows,true); } catch (FrameError.Discarded e) { BODY }"
        # Ensure the stale read itself is rejected on the exceptional edge.
        probe = program.replace("finishSamples(rows,discard);", catch.replace("BODY", "return first.value;"))
        build("caught-stale", probe, rejection="CLY2101")
        probe = program.replace("finishSamples(rows,discard);", catch.replace("BODY", "return cast<int32>(rows.size());"))
        entry = "int32 main() { return decode(true,true); }"
        probe = probe.split("int32 main() {")[0] + entry
        caught, _ = build("caught-live-descriptor", probe)
        run(caught)  # clear completed before the handler and rows.size() is zero
        probe = probe.replace("finishSamples(rows,true);", "stopSamples(rows);").replace(
            "return cast<int32>(rows.size());", "return first.value-4;")
        preserved, _ = build("caught-preserved", probe)
        run(preserved)  # first is live on the exceptional edge, with its original value

        # An indirect scalar call has no verified backing-preservation summary.
        # Compile its otherwise identical control to rule out a syntax rejection.
        callback = program.replace("int32 decode(bool recalibrate,bool discard)",
            "int32 identity(int32 n) { return n; }\nint32 decode(bool recalibrate,bool discard,int32(int32) visit)")
        callback = callback.replace("retainSamples(rows);", "visit(offset);").replace("false,false);", "false,false,identity);")
        callback = callback.replace("true,false);", "true,false,identity);").replace("true,true);", "true,true,identity);")
        build("opaque-control", callback.replace("gain=prior.gain;", "gain=current.gain;"))
        build("opaque", callback, rejection="CLY2101")
        results[style] = {"outputs": [s.strip() for _, s in frames], "audited_decodes": 3, "decode_ir_calls": dict(emitted),
                         "text_sha256": hashlib.sha256(native_text).hexdigest()}
    assert all(text == text_sections[0] for text in text_sections), "borrow spellings changed native instructions"

    qualify_borrows(run, compiler, sdk, work, bindings)
    qualify_edges(run, compiler, sdk, work, bindings, modules[0])
    qualify_callbacks(sdk, work / "callback-contracts")
    qualify_exit_contracts(sdk, work / "exit-contracts")
    qualify_frame_visitor(run, compiler, sdk, work, bindings, modules)

    # Rebuild the leaf with identical signatures and an unconditional clear.
    # Old dispatch must be rejected. Its rebuilt summary must expire first.
    changed = work / "changed-samples.clyth"
    changed.write_text((HERE / "samples.clyth").read_text().replace("if (discard) { samples.clear(); }", "samples.clear();"))
    leaf = work / "changed-samples.cmod"
    run(compiler, "build-module", changed, "--name", "samples", "-o", leaf)
    changed_bindings = ["--module", f"samples={leaf}"]
    result = run(compiler, "build", HERE / "app/main.clyth", *changed_bindings, *bindings[2:],
                 "-o", work / "stale-dependency", reject="mismatched")
    (work / "stale-dependency.log").write_text(result.stderr + result.stdout)
    dispatch = work / "changed-dispatch.cmod"
    run(compiler, "build-module", HERE / "dispatch.clyth", "--name", "dispatch", *changed_bindings, "-o", dispatch)
    for style, mode, binding in (("share", "share", "Calibration prior=current;"),
                                 ("short", "copy", "Calibration prior=view current;"),
                                 ("full", "copy", "view<Calibration> prior=current;")):
        probe = work / f"changed-caller-{style}.clyth"
        probe.write_text(f"module-semantics: {mode}-by-default\n"+source.replace(
            "Calibration prior=current;", binding).replace("gain=prior.gain;", "gain=current.gain;"))
        result = run(compiler, "build", probe, *changed_bindings, "--module", f"dispatch={dispatch}",
                     "-o", probe.with_suffix(""), reject="CLY2101")
        probe.with_suffix(".log").write_text(result.stderr+result.stdout)
    (work / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print("Frame reader passed in both modes, including separately compiled effects, exceptional cleanup and native code comparison.")


if __name__ == "__main__":
    qualify(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
