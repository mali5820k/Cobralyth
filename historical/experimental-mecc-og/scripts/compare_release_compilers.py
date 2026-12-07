#!/usr/bin/env python3
"""Compare independently emitted release units and programs against a pinned Clyth.

All build products stay under --work. No output is normalized for the parity
gate. Function-level summaries identify the first useful divergence separately.
"""
import argparse
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RECEIPT = ROOT / ".build/v1-integration/go/release-reference/receipt.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_manifest(path):
    checked = 0
    for line in path.read_text().splitlines():
        expected, filename = line.split(maxsplit=1)
        target = Path(filename.lstrip("*"))
        if not target.is_absolute():
            target = ROOT / target
        if digest(target) != expected:
            raise ValueError(f"Pinned input changed: {target}")
        checked += 1
    return checked


def functions(text):
    result = {}
    current = None
    for line in text.splitlines(keepends=True):
        if line.startswith("define "):
            match = re.search(r'@([^ (]+)\(', line)
            current = match.group(1) if match else None
            if current is not None:
                result[current] = []
        if current is not None:
            result[current].append(line)
            if line.strip() == "}":
                current = None
    return {name: "".join(lines) for name, lines in result.items()}


def compare_units(reference, actual, work):
    reference_units = {p.name: p for p in reference.glob("unit-*.ll")}
    actual_units = {p.name: p for p in actual.glob("unit-*.ll")}
    results = []
    names = sorted(reference_units.keys() | actual_units.keys(), key=lambda name: int(re.search(r"\d+", name)[0]))
    for name in names:
        row = {"unit": name}
        if name not in reference_units or name not in actual_units:
            row.update(equal=False, missingFrom="reference" if name not in reference_units else "go")
        else:
            ref, go = reference_units[name], actual_units[name]
            row.update(referenceSha256=digest(ref), goSha256=digest(go))
            row["equal"] = row["referenceSha256"] == row["goSha256"]
            if not row["equal"]:
                left, right = ref.read_text(), go.read_text()
                lf, rf = functions(left), functions(right)
                row["missingFunctions"] = sorted(lf.keys() - rf.keys())
                row["extraFunctions"] = sorted(rf.keys() - lf.keys())
                row["differentFunctions"] = [key for key in lf if key in rf and lf[key] != rf[key]]
                row["equalFunctions"] = [key for key in lf if key in rf and lf[key] == rf[key]]
                # Bound the report while preserving the raw files for exact inspection.
                lines = difflib.unified_diff(left.splitlines(), right.splitlines(), fromfile=str(ref), tofile=str(go), n=3)
                from itertools import islice
                (work / (name + ".first.diff")).write_text("\n".join(islice(lines, 180)) + "\n")
                if row["differentFunctions"]:
                    first = row["differentFunctions"][0]
                    (work / (name + ".first-function.diff")).write_text("".join(difflib.unified_diff(
                        lf[first].splitlines(keepends=True), rf[first].splitlines(keepends=True),
                        fromfile="reference:" + first, tofile="go:" + first)))
        results.append(row)
    return results


def build(compiler, source, lane, receipt, jobs, timeout):
    lane.mkdir()
    for name in ("tmp", "zig-local", "zig-global"):
        (lane / name).mkdir()
    environment = dict(os.environ)
    environment.update(receipt["environment"])
    environment.update(TMPDIR=str(lane / "tmp"), ZIG_LOCAL_CACHE_DIR=str(lane / "zig-local"),
                       ZIG_GLOBAL_CACHE_DIR=str(lane / "zig-global"), CLYTH_KEEP_TEMP="1",
                       CLYTH_ZIG=receipt["zig"], CLYTH_OG_RUNTIME_ARCHIVE=receipt["runtimeArchive"],
                       CLYTH_POLICY_COMMAND_LOG=str(lane / "zig.log"), CLYTH_OG_AUDIT="1",
                       CLYTH_ZIG_CC=str(ROOT / ".build/go-og-canonical/zig-release.sh"),
                       CLYTH_ZIG_CXX=str(ROOT / ".build/go-og-canonical/zig-release-cxx.sh"))
    command = [str(compiler), "build", str(source), "--mecc=true", f"-j{jobs}", "-o", str(lane / "program")]
    (lane / "command.txt").write_text(shlex.join(command) + "\n")
    row = {"launcher": str(compiler), "launcherSha256": digest(compiler), "command": command,
           "environment": {key: value for key, value in sorted(environment.items())
                           if key.startswith(("CLYTH_", "ZIG_")) or key == "TMPDIR"}}
    with (lane / "build.log").open("w") as log:
        try:
            proc = subprocess.run(["/usr/bin/time", "-v", "-o", str(lane / "time.txt"),
                                   "timeout", "--signal=TERM", "--kill-after=10", str(timeout), *command],
                                  cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
            row["exit"] = proc.returncode
        except OSError as error:
            row.update(exit=-1, error=str(error))
    text = (lane / "build.log").read_text()
    matches = re.findall(r"temporary build directory: (.+)", text)
    if matches:
        row["temporaryDirectory"] = matches[-1].strip()
        manifest = Path(row["temporaryDirectory"]) / "unit-plan.json"
        if manifest.exists():
            row["unitPlanSha256"] = digest(manifest)
            row["sourceInputs"] = {path: digest(Path(path)) for path in sorted({
                unit["source"] for unit in json.loads(manifest.read_text())})}
    if row["exit"] == 0:
        row["executableSha256"] = digest(lane / "program")
        with (lane / "program.log").open("w") as log:
            run = subprocess.run(["timeout", "--kill-after=2", "10", str(lane / "program")],
                                 cwd=ROOT, env=environment, stdout=log, stderr=subprocess.STDOUT)
        row["programExit"] = run.returncode
        audits = re.findall(r"OG_AUDIT (\{[^\n]+\})", (lane / "program.log").read_text())
        row["audits"] = [json.loads(record) for record in audits]
        row["zeroLive"] = all(all(record.get(key) == 0 for key in ("liveEntities", "liveRegions", "dynamicGuards"))
                              for record in row["audits"])
        row["auditPresent"] = bool(audits)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go", type=Path, required=True)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    parser.add_argument("--jobs", type=int, choices=(4, 8), default=4)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--require-audit", action="store_true",
                        help="Require a zero-live runtime audit from both generated programs")
    options = parser.parse_args()
    work = options.work.resolve()
    if ROOT not in work.parents:
        parser.error("--work must be a fresh directory within this project")
    receipt_path = options.receipt.resolve()
    receipt = json.loads(receipt_path.read_text())
    pins = verify_manifest(receipt_path.parent / receipt["archiveManifest"])
    sources = verify_manifest(receipt_path.parent / receipt["sourceManifest"])
    work.mkdir(parents=True, exist_ok=False)
    source = options.fixture.resolve()
    result = {"fixture": str(source), "fixtureSha256": digest(source), "receipt": str(receipt_path),
              "verifiedArtifactPins": pins, "verifiedSourcePins": sources, "jobs": options.jobs}
    (work / "fixture-source.txt").write_bytes(source.read_bytes())
    for name, compiler in (("reference", Path(receipt["compiler"])), ("go", options.go.resolve())):
        result[name] = build(compiler, source, work / name, receipt, options.jobs, options.timeout)
        (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(name, "build exit", result[name]["exit"], flush=True)
    if all(result[name]["exit"] == 0 for name in ("reference", "go")):
        result["units"] = compare_units(Path(result["reference"]["temporaryDirectory"]),
                                        Path(result["go"]["temporaryDirectory"]), work)
        result["llvmEqual"] = bool(result["units"]) and all(unit["equal"] for unit in result["units"])
        result["executableEqual"] = result["reference"]["executableSha256"] == result["go"]["executableSha256"]
        result["behaviorPassed"] = all(result[name]["programExit"] == 0 and result[name]["zeroLive"]
                                       and (not options.require_audit or result[name]["auditPresent"])
                                       for name in ("reference", "go"))
    result["parityPassed"] = all(result.get(key, False) for key in ("llvmEqual", "executableEqual", "behaviorPassed"))
    (work / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result.get(key) for key in ("parityPassed", "behaviorPassed", "llvmEqual", "executableEqual")}, indent=2))
    return 0 if result["parityPassed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
