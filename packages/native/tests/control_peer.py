# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Drive a migrated control-frame fixture over a real plaintext TCP connection."""
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'benchmarks/harness/h2'))
from h2_client import frame

def exchange(exe, area, env, stderr):
    def expect(sock,data):
        received=bytearray()
        while len(received)<len(data):
            chunk=sock.recv(len(data)-len(received))
            if not chunk: raise RuntimeError("peer closed before the entire frame arrived")
            received+=chunk
        if received!=data: raise RuntimeError(f"wire mismatch: {received.hex()} != {data.hex()}")
    with TemporaryDirectory(dir=area) as wd:
        p=subprocess.Popen([exe],cwd=wd,env=env,stderr=stderr)
        try:
            ready=Path(wd)/'listener.port'
            deadline=monotonic()+6
            while not ready.exists() or ready.stat().st_size!=4:
                if p.poll() is not None or monotonic()>deadline: raise RuntimeError(f"listener failed to open ({p.poll()})")
                sleep(.01)
            port=int.from_bytes(ready.read_bytes(),'big')
            with socket.create_connection(('127.0.0.1',port),timeout=5) as sock:
                sock.sendall(b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n')
                expect(sock,frame(4,0,0,struct.pack('>HIHI',3,100,8,1))+frame(8,0,0,struct.pack('>I',16777216-65535)))
                sock.sendall(frame(4,0,0,struct.pack('>HI',4,1024)))
                expect(sock,frame(4,1,0,b''))
                nonce=bytes([0,23,49,0,255,92,0,1])
                sock.sendall(frame(6,0,0,nonce))
                expect(sock,frame(6,1,0,nonce))
                if sock.recv(1): raise RuntimeError("unexpected trailing control-frame data")
            return p.wait(timeout=5)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
if __name__=='__main__':
    exe=Path(sys.argv[1]).resolve(strict=True)
    sys.exit(exchange(exe,exe.parent,os.environ,None))
