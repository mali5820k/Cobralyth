#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise CDB's public Clyth module, CLI, GUI protocol and actual recorder executables."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
U32 = struct.Struct("<I")


def event(kind, thread, frame, obj, target, line, name, value=b"", file=b"sample.clyth"):
    return struct.pack("<B6I",kind,thread,frame,obj,target,line,1) + b"".join(
        U32.pack(len(s))+s for s in (file,name,value))


def encoded(*events):
    return b"CDBT\x01"+U32.pack(len(events))+b"".join(events)


def actions(*ids):
    return b''.join(struct.pack("<7i",int(i!=0),i,0,0,0,1160,760) for i in ids)

def frames(payload):
    scenes = []
    while payload:
        size, = U32.unpack_from(payload)
        chunk = payload[4:4+size]
        assert len(chunk) == size
        payload = payload[4+size:]
        assert U32.unpack_from(chunk)[0] == 1128748338
        pos = 8
        labels = []
        while pos<len(chunk):
            _, _, _, _, _, _, _, length = struct.unpack_from("<8I",chunk,pos)
            pos += 32
            labels.append(chunk[pos:pos+length].decode())
            pos += length
        assert pos == size
        scenes.append(labels)
    return scenes


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("build",type=Path,help="CDB build directory")
    params = args.parse_args()
    build = params.build.resolve()
    names = []
    def run(executable,*argv, status=0, data=None):
        result = subprocess.run([executable,*argv],cwd=work,capture_output=True,input=data,timeout=15)
        assert result.returncode==status,(executable,argv,result.returncode,result.stdout[-800:],result.stderr[-800:])
        return result.stdout
    def cli(*argv,**kw):
        return run(build/"cdb",*argv,**kw)
    with tempfile.TemporaryDirectory(dir=build) as temp:
        work=Path(temp)
        trace=work/"ledger recording"
        run(build/"ledger",trace)
        digest=hashlib.sha256(trace.read_bytes()).hexdigest()
        assert b"11 valid events" in cli("verify",trace)
        original=cli("timeline",trace)
        assert len(original.splitlines())==11
        for row in original.decode().splitlines():
            _,loc=row.split("ledger.clyth:",1); line=int(loc.split(":")[0])
            assert f',{line},' in (HERE/"examples/ledger.clyth").read_text().splitlines()[line-1]
        names.append("native-source-witnesses")
        assert b"step 8 " in cli("break",trace,"ledger.clyth","27")
        assert b"step 8 " in cli("rbreak",trace,"ledger.clyth","27","10")
        cli("break",trace,"ledger.clyth","27","8",status=3)
        assert cli("back",trace,"6")==cli("where",trace,"5")==cli("next",trace,"4")
        cli("back",trace,"0",status=3); cli("next",trace,"10",status=3)
        names.append("forward-reverse-breakpoint-and-edges")
        assert b"frame 2  deposit" in cli("stack",trace,"5","1")
        assert b"frame 1  account" in cli("stack",trace,"5","1")
        assert b"frame 2  deposit" not in cli("stack",trace,"6","1")
        assert b"live owner at step 7" in cli("get",trace,"8","1","accountView")
        assert b"binding moved at step 7" in cli("get",trace,"8","1","balance")
        assert b"backing destroyed at step 9" in cli("get",trace,"9","1","accountView")
        cli("get",trace,"10","1","accountView",status=3)
        names.append("scope-view-transfer-destruction")
        assert b"step 7 " in cli("over",trace,"3")
        assert b"step 7 " in cli("out",trace,"5")
        cli("out",trace,"0",status=3)
        locals_=cli("locals",trace,"8","1")
        assert all(name in locals_ for name in (b"accountView",b"saved",b"endingBalance"))
        assert cli("locals",trace,"10","1")==b""
        history=cli("lifetime",trace,"9","1")
        assert [int(row.split()[1]) for row in history.splitlines()]==[1,2,7,9]
        names.append("frame-stepping-binding-enumeration-object-history")
        cli("export",trace,"roundtrip"); assert (work/"roundtrip").read_bytes()==trace.read_bytes()
        cli("session",trace,"5","ledger.clyth","27","saved")
        assert b"breakpoint ledger.clyth:27" in cli("resume",trace,"saved"); names.append("session-and-trace-roundtrip")
        branch=work/"other run"
        run(HERE/"branch.sh",build/"cdb",build/"ledger",trace,"3","73",branch)
        assert b"endingBalance = 73" in cli("get",branch,"8","1","endingBalance")
        cli("verify-branch",trace,"3","42",branch,status=1)
        cli("resume",branch,"saved",status=1)
        run(HERE/"branch.sh",build/"cdb",build/"ledger",trace,"5","73",work/"failed",status=1)
        assert not (work/"failed").exists()
        run(HERE/"branch.sh",build/"cdb",build/"ledger",trace,"3","1",trace,status=2)
        assert hashlib.sha256(trace.read_bytes()).hexdigest()==digest
        names.append("changed-input-reexecution-atomic-branch")
        tape=work/"inputs"
        run(build/"tape",tape)
        run(build/"tape","exact","",tape)
        assert tape.read_bytes()==(work/"exact").read_bytes() and b"agree" in cli("diff",tape,"exact")
        run(HERE/"branch.sh",build/"cdb",build/"tape",tape,"1","8","fork")
        cli("verify-tape",tape,"1","8","fork")
        assert b"sum = 15" in cli("get","fork","4","1","sum")
        delta=cli("diff",tape,"fork",status=3)
        assert b"divergence at step 1" in delta and b"initial = 0" in delta and b"initial = 8" in delta
        corrupt=(work/"fork").read_bytes().replace(b"increase",b"newInput")
        (work/"changed-site").write_bytes(corrupt)
        cli("verify-branch",tape,"1","8","changed-site")
        cli("verify-tape",tape,"1","8","changed-site",status=1)
        run(build/"tape","refork","",work/"fork")
        assert (work/"refork").read_bytes()==(work/"fork").read_bytes()
        names.append("two-input-tape-exact-replay-rebranch-and-site-mismatch")
        run(build/"workers","threads"); assert b"seed = 16" in cli("get","threads","7","1","seed")
        assert b"seed = 26" in cli("get","threads","7","2","seed"); names.append("two-native-workers-returned-observations")
        heads=cli("threads","threads","7")
        assert heads.count(b"  enter  thread ")==2
        assert b"thread 1  frame 1" in heads and b"thread 2  frame 2" in heads
        assert b"thread 1  frame 1" not in cli("threads","threads","8")
        assert cli("threads","threads","9")==b""
        sc=frames(run(build/"cdb-gui","threads",data=actions(2,2,2,22,2000,2000,0)))
        assert any('Thread 1   sample' in row for row in sc[4])
        assert any('Thread 2   sample' in row for row in sc[4])
        assert 'Step 3 of 9' in sc[6] and 'seed = 12' in sc[6]
        names.append("inspect-another-live-thread-without-moving-cursor")
        pauses=run(build/"live","live",data=b"s\nc\nq\n")
        assert pauses.count(b"Stopped") == 3 and b"live.clyth:17" in pauses
        assert b"5 valid events" in cli("verify","live"); names.append("live-breakpoint-step-continue-quit")
        sc=frames(run(build/"cdb-gui",trace,"ledger.clyth","27",data=actions(2,3,1,0)))
        assert len(sc)==4 and all(f"Step {i} of 10" in scene for i,scene in zip((0,1,8,7),sc))
        assert "Alive at step" in sc[3] and any("Object 1" in s for s in sc[3]); names.append("gui-next-break-and-back")
        sc=frames(run(build/"cdb-gui",trace,"ledger.clyth","27",data=actions(3,20,500002,23,2000,0)))
        assert any('accountView' in row for row in sc[2])
        assert 'Step 2 of 10' in sc[3] and any('own    balance' in row for row in sc[4])
        assert 'Step 1 of 10' in sc[5]
        names.append("gui-select-live-view-follow-object-to-acquisition")
        sc=frames(run(build/"cdb-gui",trace,data=actions(2,2,2,2,2,21,2001,0)))
        assert 'Frame 2   deposit' in sc[-2] and 'Frame 1   account' in sc[-2]
        assert 'Thread 1   /   Frame 1' in sc[-1] and 'Step 5 of 10' in sc[-1]
        assert any('accountView' in row for row in sc[-1])
        names.append("graphical-stack-selection-keeps-cursor-and-shows-caller-locals")
        start=event(1,1,1,0,0,1,b"main"); acquire=event(4,1,1,1,0,2,b"owner")
        leave=event(2,1,1,0,0,4,b""); destroy=event(7,1,1,1,0,3,b"")
        dump=event(9,1,1,0,0,2,b"bytes",b"\x00\x1b\xff")
        (work/"binary").write_bytes(encoded(start,dump,leave))
        assert b"\\x00\\x1b\\xff" in cli("get","binary","1","1","bytes")
        cli("export","binary","binary2"); assert (work/"binary2").read_bytes()==(work/"binary").read_bytes()
        names.append("counted-binary-values-and-terminal-escaping")
        valid=encoded(start,acquire,destroy,leave)
        defects=[b"",b"CDBT\x02"+valid[5:],valid[:-1],valid+b"X",valid[:5]+U32.pack(999999)+valid[9:],
                 encoded(start,acquire,leave),encoded(start,acquire,destroy,destroy),encoded(start,start),
                 encoded(start,event(6,1,1,1,1,2,b"invalid")),encoded(event(1,2,1,0,0,1,b"thread-gap")),
                 encoded(start,event(3,1,2,0,0,2,b"wrong-frame")),encoded(start,acquire,event(6,1,1,1,4,2,b"missing-destination"))]
        for sample in defects:
            (work/"bad").write_bytes(sample); cli("verify","bad",status=1)
        names.append("malformed-or-invalid-lifecycle-rejections")
        # Correctly structured traces can still disagree about the original execution.
        (work/"prefix").write_bytes(trace.read_bytes().replace(b"accountView",b"altNameView",1))
        cli("verify","prefix")
        cli("verify-branch",work/"prefix","3","73",branch,status=1)
        names.append("independent-prefix-verification")
    sdk=json.loads(subprocess.check_output([os.environ.get("CLYTHC",ROOT/"dist/clythc"),"--metadata"]))
    binaries={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [build/n for n in ("cdb","cdb-gui","ledger","live","workers","cdb.cmod")]}
    (build/"qualification.json").write_text(json.dumps(dict(release=sdk["release"],groups=names,
        malformedInputs=len(defects),elfAndModuleSha256=binaries,referenceTraceSha256=digest),indent=2)+"\n")
    print(f"{len(names)} CDB checks passed, including {len(defects)} rejected trace inputs")


if __name__=="__main__":
    main()
