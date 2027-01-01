#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run the installed Clyth supervisor and check OS-visible child lifetimes."""
import argparse
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time


def fixture(root, behavior, extra, index):
    if extra != "" or sys.argv[4] != "two words":
        return 9
    def terminate(signo, frame):
        raise SystemExit(0)
    if behavior == "stubborn":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    else:
        signal.signal(signal.SIGTERM, terminate)
    pid = Path(root) / index
    waiting = pid.with_suffix(".starting")
    waiting.write_text(str(os.getpid()))
    waiting.replace(pid)
    while True:
        if behavior == "fail" and index == "0" and (Path(root)/"1").is_file():
            return 17
        time.sleep(0.02)


def qualify(exe, work):
    observations={}
    assert subprocess.run([exe], capture_output=True).returncode==2
    assert subprocess.run([exe, "257", "/bin/true"], capture_output=True).returncode==2
    assert subprocess.run([exe, "1", "/no/such/clyth-worker"], timeout=5).returncode==1
    for name, source, sig, expected in [
        ("graceful", "ordinary", signal.SIGTERM, 0),
        ("hangup", "ordinary", signal.SIGHUP, 0),
        ("interrupt", "ordinary", signal.SIGINT, 0),
        ("sibling-failure", "fail", None, 1),
        ("timeout", "stubborn", signal.SIGTERM, 1),
        ("parent-death", "ordinary", signal.SIGKILL, -signal.SIGKILL),
    ]:
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            directory=Path(tmp)
            # PATH resolution, an argument with spaces, an empty argument and
            # the newly appended child ordinal all cross the real exec boundary.
            command=[str(exe),"2",Path(sys.executable).name,str(Path(__file__).resolve()),
                     "child",str(directory),source,"two words","","ARG"]
            proc=subprocess.Popen(command)
            handles=[]
            try:
                deadline=time.monotonic()+5
                ids=[directory/"0",directory/"1"]
                while not all(p.is_file() for p in ids):
                    if proc.poll() is not None and not all(p.is_file() for p in ids):
                        raise AssertionError((name,proc.returncode,"workers never became ready"))
                    if time.monotonic()>=deadline:raise TimeoutError(name)
                    time.sleep(.01)
                for path in ids:
                    try: handles.append(os.pidfd_open(int(path.read_text())))
                    except ProcessLookupError:
                        if name!="sibling-failure":raise
                if sig: proc.send_signal(sig)
                start=time.monotonic()
                assert proc.wait(timeout=6)==expected,(name,proc.returncode)
                if source=="stubborn":assert time.monotonic()-start>=2.8
                for fd in handles:
                    poller=select.poll();poller.register(fd,select.POLLIN)
                    assert poller.poll(2000),(name,"child survived")
                observations[name]=proc.returncode
            finally:
                if proc.poll() is None:proc.kill();proc.wait(timeout=5)
                for fd in handles:os.close(fd)
    print(json.dumps(observations,sort_keys=True))


if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="child":
        if len(sys.argv)!=8 or sys.argv[6]!="ARG":raise SystemExit(9)
        raise SystemExit(fixture(sys.argv[2],sys.argv[3],sys.argv[5],sys.argv[7]))
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("supervisor",type=Path); parser.add_argument("--work",type=Path)
    args=parser.parse_args()
    qualify(args.supervisor.resolve(),args.work)
