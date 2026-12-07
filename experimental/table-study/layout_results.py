# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Summarize the two immutable table layout comparisons, excluding their warmup blocks."""
import argparse
import json
from pathlib import Path
from statistics import median
from run import RESULTS, digest


def read(base, suffix):
    path = RESULTS / (base + suffix + ".json")
    return json.loads(path.read_bytes()), {"file": path.name, "sha256": digest(path)}


def stats(samples):
    values = sorted(samples)
    return {"median": median(values), "min": values[0], "max": values[-1], "samples": len(values)}


def summarize(base):
    scalar, sref = read(base, "")
    managed, mref = read(base, "-managed")
    apps, aref = read(base, "-applications")
    if scalar["rejections"]:
        raise ValueError(scalar["rejections"])
    cases = {}
    blocks = set(range(1, scalar["repetitions"] + 1))
    active = sorted({row["case"] for row in scalar["records"]})
    for case in active:
        lanes = cases[case] = {}
        for lane in scalar["sha256"]:
            rows = [r for r in scalar["records"] if r["case"] == case and r["lane"] == lane and r["block"]]
            assert len(rows) == len(blocks) and {r["block"] for r in rows} == blocks
            count = scalar["inputs"][case]["count"]
            lanes[lane] = {op: stats(r["ns"][op] / count for r in rows) for op in rows[0]["ns"]}
    phases, family, rss = {}, {}, {}
    for lane in managed["bins"]:
        rows = [r for r in managed["records"] if r["lane"] == lane and r["block"]]
        assert len(rows) == len(blocks) and {r["block"] for r in rows} == blocks
        phases[lane] = {}
        for op in rows[0]["phases"]:
            samples = [r["phases"][op] for r in rows]
            phases[lane][op] = stats(s["elapsedNs"] / s["operations"] for s in samples)
        timings = [r for r in apps["samples"] if r["lane"] == lane and r["block"]]
        assert len(timings) == len(blocks) and {r["block"] for r in timings} == blocks
        family[lane] = stats(r["ns"] / 1e6 for r in timings)
        rss[lane] = {case: stats(r["KiB"] for r in apps["peakRSS"] if r["lane"] == lane and r["case"] == case)
                     for case in ("managed", "identifiers", "scalar")}
    return dict(raw=[sref, mref, aref], scalarNsPerOperation=cases, managedNsPerOperation=phases,
                identifierApplicationMs=family, processPeakKiB=rss)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("screen")
    p.add_argument("confirm")
    p.add_argument("output", type=Path)
    args = p.parse_args()
    summary = {stage: summarize(getattr(args, stage)) for stage in ("screen", "confirm")}
    args.output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
