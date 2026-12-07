#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Reproduce the installed native CDB example, or verify a completed capture."""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
ap=argparse.ArgumentParser()
ap.add_argument("--bin",type=Path,required=True,help="installed SDK bin directory")
ap.add_argument("--source-dir",type=Path,required=True,help="examples/cdb-workshop directory")
ap.add_argument("--out",type=Path,required=True,help="new output directory, or an existing verified capture")
ap.add_argument("--verify-existing",action="store_true")
args=ap.parse_args()
root=args.bin.resolve(); src=args.source_dir.resolve(); out=args.out.resolve()
out.mkdir(parents=True,exist_ok=True)
exe=out/"quote-debug"; trace=out/"quote.cdbt"; log=out/"debugger.txt"
ctl=root/"cdb"; actions=[]
env=dict(os.environ,LC_ALL="C",DEBUGINFOD_URLS="")
def run(*command,stdin=None):
    actions.append(shlex.join(str(part) for part in command))
    result=subprocess.run(command,env=env,input=stdin,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180,text=True)
    if result.returncode:
        raise RuntimeError(f"{actions[-1]}\n{result.stdout}")
    return result.stdout
stops={6:["units","unitPrice","subtotal"],11:["units","unitPrice","shipping"],13:["subtotal","shipping","due"],19:["units","unitPrice"],21:["due"]}
if not args.verify_existing:
    if exe.exists() or trace.exists():
        ap.error("choose a fresh --out for a new build, or use --verify-existing")
    build=[root/"cdb-build-debug",src/"native.clyth","--compiler",root/"clythc"]
    for loc,names in stops.items():
        build.extend(["--line",str(loc)])
        for n in names:build.extend(["--watch",f"{loc}:{n}"])
    run(*build,"-o",exe)
    log.write_text(run(root/"cdb-debug",exe,stdin=(src/"native.gdb").read_text()))
    (out/"record.txt").write_text(run(root/"cdb-record","--cdb",ctl,"-o",trace,exe))
debugger=log.read_text()
for statement in ["+step","k.result.lineTotal () at native.clyth:6","subtotal = 825","units = 3",
                  "unitPrice = 275","shipping = 125","due = 950","+backtrace 5","exited normally"]:
    assert statement in debugger,statement
assert debugger.count("due = 950")==2 and re.search(r"#1 .*k.result.quote.*native.clyth:11",debugger)
assert re.search(r'Thread 2 .*native.clyth:13',debugger)
timeline=run(ctl,"timeline",trace)
(out/"timeline.txt").write_text(timeline)
sites={int(line):(int(step),int(thread),int(frame)) for step,line,thread,frame in
       re.findall(r"^step (\d+)  .*native.clyth:(\d+):1  line  thread (\d+)  frame (\d+)",timeline,re.M)}
assert set(sites)==set(stops)
assert sites[6][1]==sites[11][1] and sites[6][2]!=sites[11][2] and sites[19][1]!=sites[6][1]
transcript=[]
def inspect(command,params,need):
    data=run(ctl,command,trace,*[str(x) for x in params])
    assert all(x in data for x in need),(command,data,need)
    transcript.append("$ cdb "+command+" quote.cdbt "+" ".join(map(str,params))+"\n"+data.rstrip())
inspect("verify",[],["28 valid events"])
callee,thread,frame=sites[6];worker=sites[11][2]
inspect("line-next",[sites[11][0],thread],[f"step {callee} "])
inspect("stack",[callee,thread],["k.result.lineTotal","k.result.quote"])
inspect("get",[callee,frame,"subtotal"],["0x339"])
inspect("get",[callee,worker,"shipping"],["0x7d"])
inspect("line-out",[callee,thread],[f"step {sites[13][0]} "])
inspect("line-back",[sites[13][0],thread],[f"step {callee} "])
inspect("threads",[callee],[f"thread {sites[19][1]}",f"thread {thread}"])
inspect("get",[sites[21][0],sites[21][2],"due"],["0x3b6"])
(out/"replay.txt").write_text("\n\n".join(transcript)+"\n")
meta=json.loads(Path(str(exe)+".cdb.json").read_bytes())
digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
assert meta["debugElfSha256"]==digest(exe) and meta["sourceSha256"]==digest(src/"native.clyth")
debug=shutil.which("gdb") or shutil.which("gdb.minimal")
summary={"sdk":meta["sdk"],"gdb":run(debug,"--version").splitlines()[0],"sourceSha256":meta["sourceSha256"],
         "debugElfSha256":digest(exe),"traceSha256":digest(trace),"traceBytes":trace.stat().st_size,
         "activeNativeThreads":len(set(s[1] for s in sites.values())),"nativeSnapshots":len(sites),
         "events":len(timeline.splitlines()),"watchedSites":sites,"normalExit":True,
         "subtotalCents":825,"shippingCents":125,"joinedTotalCents":950,
         "scope":"DWARF line stops and integer locals in an instrumented x86-64 musl debug companion. Native trace navigation revisits captured observations."}
(out/"qualification.json").write_text(json.dumps(summary,indent=2)+"\n")
print(json.dumps(summary))
