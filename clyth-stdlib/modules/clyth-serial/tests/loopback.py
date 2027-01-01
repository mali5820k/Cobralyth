#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Opt-in test of one disconnected TX-to-RX loopback adapter. Never probe other ports."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import stat
import subprocess
import termios

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--app', type=Path, required=True, help='built examples/serial/exchange.clyth')
parser.add_argument('--device', type=Path, required=True)
parser.add_argument('--confirm-loopback', action='store_true', required=True,
                    help='TX is connected to RX on an isolated adapter at the correct voltage')
args = parser.parse_args()
port = args.device.resolve(strict=True)
app = args.app.resolve(strict=True)
if not port.is_relative_to('/dev') or not stat.S_ISCHR(port.stat().st_mode):
    parser.error('select the character device of a wired adapter')
dev = Path('/sys/class/tty') / port.name / 'device'
if not dev.exists() or not (port.name.startswith(('ttyUSB', 'ttyACM', 'ttyAMA', 'ttyS'))):
    parser.error('expected a USB or UART serial device, not a console or pseudo-terminal')
active = Path('/sys/class/tty/console/active')
if not active.is_file() or port.name in active.read_text().split():
    parser.error('refusing a system console')
fd=os.open(port,os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
try:
    before=termios.tcgetattr(fd)
    if int.from_bytes(fcntl.ioctl(fd,getattr(termios,"TIOCGEXCL",0x80045440),bytes(4)),os.sys.byteorder):
        parser.error('port is already in exclusive use')
    # The exchange program
    # itself must own the exclusive lease and restore the original settings.
    result=subprocess.run([app,port],capture_output=True,timeout=5)
    if termios.tcgetattr(fd)!=before or any(fcntl.ioctl(fd,getattr(termios,"TIOCGEXCL",0x80045440),bytes(4))):
        raise SystemExit('terminal settings or exclusive lease were not restored')
    if result.returncode or result.stdout!=b'Four binary bytes echoed.\n':
        raise SystemExit(f'loopback failed ({result.returncode}): {result.stdout!r} {result.stderr!r}')
    print(json.dumps(dict(device=str(port),architecture=platform.machine(),bytes='4100ff0a',
                          baud=115200,restored=True,programSha256=hashlib.sha256(app.read_bytes()).hexdigest())))
finally:
    os.close(fd)
