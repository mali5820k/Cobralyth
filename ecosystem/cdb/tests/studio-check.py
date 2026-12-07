#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Drive the real workbench protocol and verify session transactions offline."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess

ROOT=Path(__file__).resolve().parents[3]

def event(kind,id=0,value=0,x=40,y=250,w=1160,h=760):
    return struct.pack("<7i",kind,id,value,x,y,w,h)

def decode(data):
    result=[]
    while data:
        size,=struct.unpack_from("<I",data)
        frame=data[4:4+size]; data=data[4+size:]
        magic,theme=struct.unpack_from("<2I",frame)
        assert magic==1128748338 and len(frame)==size
        at=8; widgets=[]
        while at<len(frame):
            role,state,id,x,y,w,h,n=struct.unpack_from("<8i",frame,at)
            at+=32
            widgets.append((role,state,id,frame[at:at+n].decode("utf-8")))
            at+=n
        assert at==size
        result.append((theme,widgets))
    return result

def main(out,build,compiler):
    out.mkdir(parents=True)
    source=out/"invoice.clyth"
    shutil.copyfile(ROOT/"examples/cdb-workshop/invoice.clyth",source)
    recorder=out/"invoice recorder"
    subprocess.run([compiler,"build",source,"--module",f"cdb={build}/cdb.cmod","-o",recorder],check=True)
    original=out/"original.cdbt"; branch=out/"branch 5.cdbt"
    subprocess.run([recorder,original,"4"],capture_output=True,check=True)
    prior=original.read_bytes()
    def session(actions,native=False,hosting=True):
        app=[build/"cdb-gui",original,"invoice.clyth","66","--source",source]
        if native: app.append("--native-capture")
        if hosting: app=[build/"cdb-session-host",*app,"--recorder",recorder,"--output",branch]
        p=subprocess.run(app,input=b"".join(actions+[event(0)]),capture_output=True,check=True,timeout=60)
        return decode(p.stdout),p.stderr
    def has(frames,i,role,text):
        return any(k==role and text in msg for k,_,_,msg in frames[i][1])
    click=lambda id:event(1,id)
    seq=[click(3),click(30),click(33),click(53),click(30),click(34),click(51),event(5,51,1),
         event(4,51,53),click(53),click(3),click(32),event(2,w=800,h=570),click(30),click(35),click(30),click(35)]
    frames,stderr=session(seq)
    assert has(frames,1,21,"paid") and has(frames,1,21,"preview")
    assert any(k==26 and "total" in msg for k,_,_,msg in frames[1][1])
    assert any(k==19 and flags==17 and msg=="66" for k,flags,_,msg in frames[1][1])
    assert has(frames,4,7,"Replay verified") and has(frames,10,18,"Semantic branch")
    assert has(frames,11,15,"total = 37") and frames[-1][0]==1
    for index, label in [(0,original.name),(10,branch.name),(15,original.name),(17,branch.name)]:
        assert has(frames,index,8,label), (index,label)
    assert b"Recordings agree at every step" in stderr
    assert b"Recorded prefix and changed input verified." in stderr
    compiled=branch.read_bytes()
    # Refuse to overwrite the previously published branch, even with the same input.
    second,_=session([click(3),click(30),click(34),click(53)])
    assert has(second,-1,7,"already exists") and branch.read_bytes()==compiled
    assert original.read_bytes()==prior
    native,_=session([click(30),click(33),click(30),click(37)],native=True,hosting=False)
    assert has(native,2,7,"no semantic input") and has(native,-1,11,"cdb-debug")
    toggles,_=session([click(3),click(1000),click(11),click(41),click(4000)])
    assert any(role==19 and (state&16) for role,state,_,_ in toggles[2][1])
    assert has(toggles,4,15,"invoice.clyth")
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    receipt={'binarySha256':sha(build/'cdb-gui'),'sessionHostSha256':sha(build/'cdb-session-host'),
             'traceSha256':sha(original),'verifiedBranchSha256':sha(branch),'quantity':5,'total':37,
             'exactReplay':True,'existingDestinationProtected':True,'sourceBreakpointAndSyntax':True,
             'visibleRecordingFilenameVerified':True,'nativeCaptureReplayDisabled':True,'darkLightAndResize':True}
    (out/"qualification.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("out","build","compiler"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args(); main(a.out.resolve(),a.build.resolve(),a.compiler.resolve())
