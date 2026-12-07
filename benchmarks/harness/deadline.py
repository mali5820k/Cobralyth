# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Own the process group for a timed suite, including its build tools and listeners."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

HARNESS = Path(__file__).with_name('campaign.py')


def bounded(command, seconds):
    end = time.monotonic() + seconds
    worker = subprocess.Popen(command, start_new_session=True)
    try:
        return worker.wait(timeout=max(0, end-time.monotonic()))
    except subprocess.TimeoutExpired:
        print('Time budget reached. Keeping committed trials for independent publication.', flush=True)
        return 124
    finally:
        # Kill residual grandchildren even if the coordinator already exited.
        try:
            os.killpg(worker.pid, signal.SIGTERM)
            try:
                worker.wait(timeout=1)
            except subprocess.TimeoutExpired:
                pass
            finally:
                os.killpg(worker.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        worker.wait()


def main():
    from datetime import datetime, timezone
    args=sys.argv[1:]
    if '--id' not in args and not any(x.startswith('--id=') for x in args):
        args+=['--id',datetime.now(timezone.utc).strftime('suite-%Y%m%dT%H%M%S%fZ')]
    tag=next((x[5:] for x in args if x.startswith('--id=')),None)
    if tag is None:
        tag=args[args.index('--id')+1]
    print(f'Campaign {tag} | 20-minute limit including builds and publication',flush=True)
    cmd=[sys.executable,'-B',str(HARNESS)]
    start=time.monotonic()
    # Reserve the final minute for exporting whatever passed, including interrupted cells.
    rc=bounded(cmd+args,1136)
    if rc==124:
        remaining=1195-(time.monotonic()-start)
        if remaining>2:
            bounded(cmd+['publish','--id',tag],remaining-2)
    print(f'End-to-end wall time {time.monotonic()-start:.2f}s | exit {rc}',flush=True)
    return rc


if __name__=='__main__':
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    raise SystemExit(main())
