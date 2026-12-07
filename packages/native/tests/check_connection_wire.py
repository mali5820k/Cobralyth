# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare the entire server-control byte stream with the existing HTTP/2 client codec."""
from pathlib import Path
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'benchmarks/harness/h2'))
from h2_client import frame

expected = b''.join([
    frame(4,0,0,struct.pack('>HIHI',3,100,8,1)),
    frame(8,0,0,struct.pack('>I',16777216-65535)),
    frame(6,1,0,bytes(i*33 for i in range(8))),
    frame(4,1,0,b''),
    frame(7,0,0,struct.pack('>II',17,3)+b'ab\0z'),
])
actual = Path(sys.argv[1]).read_bytes()
if actual != expected:
    raise SystemExit(f'control frame mismatch: received {actual.hex()}, expected {expected.hex()}')
print(f'Passed {len(expected)} wire bytes across SETTINGS, WINDOW_UPDATE, PING ACK and GOAWAY.')
