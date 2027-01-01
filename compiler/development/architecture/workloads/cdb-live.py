#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Drive both Clyth frontends while the invoice worker is actually paused."""
import os,pty,select,struct,subprocess as sp,sys,termios,time
from pathlib import Path
tools=Path(sys.argv[1]).resolve()/'bin'
exe=Path(sys.argv[2]).resolve()

lines={}
def frame(p, control=None):
    lines.clear()
    if control is not None:
        p.stdin.write(struct.pack('<7i',1,control,0,0,0,1200,780))
        p.stdin.flush()
    assert select.select([p.stdout],[],[],12)[0], 'no frame'
    length = p.stdout.read(4)
    assert len(length)==4, length
    size,=struct.unpack('<I',length)
    assert 8<=size<=1048576, size
    data=p.stdout.read(size)
    assert len(data)==size
    names=[]
    i=8
    while i<len(data):
        role,flags,key,x,y,w,h,n=struct.unpack_from('<8i',data,i)
        i+=32
        names.append(data[i:i+n].decode())
        if 1000 <= key <= 1045:lines[int(names[-1])]=key
        i+=n
    assert i==size
    return '|'.join(names)

def check_gui(command):
    with sp.Popen([tools/'cdb-record','--interactive','--frontend','gui','--line','11',exe],
                  stdin=sp.PIPE,stdout=sp.PIPE) as p:
        try:
            initial=frame(p)
            assert 'Live / paused' in initial and 'Line 11' in initial,initial[:580]
            earlier=frame(p,1)
            assert 'History' in earlier and 'Back to live stop' in earlier,earlier[:360]
            assert 'Live / paused' in frame(p,85)
            if command==81:
                assert 'No stop here' in frame(p,lines[8])
                assert 'Breakpoint added' in frame(p,lines[13])
                assert 'Breakpoint removed' in frame(p,lines[13])
                subtotal=frame(p,81)
                assert 'Line 6' in subtotal and '0x339' in subtotal,subtotal[-1000:]
                due=frame(p,83)
            elif command==82:
                due=frame(p,82)
            else:
                assert 'Breakpoint added' in frame(p,lines[13])
                due=frame(p,84)
            assert 'Line 13' in due and '0x3b6' in due,due[-1100:]
            assert '950  (0x3b6)' in due
            if command==84:
                assert 'Breakpoint removed' in frame(p,lines[13])
            p.stdin.write(struct.pack('<7i',1,84,0,0,0,1200,780))
            p.stdin.flush()
            assert p.wait(timeout=6)==0
            print('Desktop controls passed:',command,'history, live return, due 950, continue')
        finally:
            if p.poll() is None:p.kill()

def check_terminal():
    m,s=pty.openpty()
    saved=termios.tcgetattr(s)
    def see(*need):
        end=time.monotonic()+8
        buf=b''
        while time.monotonic()<end:
            if select.select([m],[],[],.2)[0]:
                buf+=os.read(m,65536)
                if all(t in buf for t in need):return
        raise AssertionError((need,buf[-950:]))
    with sp.Popen([tools/'cdb-debug','--tui','--line','11',exe],stdin=s,stdout=s,stderr=s) as p:
        try:
            see(b'PAUSED',b'native.clyth:11')
            os.write(m,b'\x1b[A');see(b'HISTORY')
            os.write(m,b'\x1b[F');see(b'PAUSED')
            os.write(m,b's');see(b'PAUSED',b'native.clyth:6',b'0x339')
            os.write(m,b'o');see(b'PAUSED',b'native.clyth:13',b'0x3b6')
            os.write(m,b'c');see(b'Program exit status 0')
            assert p.wait(timeout=3)==0 and termios.tcgetattr(s)==saved
            print('Terminal controls passed: history, live return, step, out, continue and restoration')
        finally:
            if p.poll() is None:p.kill()
            os.close(m);os.close(s)
check_gui(81)
check_gui(82)
check_gui(84)
check_terminal()
