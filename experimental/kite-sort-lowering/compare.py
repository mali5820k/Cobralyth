# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare two builds of the same driftSort application on the pinned CPU."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'experimental/sorting'))
from measure import corpus, words, KINDS


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(area, out, cpu):
    os.sched_setaffinity(0, {cpu})
    out.mkdir(parents=True, exist_ok=False)
    names = ('control', 'ports')
    n, blocks, repeats = 16384, 8, 4
    seeds, shapes = (173, 541), ('full', 'duplicates', 'runs')
    metadata = dict(binary={k: sha(area / k) for k in names}, cpu=cpu,
                    source=sha(area / 'ports.clyth'), size=n, blocks=blocks,
                    repetitions=repeats, warmup=1, seeds=seeds, shapes=shapes,
                    kernel='driftSort', runtime='musl-mimalloc-3.7.1',
                    flags=['-O2', '-static', '-g0'], metric='wall ns/element')
    (out / 'metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
    case = out / 'input'
    case.mkdir()
    summaries = []
    with (out / 'raw.jsonl').open('x') as raw:
        for seed in seeds:
            rng = random.Random(seed)
            for shape in shapes:
                a = corpus(n, shape, seed)
                (case / 'keys.bin').write_bytes(words(a))
                (case / 'expected.bin').write_bytes(words(sorted(a)))
                for kind, label in enumerate(KINDS):
                    (case / 'config.bin').write_bytes(words([repeats, kind, 2]))
                    samples = {k: [] for k in names}
                    order = list(itertools.islice(itertools.cycle((False, True)), blocks))
                    rng.shuffle(order)
                    for block, reversed_order in enumerate(order):
                        lanes = names[::-1] if reversed_order else names
                        for pos, lane in enumerate(lanes):
                            ns = list(map(int, subprocess.check_output(
                                [area / lane], cwd=case, text=True, timeout=15).split()))
                            if len(ns) != repeats or min(ns) <= 0:
                                raise ValueError((lane, ns))
                            samples[lane].append(median(ns[1:]) / n)
                            row = dict(seed=seed, shape=shape, kind=label, lane=lane,
                                       position=pos, block=block, elapsed_ns=ns)
                            raw.write(json.dumps(row) + '\n')
                        raw.flush()
                    ratios = [b / a for a, b in zip(samples['control'], samples['ports'])]
                    summaries.append(dict(seed=seed, shape=shape, kind=label,
                                          control=median(samples['control']),
                                          candidate=median(samples['ports']),
                                          paired_ratio=median(ratios), ratios=ratios))
    (out / 'summary.json').write_text(json.dumps(summaries, indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--area', type=Path, default=ROOT / '.build/sort-study/kite-lowering')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--cpu', type=int, default=min(os.sched_getaffinity(0)))
    args = p.parse_args()
    compare(args.area.resolve(), args.out.resolve(), args.cpu)
