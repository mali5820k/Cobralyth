#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run the installed CDB tools and capture their unedited combined terminal output."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sdk = args.sdk.resolve(strict=True)
    work = args.out.resolve()
    work.mkdir(parents=True, exist_ok=True)
    if any(work.iterdir()):
        parser.error("choose an empty output directory so the original traces are preserved")
    source = Path(__file__).with_name("invoice.clyth")
    shutil.copyfile(source, work / source.name)
    environment = dict(os.environ, PATH=str(sdk / "bin") + os.pathsep + os.environ["PATH"])
    calls = []
    with (work / "cli-session.txt").open("w") as transcript:
        def run(argv, expected=0):
            line = "$ " + shlex.join(argv) + "\n"
            transcript.write(line)
            sys.stdout.write(line)
            result = subprocess.run(argv, cwd=work, env=environment, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, timeout=90)
            transcript.write(result.stdout)
            sys.stdout.write(result.stdout)
            calls.append({"argv":argv, "exit":result.returncode})
            if result.returncode != expected:
                raise RuntimeError(f"{argv[0]} returned {result.returncode}, expected {expected}")
            transcript.write("\n")
        run(["cdb","--help"])
        run(["clythc","build","invoice.clyth","--module",f"cdb={sdk}/share/clyth/modules/cdb.cmod","-o","invoice"])
        run(["./invoice","ordinary.cdbt","4"])
        def inspect(command, *arguments):
            run(["cdb",command,"ordinary.cdbt",*arguments])
        inspect("verify")
        inspect("timeline")
        inspect("break","invoice.clyth","66")
        inspect("rbreak","invoice.clyth","56","14")
        inspect("where","13")
        inspect("back","13")
        inspect("next","12")
        inspect("stack","10","1")
        inspect("threads","7")
        inspect("locals","10","3")
        inspect("get","4","1","preview")
        inspect("get","13","1","total")
        inspect("object","12","1")
        inspect("lifetime","14","1")
        inspect("get","14","1","preview")
        for action, index in [("over","9"),("out","10"),("line-next","15"),("line-back","17"),
                              ("line-over","16"),("line-out","16")]:
            inspect(action,index)
        inspect("export","exchange.cdbt")
        inspect("diff","exchange.cdbt")
        inspect("session","13","invoice.clyth","66","view.cdbs")
        inspect("resume","view.cdbs")
        run(["./invoice","replay.cdbt","","ordinary.cdbt"])
        inspect("diff","replay.cdbt")
        run(["cdb-branch",str(sdk/"bin/cdb"),"./invoice","ordinary.cdbt","3","5","five.cdbt"])
        inspect("verify-branch","3","5","five.cdbt")
        inspect("verify-tape","3","5","five.cdbt")
        run(["cdb","diff","ordinary.cdbt","five.cdbt"],expected=3)
        run(["cdb","get","five.cdbt","13","1","total"])
    artifacts = [sdk/"bin"/tool for tool in ("cdb","cdb-branch","cdb-gui","clythc")]
    artifacts += [work/name for name in ("invoice.clyth","invoice","ordinary.cdbt","replay.cdbt","five.cdbt","cli-session.txt")]
    (work/"receipt.json").write_text(json.dumps({"commands":calls,"sha256":{
        p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in artifacts}},indent=2)+"\n")

if __name__ == "__main__":
    main()
