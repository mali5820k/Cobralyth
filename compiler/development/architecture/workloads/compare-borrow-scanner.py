#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Measure three equivalent borrows and a direct-owner control around the shipped scanner."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import statistics
import subprocess
import time

ROOT = Path(__file__).resolve().parents[4]
FORMS = {"implicit": ("share", "Vector<int32> ids=tokens;"),
         "short": ("copy", "Vector<int32> ids=view tokens;"),
         "full": ("copy", "view<Vector<int32>> ids=tokens;"),
         "direct-owner": ("copy", "")}


def measure(compiler, work, rounds, trials, build_trials):
    work.mkdir(parents=True)
    src = (ROOT / "compiler/selfhost/specialize.clyth").read_text()
    scanner = src[src.index("int32 closeAngle("):src.index("int32 findTemplates()")]
    mod = work / "scanner.cmod"
    helper = work / "scanner.clyth"
    helper.write_text('module-semantics: copy-by-default\n'
                      'vector<int32> kinds=new vector<int32>();\n'
                      'exception Syntax { Unterminated }\n'
                      'int32 error(string msg){raise Syntax.Unterminated(msg);}\n'
                      'void addKind(int32 k){kinds.push(k);}\n' + scanner)
    env = dict(os.environ, XDG_CACHE_HOME=str(work / "cache"), XDG_DATA_HOME=str(work / "data"))
    def run(*args):
        p = subprocess.run(args, cwd=work, env=env, capture_output=True)
        if p.returncode:
            raise RuntimeError(p.stderr.decode(errors="replace"))
        return p.stdout
    run(compiler, "build-module", helper, "--name", "scanner", "-o", mod)
    result = {"compiler": json.loads(run(compiler, "--metadata")), "rounds": rounds,
              "scannerSha256": sha256(scanner.encode()).hexdigest(), "trials": trials,
              "cpu": min(os.sched_getaffinity(0)), "expectedSum": (rounds // 2) * 11 + (rounds % 2) * 5,
              "units": "elapsed nanoseconds per scanner call, including program start divided by rounds",
              "forms": {}}
    for spelling, (mode, decl) in FORMS.items():
        src = work / (spelling + ".clyth")
        writer = "tokens" if spelling == "direct-owner" else "ids"
        src.write_text(f'''module-semantics: {mode}-by-default
import scanner
int32 main(){{
    addKind(1); addKind(60); addKind(1); addKind(60); addKind(1); addKind(62); addKind(62);
    Vector<int32> tokens=[0,1,2,3,4,5,6]; {decl}
    int32 step=0; int32 sum=0;
    while(step<{rounds}){{
        if(step%2==0){{{writer}[3]=2;}}else{{{writer}[3]=3;}}
        sum=sum+closeAngle(tokens,2,7); step=step+1;
    }}
    emitNumber(sum); return 0;
}}
''')
        exe = work / spelling
        run(compiler, "build", src, "--module", "scanner=" + str(mod), "-o", exe)
        code = run("objcopy", "-O", "binary", "--only-section=.text", exe, "/dev/stdout")
        result["forms"][spelling] = {"textSha256": sha256(code).hexdigest(), "samples": []}
    if len({entry["textSha256"] for entry in result["forms"].values()}) != 1:
        raise ValueError("different machine code for equivalent scanner borrows; inspect before drawing conclusions")
    affinity = os.sched_getaffinity(0)
    try:
        os.sched_setaffinity(0, {result["cpu"]})
        for trial in range(-1, trials):
            order = list(FORMS)
            rotate = trial % len(order)
            for name in order[rotate:] + order[:rotate]:
                start = time.perf_counter_ns()
                actual = run(work / name)
                elapsed = time.perf_counter_ns() - start
                if actual != str(result["expectedSum"]).encode():
                    raise ValueError((name, actual, result["expectedSum"]))
                if trial >= 0:
                    result["forms"][name]["samples"].append(elapsed / rounds)
    finally:
        os.sched_setaffinity(0, affinity)
    for name, row in result["forms"].items():
        row["median"] = statistics.median(row["samples"])
        row["range"] = [min(row["samples"]), max(row["samples"])]
        print(name, row["median"], row["range"], row["textSha256"])
    if build_trials:
        # Isolate the cost of compiling the helper from compiling a caller
        # that can consume its unchanged interface. Time only successful
        # driver commands. OS and toolchain file caches remain warm.
        builds = {name: {"helperAndCallerMs": [], "callerOnlyMs": []} for name in FORMS}
        build_dir = work / "compile-times"
        build_dir.mkdir()
        for trial in range(build_trials):
            order = list(FORMS)
            rotation = trial % len(order)
            for name in order[rotation:] + order[:rotation]:
                unit = build_dir / f"{name}-{trial}.cmod"
                app = build_dir / f"{name}-{trial}"
                use = ("--module", "scanner=" + str(unit), "-o", app)
                start = time.perf_counter_ns()
                run(compiler, "build-module", helper, "--name", "scanner", "-o", unit)
                run(compiler, "build", work / (name + ".clyth"), *use)
                builds[name]["helperAndCallerMs"].append((time.perf_counter_ns() - start) / 1e6)
                app.unlink()
                start = time.perf_counter_ns()
                run(compiler, "build", work / (name + ".clyth"), *use)
                builds[name]["callerOnlyMs"].append((time.perf_counter_ns() - start) / 1e6)
                code = run("objcopy", "-O", "binary", "--only-section=.text", app, "/dev/stdout")
                assert sha256(code).hexdigest() == result["forms"][name]["textSha256"]
                assert run(app) == str(result["expectedSum"]).encode()
        result["compileTimes"] = builds
        print("Compiler-driver wall time in ms, toolchain cache warm; helper+caller / caller with a compiled helper")
        for name, samples in builds.items():
            print(name, *(round(statistics.median(v), 2) for v in samples.values()))
    (work / "results.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("compiler", type=Path)
    p.add_argument("work", type=Path)
    p.add_argument("--rounds", type=int, default=4000000)
    p.add_argument("--trials", type=int, default=15)
    p.add_argument("--build-trials", type=int, default=0, help="measure full and module-reusing builds separately")
    a = p.parse_args()
    if not (1 <= a.rounds <= 300000000 and a.trials >= 3):
        p.error("choose 1..300000000 rounds and at least 3 trials")
    if a.build_trials < 0:
        p.error("build trials must be nonnegative")
    measure(a.compiler.absolute(), a.work.resolve(), a.rounds, a.trials, a.build_trials)
