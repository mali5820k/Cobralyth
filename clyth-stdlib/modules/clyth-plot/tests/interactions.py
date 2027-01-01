# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the real application through the clyth-gui frame protocol."""
from pathlib import Path
import struct, subprocess, sys

with subprocess.Popen([Path(sys.argv[1]).resolve()],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as app:
    def send(kind, action=0, w=1160, h=760):
        app.stdin.write(struct.pack('<7i',kind,action,0,0,0,w,h))
        app.stdin.flush()
    def frame(light=False, small=False):
        n,=struct.unpack('<i',app.stdout.read(4))
        assert 8<=n<=1048576
        b=app.stdout.read(n)
        assert struct.unpack_from('<ii',b)==(1128748338,int(light))
        rows=[]
        at=8
        while at<n:
            fields=struct.unpack_from('<8i',b,at)
            assert fields[-1]>=0
            at+=32+fields[-1]
            rows.append(fields)
        assert at==n and len(rows)<=2048
        if small:
            assert b'Resize the window' in b and len(rows)==1
        else:
            roles=[row[0] for row in rows]
            assert roles.count(27)==480 and roles.count(28)==193 and roles.count(29)>3
        return [row for row in rows if row[0]>=27]
    try:
        medium=frame()
        send(1,3)
        high=frame()
        send(1,1)
        low=frame()
        assert high!=low and low!=medium and high!=medium
        send(1,2)
        assert frame()==medium
        send(1,4)
        assert frame(True)==medium
        send(2,0,800,620)
        assert frame(True)!=medium
        send(2,0,400,300)
        frame(True,True)
        send(2)
        assert frame(True)==medium
        send(0)
        assert app.wait(timeout=4)==0
        print('Three decay rates, light theme, resize, small-window fallback, restore and close passed')
    finally:
        if app.poll() is None: app.terminate()
