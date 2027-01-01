#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run after bash build-tool.sh gui. Check one real GUI frame without a display."""
from pathlib import Path
import argparse
import struct
import subprocess
import tempfile

repo = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--build", type=Path, default=repo/".build/gui")
args = parser.parse_args()
build = args.build.resolve()
source = repo/"examples/cdb_gui/tape.clyth"
with tempfile.TemporaryDirectory(dir=build) as directory:
    recorder = Path(directory)/"recorder"
    subprocess.run(["clythc", "build", source, "--no-packages", "--module",
                    f"clyth-cdb={build/'clyth-cdb.cmod'}", "-o", recorder], cwd=directory, check=True)
    subprocess.run([recorder, "original.cdbt"], cwd=directory, check=True)
    frame = subprocess.run([build/"cdb-gui", "original.cdbt", "--source", source],
                           input=struct.pack("<7i", 0, 0, 0, 0, 0, 1160, 760),
                           cwd=directory, stdout=subprocess.PIPE, check=True, timeout=15).stdout
    if len(frame) <= 12 or struct.unpack_from("<I", frame, 4)[0] != 1128748338 or b"tape.clyth" not in frame:
        raise SystemExit("Missing recording source or invalid GUI frame")
    print("CDB recorded the sample and drew tape.clyth in the first frame.")
