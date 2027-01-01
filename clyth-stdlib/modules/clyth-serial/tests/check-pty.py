#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the built Clyth serial client against Linux pseudo-terminals."""
import argparse
import os
import pty
import select
import subprocess
import termios
import time
from pathlib import Path

def receive(fd, count):
    result=bytearray()
    while len(result)<count:
        if not select.select([fd],[],[],2)[0]:
            raise TimeoutError("serial client did not write the expected bytes")
        result.extend(os.read(fd,count-len(result)))
    return bytes(result)

def run(app):
    passed=[]
    for mode,line,flow,status in [
        ("exchange","8N1","none",0),("early","8N2","xonxoff",0),
        ("throw","8N1","none",8),("timeout","8N1","none",0),
        ("partial","8N1","none",0),("disconnect","8N1","none",0),
        ("list","8N1","none",0),("invalid","6O3","none",8),("invalid","8N1","bad",8),
        ("inexact","7E1","none",8)
    ]:
        master,slave=pty.openpty(); name=os.ttyname(slave)
        proc=None
        try:
            original=termios.tcgetattr(slave)
            proc=subprocess.Popen([app,name,mode,line,flow],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
            if mode=="exchange":
                payload=receive(master,4)
                assert payload==b'A\0\xff\n',payload
                try: new=os.open(name,os.O_RDWR|os.O_NOCTTY)
                except OSError as ex: assert ex.errno==16,ex
                else:
                    os.close(new)
                    # CAP_SYS_ADMIN bypasses TIOCEXCL. A second cooperating port must still refuse ownership.
                    alt=subprocess.run([app,name,"early",line,flow],capture_output=True,timeout=1)
                    assert alt.returncode==8
                os.write(master,payload[:2]);time.sleep(.005);os.write(master,payload[2:])
            if mode=="partial":
                limit=time.monotonic()+1
                while termios.tcgetattr(slave)[4]!=termios.B115200:
                    if time.monotonic()>=limit:raise TimeoutError("port setup")
                os.write(master,b'\x03\x04')
            if mode=="disconnect":
                assert receive(master,1)==b'R';os.close(master);master=-1
            output=proc.communicate(timeout=3)[0]
            assert proc.returncode==status,(mode,line,flow,proc.returncode,output)
            if mode=="throw": assert b"throw after terminal acquisition" in output, output
            if mode!="disconnect":
                assert termios.tcgetattr(slave)==original,(mode,"line state differs after exit")
                reopened=os.open(name,os.O_RDWR|os.O_NOCTTY);os.close(reopened)
            passed.append(dict(case=mode,line=line,flow=flow,exit=status))
        finally:
            if proc and proc.poll() is None:proc.kill();proc.wait()
            if master!=-1:os.close(master)
            os.close(slave)
    return passed

if __name__=="__main__":
    import json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--app",required=True,type=Path)
    args=p.parse_args(); print(json.dumps(run(args.app.resolve(strict=True)),indent=2))
