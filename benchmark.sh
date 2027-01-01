#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")" && pwd)
# GNU timeout controls the whole process group, including compiler and server children.
# Leave two seconds for forced cleanup within the twenty-minute wall-clock limit.
case "${1:-run}" in
  smoke)
    shift
    if (( $# )); then echo 'Usage: ./benchmark.sh smoke' >&2; exit 2; fi
    # Keep the rehearsal separate from published observations.
    mkdir -p "$root/.build/bench-smoke"
    export CLYTH_BENCH_RESULTS
    CLYTH_BENCH_RESULTS=$(mktemp -d "$root/.build/bench-smoke/run.XXXXXXXX")
    echo "Clyth-only rehearsal. Results in $CLYTH_BENCH_RESULTS"
    selection=(--id "smoke-${CLYTH_BENCH_RESULTS##*.}" --languages clyth
               --tracks sustained-collection,sustained-http --efficiency-seconds 4)
    "$root/benchmark.sh" prepare --require-all "${selection[@]}"
    "$root/benchmark.sh" run "${selection[@]}"
    python3 -B - "$CLYTH_BENCH_RESULTS" <<'PYTHON'
import json
from pathlib import Path
import sys

seen = set()
for path in Path(sys.argv[1]).glob("applications/v1/*/lifetimes.json"):
    for cell in json.loads(path.read_bytes())["cells"]:
        if cell["whole_operations"] <= 0 or cell["seconds"] != 4:
            raise SystemExit(f"Incomplete measurement in {path}")
        seen.add(cell["lane"])
if seen != {"clyth", "clyth-h2o", "clyth-web-http1"}:
    raise SystemExit(f"Unexpected rehearsal results: {sorted(seen)}")
print("Verified Vector, HTTP/1.1 and HTTP/2. Rehearsal only.")
PYTHON
    exit 0 ;;
  export) shift; exec python3 -B "$root/benchmarks/harness/website_export.py" "$@" ;;
  endurance) shift; exec python3 -B "$root/benchmarks/harness/endurance.py" "$@" ;;
  prepare|publish|plan|--help|-h) ;;
  *) exec timeout --signal=TERM --kill-after=2s 1197s python3 -B "$root/benchmarks/harness/deadline.py" "$@" ;;
esac
exec python3 -B "$root/benchmarks/harness/campaign.py" "$@"
