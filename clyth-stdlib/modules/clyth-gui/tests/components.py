#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the published module interface and exercise its real component client."""
import argparse
from pathlib import Path
import struct
import subprocess
import sys

def frames(payload):
    offset = 0
    while offset < len(payload):
        length, = struct.unpack_from("<I", payload, offset)
        offset += 4
        if not 4 <= length <= len(payload) - offset:
            raise ValueError("truncated frame")
        yield payload[offset:offset + length]
        offset += length


def widgets(frame, studio):
    magic, = struct.unpack_from("<I", frame)
    if magic != (1128748338 if studio else 0):
        raise ValueError("unexpected frame protocol")
    format = "<8i" if studio else "<6i"
    size = struct.calcsize(format)
    offset = 8 if studio else 4
    rows = []
    while offset < len(frame):
        *fields, n = struct.unpack_from(format, frame, offset)
        offset += size
        if not 0 <= n <= len(frame) - offset:
            raise ValueError("invalid UTF-8 span length")
        rows.append((*fields, frame[offset:offset + n].decode("utf-8")))
        offset += n
    return rows




ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kw):
    return subprocess.run(args, check=True, timeout=120, **kw)


def verify(app):
    # Use the previous frame's actual IDs. A changed layout or wrong target
    # cannot silently make an event exercise a different component.
    with subprocess.Popen([app], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        def frame():
            length, = struct.unpack("<I", p.stdout.read(4))
            assert length <= 1048576
            data = p.stdout.read(length)
            return struct.unpack_from("<I", data, 4)[0], widgets(data, True)

        def send(kind, id=0, value=0, x=0, y=0, w=640, h=480):
            p.stdin.write(struct.pack("<7i", kind, id, value, x, y, w, h))
            p.stdin.flush()

        def find(scene, text):
            return next(w for w in scene if w[-1] == text)

        light, first = frame()
        assert light == 0
        assert first[1][3:7] == (370, 209, 420, 342)
        send(2)
        _, resized = frame()
        assert resized[1][3:7] == (110, 69, 420, 342)
        assert find(resized, "Release checklist")[0] == 8
        field = next(w[2] for w in resized if w[0] == 17)
        for rune, expected in [(ord("A"), "A"), (0x3A9, "AΩ"), (0x1F642, "AΩ🙂")]:
            send(4, field, rune)
            _, s = frame()
            assert find(s, "Current filter: " + expected)
            assert find(s, expected)[2] == field
        send(5, field, 1)
        _, s = frame()
        assert find(s, "Current filter: AΩ")
        assert find(s, "No matching items")
        send(1, find(s, "Reset filter")[2])
        _, s = frame()
        assert find(s, "Compiler")
        send(1, find(s, "[ ] Light theme")[2])
        light, s = frame()
        assert light == 1 and find(s, "[x] Light theme")[1] == 1
        row = find(s, "Compiler")
        send(3, row[2], -1)
        _, s = frame()
        assert [w[-1] for w in s if w[0]==15] == ["Standard library","Debugger","Graphics"]
        send(1, find(s, "Graphics")[2])
        _, s = frame()
        assert find(s, "Graphics")[1] == 1
        send(1, find(s, "Reset filter")[2])
        _, s = frame()
        assert find(s, "Current filter: All packages")
        send(2, w=111, h=59)
        _, s = frame()
        assert all(0<=w[3]<=111-w[5] and 0<=w[4]<=59-w[6] for w in s)
        send(0)
        assert p.wait(timeout=8) == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", default="clythc")
    parser.add_argument("--out", type=Path, default=ROOT / ".build/components")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    module = out / "clyth-gui.cmod"
    run(args.compiler, "build-module", ROOT, "--no-packages", "--name", "clyth-gui", "-o", module)
    for source, name in [("tests/components.clyth","model-test"),("examples/gui/components.clyth","components")]:
        run(args.compiler,"build",ROOT/source,"--no-packages","--module",f"clyth-gui={module}","-o",out/name)
    run(out/"model-test")
    verify(out/"components")
    print("Frame protocol, centering, styling, UTF-8, selection, scrolling, theme, resize and close passed.")
