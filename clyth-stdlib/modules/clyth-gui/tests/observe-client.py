#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Test-only transparent recorder for frames/events of the unmodified GUI example."""
import json
import struct
import subprocess
import sys


def readn(stream,n):
    data=bytearray()
    while len(data)<n:
        block=stream.read(n-len(data))
        if not block:
            if not data:
                return None
            raise ValueError("partial message")
        data.extend(block)
    return bytes(data)


def widgets(frame):
    magic,theme=struct.unpack_from("<2I",frame)
    assert magic==1128748338
    at=8; rows=[]
    while at<len(frame):
        kind,state,id,x,y,w,h,n=struct.unpack_from("<8i",frame,at);at+=32
        assert 0<=n<=len(frame)-at
        rows.append(dict(role=kind,id=id,x=x,y=y,w=w,h=h,state=state,text=frame[at:at+n].decode("utf-8")))
        at+=n
    return dict(theme=theme,rows=rows)


def main():
    with open(sys.argv[1],"w",buffering=1) as log, subprocess.Popen(sys.argv[2:],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as app:
        try:
            while True:
                head=readn(app.stdout,4)
                if head is None:
                    break
                n,=struct.unpack("<I",head)
                if not 8<=n<=1048576: raise ValueError("invalid frame length")
                frame=readn(app.stdout,n)
                print(json.dumps(widgets(frame),ensure_ascii=False),file=log)
                sys.stdout.buffer.write(head+frame);sys.stdout.buffer.flush()
                ev=readn(sys.stdin.buffer,28)
                if ev is None:
                    break
                print(json.dumps(dict(input=list(struct.unpack("<7i",ev)))),file=log)
                app.stdin.write(ev);app.stdin.flush()
            app.stdin.close();return app.wait(timeout=5)
        finally:
            if app.poll() is None:
                app.terminate()


if __name__=="__main__":
    sys.exit(main())
