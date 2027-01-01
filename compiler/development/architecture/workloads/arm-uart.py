#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exchange four binary bytes with the ARM PL011 driver on an isolated QEMU board."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import selectors
import subprocess
import time

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('kernel','serial','client','guest','out'):
        parser.add_argument('--'+arg,required=True,type=Path)
    parser.add_argument('--qemu',default='qemu-system-aarch64')
    parser.add_argument('--check-restoration',action='store_true',
                        help='also run the published loopback harness in a Python-enabled Alpine guest')
    args=parser.parse_args()
    initrd=runpy.run_path(str(args.serial/'tests/arm-pty.py'))['initrd']
    args.out.mkdir(parents=True,exist_ok=True)
    # Keep the kernel console off the test line. The only bytes returned
    # by the host are the exact four sent by exchange.clyth.
    init=b'''#!/bin/busybox sh
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/exchange /dev/ttyAMA0
code=$?
echo "RESULT=$code" >/dev/ttyAMA0
/bin/busybox poweroff -f
'''
    entries=[(p,b'',0o40755,0,0) for p in ('bin','lib','dev','proc')]
    entries.append(('dev/console',b'',0o20600,5,1))
    for p in ('bin/busybox','lib/ld-musl-aarch64.so.1'):
        entries.append((p,(args.guest/p).read_bytes(),0o100755,0,0))
    if args.check_restoration:
        # Keep the published check unchanged, including its refusal to use
        # a console or a PTY. Only this virtual UART is wired to our echo.
        init=b"""#!/bin/busybox sh
/bin/busybox mount -t devtmpfs devtmpfs /dev
/bin/busybox mount -t proc proc /proc
/bin/busybox mount -t sysfs sysfs /sys
/usr/bin/python3.12 -B /loopback.py --device /dev/ttyAMA0 --app /exchange --confirm-loopback >/output 2>&1
code=$?
/bin/busybox cat /output >/dev/ttyAMA0
echo "RESULT=$code" >/dev/ttyAMA0
/bin/busybox poweroff -f
"""
        entries.append(('loopback.py',(args.serial/'tests/loopback.py').read_bytes(),0o100644,0,0))
        for directory in ('sys','usr','usr/lib','usr/bin'):
            entries.append((directory,b'',0o40755,0,0))
        lib=args.guest/'usr/lib'
        py=lib/'python3.12'
        inputs=[args.guest/'usr/bin/python3.12', lib/'libpython3.12.so.1.0',lib/'libcrypto.so.3',lib/'libz.so.1', py, *sorted(py.rglob('*'))]
        for f in inputs:
            if (f.is_symlink() and f.parent!=lib) or '__pycache__' in f.parts or 'site-packages' in f.parts:continue
            if f.is_dir():
                entries.append((str(f.relative_to(args.guest)),b'',0o40755,0,0))
            elif f.is_file() and (f.suffix in ('.so','.py') or f.name.endswith('3.12') or '.so.' in f.name):
                entries.append((str(f.relative_to(args.guest)),f.read_bytes(),0o100755,0,0))
    entries.extend([('init',init,0o100755,0,0),('exchange',args.client.read_bytes(),0o100755,0,0),
                    ('TRAILER!!!',b'',0,0,0)])
    image=args.out/'uart.gz'
    image.write_bytes(initrd(entries))
    log=bytearray()
    pattern=bytes([65,0,255,10])
    with subprocess.Popen([args.qemu,'-machine','virt,accel=tcg','-cpu','cortex-a53','-m','512M' if args.check_restoration else '256M',
            '-nodefaults','-nic','none','-display','none','-serial','stdio','-monitor','none','-no-reboot',
            '-kernel',args.kernel,'-initrd',image,'-append','console=tty0 rdinit=/init panic=-1 quiet'],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0) as proc, selectors.DefaultSelector() as wait:
        wait.register(proc.stdout,selectors.EVENT_READ)
        deadline=time.monotonic()+45
        echoed=False
        try:
            while wait.select(max(0,deadline-time.monotonic())):
                block=proc.stdout.read(256)
                if not block:break
                log.extend(block)
                if not echoed and pattern in log:
                    proc.stdin.write(pattern)
                    echoed=True
            if proc.wait(timeout=3) or not echoed or b'RESULT=0' not in log:
                raise ValueError('UART exchange failed: '+repr(log[-240:]))
        finally:
            if proc.poll() is None:proc.kill()
            (args.out/'uart.bin').write_bytes(log)
    info=dict(device='/dev/ttyAMA0',emulator='QEMU virt PL011',realHardware=False,
              payloadHex=pattern.hex(),baud=115200,framing='8N1',
              clientSha256=hashlib.sha256(args.client.read_bytes()).hexdigest(),
              kernelSha256=hashlib.sha256(args.kernel.read_bytes()).hexdigest())
    if args.check_restoration:
        if b'"restored": true' not in log:
            raise ValueError('missing restoration evidence')
        info['restored']=True
    (args.out/'uart.json').write_text(json.dumps(info,indent=2)+'\n')
    print(info)
if __name__=='__main__':main()
