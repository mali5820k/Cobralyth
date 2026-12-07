# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run the native, ABI, failure-injection and convergence gates for the private layouts."""
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
previous=HERE.parent/'clone-locality'
sys.path.insert(0,str(previous))
from qualify import focused,ROOT
OUT=ROOT/'benchmarks/results/experiments/ordered-clone-2026-11-29'
if __name__=='__main__':
    receipts=Path(sys.argv[1]);receipts.mkdir(exist_ok=True,parents=True)
    for lane in sys.argv[2:]:
        sources=[previous/'packed-lifecycle.clyth',previous/'resize-hash.clyth',HERE/'history.clyth']
        if lane.startswith('column-scoped'):sources.append(HERE/'selection.clyth')
        focused(lane,receipts,sources)
