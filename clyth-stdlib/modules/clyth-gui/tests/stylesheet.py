#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run the dashboard without a desktop. Decode its actual presenter messages."""
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

app = Path(sys.argv[1]).resolve()
sheet = Path('examples/gui/dashboard.style')
sample = sheet.read_bytes()
event = struct.pack('<7i', 0, 0, 0, 0, 0, 800, 600)
def run(folder, data, expected=None):
    (folder / sheet).write_bytes(data)
    r = subprocess.run([app], cwd=folder, input=event, capture_output=True, timeout=5)
    if not expected:
        assert r.returncode == 1 and b'2UGC' not in r.stdout and (r.stdout or r.stderr), (data[:50], r)
        return
    assert r.returncode == 0, r
    size, magic, theme = struct.unpack_from('<3i', r.stdout)
    assert magic == 1128748338 and size == len(r.stdout)-4
    i = 12
    widgets = []
    while i < len(r.stdout):
        role, state, action, x, y, w, h, n = struct.unpack_from('<8i', r.stdout, i)
        assert 0 <= n <= len(r.stdout)-i-32 and w>0 and h>0
        widgets.append((role,r.stdout[i+32:i+32+n]))
        i += 32+n
    assert (theme,widgets) == expected, (theme,widgets)
with tempfile.TemporaryDirectory() as name:
    root = Path(name)
    (root / sheet.parent).mkdir(parents=True)
    run(root, sample, (1,[(2,b''),(8,b'Ready to save'),(13,b'Save')]))
    run(root, sample + b'window{theme:dark;} .confirm{appearance:button;} .heading{appearance:muted;}',
        (0,[(2,b''),(7,b'Ready to save'),(12,b'Save')]))
    for bad in (b'',sample.replace(b'primary',b'heading'),sample.replace(b'primary',b'bogus'),
                sample.replace(b'theme',b'color'),sample[:-2],sample+b'\x00',sample+b' '*65537,
                sample+b'.a{appearance:label;}'*254):
        run(root,bad)
print('Light and dark frame contents, class overrides and eight rejected sheets passed.')
