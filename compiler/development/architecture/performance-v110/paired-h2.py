#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Alternate two Clyth HTTP/2 servers with the existing loopback measurement client."""
import argparse
import fcntl
import os
from pathlib import Path
import statistics
import sys

repo = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(repo / "benchmarks/harness"))
from campaign import BASE
from common import atomic_json, digest, environment
from http_portfolio import DEPS, topology
from runtime_efficiency import http_case

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("before", type=Path)
parser.add_argument("after", type=Path)
parser.add_argument("output", type=Path)
parser.add_argument("--cpu", type=int, default=0)
parser.add_argument("--clients", type=int, nargs="+", default=[8, 10, 12, 13])
parser.add_argument("--seconds", type=int, default=4)
parser.add_argument("--pairs", type=int, default=6)
args = parser.parse_args()
cpus = [args.cpu, *args.clients]
if len(set(cpus)) != len(cpus) or not set(cpus) <= os.sched_getaffinity(0):
    parser.error("select distinct allowed server and client CPUs")
if args.seconds < 1 or args.pairs < 2 or args.pairs % 2:
    parser.error("choose a positive duration and a positive even pair count")
if not (DEPS / "load").is_file():
    parser.error("prepare the HTTP portfolio client first")
BASE.mkdir(parents=True, exist_ok=True)
lock = (BASE / "campaign.lock").open("a")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
out = args.output.resolve()
out.mkdir(parents=True)
programs = {}
for name, exe in (("before", args.before), ("after", args.after)):
    programs[name] = dict(language="clyth", run=[str(exe.resolve())], executable_sha256=digest(exe))
report = dict(server=args.cpu, clients=args.clients, topology=topology(cpus),
              client_sha256=digest(DEPS / "load"), seconds=args.seconds, programs=programs, runs=[])
env = environment()
for pair in range(args.pairs):
    for name in list(programs)[::1 if pair % 2 == 0 else -1]:
        program = programs[name]
        assert digest(program["run"][0]) == program["executable_sha256"]
        assert digest(DEPS / "load") == report["client_sha256"]
        folder = out / f"{pair}-{name}"
        folder.mkdir()
        row = http_case("clyth-h2o", program, args.seconds, args.cpu, args.clients, "h2", env, folder)
        atomic_json(folder / "data.json", row)
        assert not row["failures"] and row["total_dials"] == row["checked_connections"] == 8
        # Completions in flight at the deadline may occupy one last partial second.
        assert sum(part["requests"] for part in row["series"]) == row["requests"] == row["operations"]
        report["runs"].append(dict(pair=pair, name=name, rate=row["operations_per_second"],
                                   server_ns=row["server_cpu_ns_per_request"],
                                   client_ns=row["client_cpu_ns_per_request"]))
        atomic_json(out / "observations.json", report)
        print(pair, name, round(row["operations_per_second"]), flush=True)
for name in programs:
    runs = [row for row in report["runs"] if row["name"] == name]
    print(name, "median req/s, server ns/req, client ns/req",
          *(round(statistics.median(row[k] for row in runs)) for k in ("rate", "server_ns", "client_ns")))
