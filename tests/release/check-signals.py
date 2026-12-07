# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise cooperative SIGTERM and SIGINT delivery to the actual native binary."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument("compiler", type=Path)
p.add_argument("output", type=Path)
args = p.parse_args()
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=True)
exe = out / "cooperative"
subprocess.run([args.compiler.resolve(), "build", ROOT / "tests/conformance/termination-signal.clyth",
                "-o", exe], cwd=out, check=True, env=os.environ | {"TMPDIR":str(out)})
rows = []
for signum in [signal.SIGTERM, signal.SIGINT]:
    (out / "ready").unlink(missing_ok=True)
    child = subprocess.Popen([exe], cwd=out)
    try:
        deadline = time.monotonic() + 5
        while not (out / "ready").is_file():
            if child.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("child failed to arm the termination handler")
            time.sleep(.01)
        child.send_signal(signum)
        if child.wait(timeout=5):
            raise RuntimeError("native handler did not return through main")
        rows.append({"signal":signum.name, "exit":child.returncode})
    finally:
        if child.poll() is None:
            child.kill()
        child.wait()
(out / "receipt.json").write_text(json.dumps(rows, indent=2) + "\n")
