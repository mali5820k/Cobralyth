#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare two installed SDKs on the same persistent HTTP service and load generator."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import statistics
import struct
import subprocess
import time

ROOT = Path(__file__).resolve().parents[3]
HTTP = ROOT / "benchmarks/harness/http"


def run(args, cwd, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def build(cli, project, lane):
    # Compile the shipped route and handler in both cases. Only the choice of
    # listener differs between protocols. Both SDKs see the same source bytes.
    lane.mkdir(parents=True, exist_ok=True)
    sdk = cli.resolve(strict=True).parents[1]
    text = (ROOT / "benchmarks/clyth/web/inline.clyth").read_text()
    assert text.count("startHttp1IPv4(") == 1
    paths = {}
    for protocol, source in [("http1", text), ("http2", text.replace("startHttp1IPv4(", "startIPv4("))]:
        path = lane / (protocol + ".clyth")
        path.write_text(source)
        exe = lane / protocol
        run([cli, "build", path, "--package-dir", project / ".clythp", "--package-lock", project / "clyth.lock",
             "--emit-llvm", exe.with_suffix(".ll"), "-o", exe], lane)
        paths[protocol] = exe
    # Obtain the same two modules for the diagnostic link. Redirect allocation
    # calls in application, package and runtime objects only (never allocator internals).
    current = project / ".clythp/current"
    h2, = current.glob("h2wire@*")
    web, = current.glob("web@*")
    run([cli, "build-module", h2, "--name", "h2wire", "-o", lane / "h2wire.cmod"], lane)
    run([cli, "build-module", web, "--name", "web", "--module", "h2wire=" + str(lane / "h2wire.cmod"),
         "-o", lane / "web.cmod"], lane)
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(lane / ".build/clythc/zig-global"),
               ZIG_LOCAL_CACHE_DIR=str(lane / ".build/clythc/zig-local"))
    cc = sdk / "libexec/zig-c.sh"
    flags = ["-g0", "-O2", "-Wno-override-module", "-ffunction-sections", "-fdata-sections"]
    def observed(src, name):
        result = lane / (name + "-observed.o")
        cmd = ["objcopy"]
        for symbol in ["calloc", "malloc", "realloc", "free"]:
            cmd += ["--redefine-sym", symbol + "=bench_" + symbol]
        run([*cmd, src, result], lane)
        return result
    objects = []
    for name in ["h2wire", "web"]:
        unit = lane / (name + ".o")
        unit.write_bytes(subprocess.check_output(["ar", "p", lane / (name + ".cmod"), "unit.o"]))
        objects.append(observed(unit, name))
    objects.extend(observed(sdk / "lib" / (n + ".o"), n) for n in ["platform", "standard"])
    observer = lane / "observer.o"
    run([cc, *flags, "-c", HTTP / "allocator.c", "-o", observer], lane, env)
    for name, path in paths.items():
        unit = lane / (name + ".o")
        run([cc, *flags, "-c", path.with_suffix(".ll"), "-o", unit], lane, env)
        run([cc, *flags, "-Wl,--gc-sections", observed(unit, name), *objects, observer,
             sdk / "lib/allocator.o", "-o", lane / (name + "-observed")], lane, env)
    return paths


def ticks(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return int(fields[11]) + int(fields[12])


def measure(load, exe, h2, cpus, connections, seconds, observed):
    counters = exe.parent / "allocations.bin"
    def read_counts():
        return struct.unpack_from("=4Q", counters.read_bytes()) if observed else [0]*4
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = dict(os.environ)
    if observed:
        env["BENCH_ALLOC_PAGE"] = str(counters)
    server = subprocess.Popen(["taskset", "-c", str(cpus[0]), exe, str(port)], cwd=exe.parent, env=env)
    try:
        end = time.monotonic() + 8
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    break
            except OSError:
                if server.poll() is not None or time.monotonic() > end:
                    raise RuntimeError("service startup failed")
                time.sleep(.025)
        cmd = ["taskset", "-c", ",".join(map(str, cpus[1:])), load, "-ports", str(port),
               "-connections", str(connections), "-streams", "1", "-warm", "600ms", "-time", f"{seconds}s"]
        if h2:
            cmd.append("-h2")
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as client:
            try:
                warm = json.loads(client.stdout.readline())
                assert warm["failures"] == 0, warm
                before = ticks(server.pid)
                start = read_counts()
                client.stdin.write("start\n"); client.stdin.flush()
                result = json.loads(client.stdout.readline())
                stop = read_counts()
                after = ticks(server.pid)
                client.stdin.write("done\n"); client.stdin.flush()
                assert client.wait(timeout=5) == 0
            finally:
                if client.poll() is None:
                    client.kill()
        assert result["failures"] == 0 and result["total_dials"] == connections, result
        count = result["requests"]
        result["requests_s"] = count * 1e9 / result["duration_ns"]
        result["cpu_us_request"] = (after-before)*1e6 / os.sysconf("SC_CLK_TCK") / count
        if observed:
            result["calls_request"] = {n:(b-a)/count for n,a,b in zip(["malloc","calloc","realloc","free"],start,stop)}
        return result
    finally:
        if server.poll() is None:
            server.send_signal(signal.SIGTERM)
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill(); server.wait()
                raise RuntimeError("service did not shut down within five seconds")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for lane in ["baseline", "candidate"]:
        p.add_argument("--" + lane, required=True, type=Path, help="installed clythc")
        p.add_argument("--" + lane + "-project", required=True, type=Path, help="project with verified dependency lock")
    p.add_argument("--work", required=True, type=Path)
    p.add_argument("--trials", type=int, default=5)
    p.add_argument("--cpus", help="comma-separated CPU IDs; first CPU runs the server")
    p.add_argument("--seconds", type=int, default=2, help="measured seconds per clean trial")
    args = p.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    available = os.sched_getaffinity(0)
    cpus = [int(x) for x in args.cpus.split(",")] if args.cpus else sorted(available)[:4]
    if (len(set(cpus)) != len(cpus) or not set(cpus) <= available or len(cpus) < 2
            or args.trials < 3 or args.seconds < 1):
        p.error("supply at least two distinct available CPUs, three trials and a positive duration")
    load = work / "load"
    run(["go", "build", "-trimpath", "-o", load, HTTP / "load.go"], work,
        dict(os.environ, GOCACHE=str(work / "go-cache"), GOFLAGS="-mod=readonly", GOPROXY="off"))
    builds = {}
    sdk = {}
    for lane in ["baseline", "candidate"]:
        cli = getattr(args, lane).absolute()
        project = getattr(args, lane + "_project").resolve()
        builds[lane] = build(cli, project, work / lane)
        sdk[lane] = {"identity":subprocess.check_output([cli,"--metadata"],text=True),
                     "lock":(project/"clyth.lock").read_text()}
    record = {"cpus":cpus,"cleanSeconds":args.seconds,"sdk":sdk,"trials":[],"method":"one worker, 4 persistent connections, 1 stream per connection, 13-byte response; clean timings separate from instrumented allocation counts"}
    for trial in range(args.trials+1):
        observed = trial == args.trials
        for protocol in ["http1","http2"]:
            for lane in (["baseline","candidate"] if trial%2 == 0 else ["candidate","baseline"]):
                exe = builds[lane][protocol]
                if observed:
                    exe = exe.with_name(exe.name+"-observed")
                row = measure(load,exe,protocol=="http2",cpus,4,1 if observed else args.seconds,observed)
                row.update(lane=lane, trial=trial, protocol=protocol, instrumented=observed,
                           binarySha256=hashlib.sha256(exe.read_bytes()).hexdigest())
                record["trials"].append(row)
                (work / "results.json").write_text(json.dumps(record,indent=2)+"\n")
                print(lane,protocol,trial,round(row["requests_s"]),row["p99_us"],row.get("calls_request",""),flush=True)
    for protocol in ["http1","http2"]:
        for lane in builds:
            rows = [r for r in record["trials"] if r["protocol"]==protocol and r["lane"]==lane and not r["instrumented"]]
            print(protocol,lane,{key:statistics.median([r[key] for r in rows]) for key in ("requests_s","p99_us","cpu_us_request")})

if __name__ == "__main__":
    main()
