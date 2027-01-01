#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the compiled Clyth scene decoder, input dispatcher and GPU vertex stream."""
import argparse
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

STUDIO=1128748338

def pack(*values):
    return struct.pack("<"+"i"*len(values),*values)

def frame(data):
    return pack(len(data))+data

def widget(role, action, text, x=10):
    return pack(role,0,action,x,10,80,25,len(text))+text

def run(binary,scenes,events):
    with tempfile.TemporaryDirectory() as scratch:
        root=Path(scratch)
        (root/"scenes").write_bytes(scenes)
        # Keep the fixed four-descriptor native contract local to the child.
        p=subprocess.run(["sh","-c",'exec 3<"$2" 4>"$3"; exec "$1"', "renderer",binary,root/"scenes",root/"events"],
                         input=b"".join(pack(*e,400,260) for e in events),capture_output=True,timeout=10)
        return p,(root/"events").read_bytes()

def meshes(raw):
    lengths=[]
    while raw:
        n,=struct.unpack_from("<I",raw)
        assert n<=len(raw)-4 and n%72==0
        lengths.append(n);raw=raw[n+4:]
    return lengths

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("renderer",type=Path)
    binary=ap.parse_args().renderer.resolve(strict=True)
    scene=frame(pack(STUDIO,0)+widget(12,41,b"OK"))
    event=[(1,0,0,0,0),(2,0,0,200,100),(2,0,0,20,20),(3,0,0,20,20),(4,0,0,20,20),(0,0,0,0,0)]
    p,actions=run(binary,scene*3,event)
    assert p.returncode==0,p.stderr
    frames=meshes(p.stdout)
    assert len(frames)==5 and frames[0]>0 and frames[1]==0 and all(x>0 for x in frames[2:])
    assert list(struct.iter_unpack("<7i",actions))==[(2,0,0,0,0,400,260),(1,41,0,20,20,400,260),(0,0,0,0,0,400,260)]
    def label_geometry(text):
        src=frame(pack(STUDIO,0)+widget(7,0,text.encode()))
        child,_=run(binary,src*2,[(1,0,0,0,0),(0,0,0,0,0)])
        assert child.returncode==0,child.stderr
        return child.stdout
    assert len({label_geometry(c) for c in ("é","Ω","Ж","→","?", "✓")})==6
    assert label_geometry("🐈")==label_geometry("?")
    # Logical y of the last vertex of the label's final quad. Flat
    # glyphs share a baseline while descenders still extend below it.
    def bottom(c):
        return struct.unpack_from("<h",label_geometry(c),-10)[0]
    assert len({bottom(c) for c in "HilLztek1TrhE"})==1
    assert bottom("g")>bottom("H")
    # Closing before the first configure must still close the application.
    p,actions=run(binary,scene,[(0,0,0,0,0)])
    assert p.returncode==0 and actions==pack(0,0,0,0,0,400,260)
    # Reuse caption storage only on exact equality, including encoded length.
    before=frame(pack(STUDIO,0)+widget(7,0,b"ABC")+widget(7,0,b"retired",x=100))
    updated=frame(pack(STUDIO,0)+widget(7,0,b"XBC"))
    p,_=run(binary,before+updated,[(1,0,0,0,0),(0,0,0,0,0)])
    baseline=label_geometry("XBC")
    assert p.returncode==0 and p.stdout==baseline
    legacy=frame(pack(0,41,10,10,80,25,2)+b"OK")
    p,actions=run(binary,legacy*2,event)
    assert p.returncode==0 and actions==pack(41,0) and len(meshes(p.stdout))==5
    for bad in (pack(0),pack(1048577),frame(pack(STUDIO)),frame(pack(STUDIO,-1)),frame(pack(STUDIO,0,12)),
                frame(pack(STUDIO,0)+widget(27,1,b"x")),frame(pack(STUDIO,0)+widget(7,0,b"a\0b")),
                frame(pack(STUDIO,0,26,6,0,0,0,10,10,0)),frame(pack(0,1,0,0,30,10,24)+b"x")):
        p,_=run(binary,bad,[])
        assert p.returncode!=0,(bad.hex(),p.stderr)
    print("Native renderer passed V1 and Studio frames, unchanged hover, activation, close and nine malformed frames.")

if __name__=="__main__":
    main()
