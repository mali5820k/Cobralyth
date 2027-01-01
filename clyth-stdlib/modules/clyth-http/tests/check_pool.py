#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check connection ownership in two real processes built from this package."""
import argparse
import http.client
import os
from pathlib import Path
import signal
import socket
import subprocess
import time


def check(supervisor, service):
    with socket.socket() as reserve:
        reserve.bind(("127.0.0.1", 0))
        port = reserve.getsockname()[1]
    workers = subprocess.Popen([supervisor, "2", service, "--http1", str(port), "127.0.0.1"],
                               start_new_session=True)
    try:
        ids = set()
        requests = 0
        deadline = time.monotonic() + 12
        while len(ids) < 2 and time.monotonic() < deadline:
            if workers.poll() is not None:
                raise ValueError(f"supervisor exited with status {workers.returncode}")
            client = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                client.request("GET", "/worker")
                response = client.getresponse()
                worker = response.read().decode()
                assert response.status == 200 and worker in {"0", "1"}
                connection = client.sock
                assert connection is not None
                client.request("GET", "/worker")
                response = client.getresponse()
                assert response.status == 200 and response.read().decode() == worker
                assert client.sock is connection
                ids.add(worker)
                requests += 2
            except ConnectionRefusedError:
                time.sleep(.02)
            finally:
                client.close()
        assert ids == {"0", "1"}, ids
        workers.terminate()
        assert workers.wait(timeout=6) == 0
        return requests
    finally:
        if workers.poll() is None:
            os.killpg(workers.pid, signal.SIGTERM)
            try:
                workers.wait(timeout=6)
            except subprocess.TimeoutExpired:
                os.killpg(workers.pid, signal.SIGKILL)
                workers.wait()
                raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supervisor", required=True, type=Path)
    parser.add_argument("--service", required=True, type=Path)
    args = parser.parse_args()
    print("Verified both workers with", check(args.supervisor.resolve(), args.service.resolve()), "requests.")
