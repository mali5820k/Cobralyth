# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Verify real installed GUI clients through their public, framed graphics interface."""
import hashlib
import struct
import subprocess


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


def studio(executable):
    events = [(2, 0, 0), (1, 1, 0), (1, 2, 0), (4, 2, 65), (5, 2, 1), (0, 0, 0)]
    wire = b"".join(struct.pack("<7i", *ev, 0, 0, 860, 580) for ev in events)
    output = subprocess.run([executable], input=wire, capture_output=True, check=True, timeout=10)
    scene = list(frames(output.stdout))
    assert len(scene) == 6
    assert [struct.unpack_from("<I", s, 4)[0] for s in scene] == [0, 0, 1, 1, 1, 1]
    rows = [widgets(s, True) for s in scene]
    colors = {w[-1]: w[1] for w in rows[0] if w[0] == 26}
    assert [colors[text] for text in ['string', 'calculate', '4', '"Receipt"', '// selected']] == [1, 2, 3, 4, 5]
    assert rows[1][0][5] == 820
    assert [next(w[-1] for w in s if w[0] == 17) for s in rows[-2:]] == ["A", ""]
    return "studio client used native syntax spans, theme switch, resize, text entry/backspace and clean exit"


def counter(executable):
    output = subprocess.run([executable], input=struct.pack("<ii", 1, 0), capture_output=True, check=True, timeout=10)
    states = [[w[-1] for w in widgets(s, False)] for s in frames(output.stdout)]
    assert states == [["Ready", "Toggle"], ["Active", "Toggle"]], states
    return "installed @graphics command produced Ready then Active on a real application event"


def canvas(executable):
    result = subprocess.run([executable], capture_output=True, check=True, timeout=10)
    digest = hashlib.sha256(result.stdout).hexdigest()
    assert digest == "57f0e28bed565bcca191d6c664b5b02e98a80308f33caecb5c52e9f0157e4d1e", digest
    (executable.parent / "specimen.ppm").write_bytes(result.stdout)
    return "200 × 70 portable native canvas PPM SHA-256 " + digest
