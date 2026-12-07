#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Matched HTTP/2 plaintext trials with an optional C comparator and separate audits."""
import argparse
from contextlib import contextmanager, nullcontext
from hashlib import file_digest
from itertools import permutations
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import time

from h2_client import frame, headers
from process_usage import terminate_with_usage
from wire import audit, eviction, fresh_client, pipelined


LANE_FILES = {"Clyth H2O": "clyth", "Clyth H2O baseline": "clyth-baseline", "C H2O": "upstream", "C H2O inline": "upstream-inline"}


@contextmanager
def server(lane, executable, cpu, work, name, auditing):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    command = ["taskset", "-c", str(cpu), str(executable)]
    if lane == "C H2O":
        # The fixture only serves a 13-byte static file over plaintext.
        config = work / f"{name}.yaml"
        config.write_text(
            f'listen:\n  host: 127.0.0.1\n  port: {port}\n'
            'num-threads: 1\nhttp2-max-concurrent-requests-per-connection: 100\n'
            f'hosts:\n  "localhost":\n    paths:\n      "/":\n        file.dir: {json.dumps(str(work / "www"))}\n'
        )
        command.extend(["-c", str(config)])
    else:
        command.append(str(port))
    environment = dict(os.environ)
    environment.pop("CLYTH_OG_AUDIT", None)
    if auditing and lane.startswith("Clyth"):
        environment["CLYTH_OG_AUDIT"] = "1"
    log_path = work / f"{name}.log"
    with log_path.open("w") as log:
        proc = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=environment)
        try:
            yield proc, port, log_path, command
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def batch(client, width):
    streams = range(client.next_stream, client.next_stream + 2 * width, 2)
    client.next_stream += 2 * width
    bodies = {stream: bytearray() for stream in streams}
    started = time.monotonic_ns()
    client.socket.sendall(b"".join(frame(1, 5, stream, headers()) for stream in streams))
    latencies = []
    while len(latencies) < width:
        header = client.read(9)
        size = int.from_bytes(header[:3], "big")
        kind, flags = header[3:5]
        stream = int.from_bytes(header[5:9], "big") & 0x7fffffff
        data = client.read(size)
        if kind == 4 and not flags & 1:
            client.socket.sendall(frame(4, 1, 0))
        if kind in (3, 7):
            raise RuntimeError(f"HTTP/2 error {kind}: {data.hex()}")
        if stream not in bodies:
            continue
        if kind == 0:
            client.consume_data(size)
            bodies[stream].extend(data)
        if kind in (0, 1) and flags & 1:
            if bodies.pop(stream) != b"Hello, World!":
                raise ValueError("unexpected response body")
            latencies.append(time.monotonic_ns() - started)
    return latencies


def check(lane, executable, options, work, name):
    with server(lane, executable, options.server_cpu, work, name, options.legacy_runtime_audit) as (proc, port, log, command):
        client = fresh_client(proc, port, log)
        try:
            for extra in (0, 0, 20, 40, 0):
                client.request(extra)
        finally:
            client.close()
        client = fresh_client(proc, port, log)
        try:
            pipelined(client, 16)
        finally:
            client.close()
        client = fresh_client(proc, port, log)
        try:
            eviction(client)
        finally:
            client.close()
        for _ in range(4):
            client = fresh_client(proc, port, log)
            try:
                for i in range(100):
                    client.request((0, 20, 40)[i % 3])
            finally:
                client.close()
        code, _ = terminate_with_usage(proc, 10)
        if code != 0:
            raise RuntimeError(f"correctness exit {code}: {log.read_text()}")
        return {"status": "PASS", "command": command,
                "audit": audit(log.read_text()) if lane.startswith("Clyth") and options.legacy_runtime_audit else None}


def measure(lane, executable, options, work, trial):
    name = f"{LANE_FILES[lane]}-{trial}"
    with server(lane, executable, options.server_cpu, work, name, False) as (proc, port, log, command):
        client = fresh_client(proc, port, log)
        try:
            for _ in range(options.warmup // 16):
                batch(client, 16)
            counters = nullcontext()
            if options.hardware_counters:
                from server_counters import ServerCounters
                counters = ServerCounters(proc.pid)
            pmu = None
            with counters as group:
                if group:
                    before = group.snapshot()
                started = time.monotonic_ns()
                latencies = []
                for _ in range(options.requests // 16):
                    latencies.extend(batch(client, 16))
                seconds = (time.monotonic_ns() - started) / 1e9
                if group:
                    pmu = group.interval(before)
        finally:
            client.close()
        code, usage = terminate_with_usage(proc, 10)
        if code != 0 or usage is None:
            raise RuntimeError(f"timed exit {code}: {log.read_text()}")
    ordered = sorted(latencies)
    return {
        "lane": lane, "trial": trial, "command": command, "seconds": seconds,
        "requests_per_second": options.requests / seconds,
        "p50_us": ordered[int((len(ordered) - 1) * .5)] / 1000,
        "p95_us": ordered[int((len(ordered) - 1) * .95)] / 1000,
        "p99_us": ordered[int((len(ordered) - 1) * .99)] / 1000,
        "server_cpu_ns_per_request": (usage.ru_utime + usage.ru_stime) * 1e9 / (options.requests + options.warmup),
        "peak_rss_kib": usage.ru_maxrss,
        **({"server_hardware": pmu} if pmu is not None else {}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("clyth", "work"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--upstream", type=Path, help="optional C H2O comparator; omitted for Clyth-only trials")
    parser.add_argument("--upstream-inline", type=Path, help="pinned C H2O with the equivalent in-memory response handler (accepts a port)")
    parser.add_argument("--legacy-runtime-audit", action="store_true", help="require the historical OG_AUDIT record from a legacy instrumented server")
    parser.add_argument("--throughput-only", action="store_true", help="skip the separate correctness/audit suite; timed requests still validate responses and exit status")
    parser.add_argument("--hardware-counters", action="store_true", help="diagnostic trials only: count userspace instructions, cycles and branches across the warmed server threads during timed requests")
    parser.add_argument("--clyth-baseline", type=Path, help="include a second Clyth build in the same trial")
    parser.add_argument("--server-cpu", type=int, required=True)
    parser.add_argument("--client-cpu", type=int, required=True)
    parser.add_argument("--pairs", "--trials", dest="pairs", type=int, default=7)
    parser.add_argument("--requests", type=int, default=4096)
    parser.add_argument("--warmup", type=int, default=256)
    parser.add_argument('--resume',action='store_true')
    options = parser.parse_args()
    cpus = {options.server_cpu, options.client_cpu}
    if len(cpus) != 2 or not cpus <= os.sched_getaffinity(0):
        parser.error("choose two distinct available CPUs")
    if options.pairs < 1 or options.requests < 16 or options.warmup < 16 or (options.requests | options.warmup) % 16:
        parser.error("requests and warmup must be positive multiples of 16")
    os.sched_setaffinity(0, {options.client_cpu})
    work = options.work.resolve()
    (work / "www").mkdir(parents=True, exist_ok=options.resume)
    (work / "www/index.html").write_bytes(b"Hello, World!")
    lanes = {"Clyth H2O": options.clyth.resolve()}
    if options.upstream is not None:
        lanes["C H2O"] = options.upstream.resolve()
    if options.upstream_inline is not None:
        lanes["C H2O inline"] = options.upstream_inline.resolve()
    if options.clyth_baseline is not None:
        lanes["Clyth H2O baseline"] = options.clyth_baseline.resolve()
    result = {
        "status": "RUNNING",
        "protocol": "HTTP/2 prior knowledge, plaintext GET /, 13 bytes, one connection, pipeline 16",
        "settings": {key: str(value) if isinstance(value, Path) else value for key, value in vars(options).items()},
        "cpuScope": "Server process CPU through exit, including setup and shutdown, divided by warmup plus timed requests",
        "binaries": {}, "correctness": {}, "rows": [], "summary": {},
        "host": {"cpu": next(line.partition(':')[2].strip() for line in Path('/proc/cpuinfo').read_text().splitlines() if line.startswith('model name')),
                 "arch": os.uname().machine, "kernel": os.uname().release, "memory_kib": int(Path('/proc/meminfo').read_text().splitlines()[0].split()[1])},
    }
    try:
        for lane, executable in lanes.items():
            with executable.open("rb") as binary:
                result["binaries"][lane] = file_digest(binary, "sha256").hexdigest()
            result["correctness"][lane] = ({"status": "NOT_RUN", "reason": "throughput-only requested"}
                if options.throughput_only else check(lane, executable, options, work, f"check-{LANE_FILES[lane]}"))
        orders = list(permutations(lanes))
        for trial in range(options.pairs):
            for lane in orders[trial % len(orders)]:
                saved=work/f'block-{trial}-{LANE_FILES[lane]}.json'
                if options.resume and saved.exists():row=json.loads(saved.read_text())
                else:
                    row=measure(lane, lanes[lane], options, work, trial)
                    if options.resume:
                        temp=saved.with_suffix('.pending')
                        temp.write_text(json.dumps(row));temp.replace(saved)
                result["rows"].append(row)
        for lane in lanes:
            rows = [row for row in result["rows"] if row["lane"] == lane]
            result["summary"][lane] = {
                metric: {"median": statistics.median(values), "min": min(values), "max": max(values)}
                for metric in ("requests_per_second", "p50_us", "p95_us", "p99_us", "server_cpu_ns_per_request")
                for values in [[row[metric] for row in rows]]
            }
            if options.hardware_counters:
                for event in rows[0]["server_hardware"]["counts"]:
                    rates = [row["server_hardware"]["counts"][event] / options.requests for row in rows]
                    result["summary"][lane][event+"_per_request"] = {
                        "median": statistics.median(rates), "min": min(rates), "max": max(rates)}
        result["status"] = "PASS"
    except Exception as error:
        result.update(status="FAIL", reason=str(error))
    (work / "h2o-pair.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in ("status", "summary")} | {"reason": result.get("reason")}, indent=2))
    return int(result["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
