#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check mtimes on the active checkout without following symlinks or entering archives."""
from collections import Counter
import json
import os
from pathlib import Path
import stat

ROOT = Path(__file__).resolve().parents[1]
OMIT = {'.build', '.git', '.agents', '.codex', '.aws', 'Clyth_V1_Release_Documentation'}
PRESERVED = {'historical': 'historical recovery material', 'dist/releases': 'sealed distribution',
             'module-src/runtime': 'frozen translation references',
             'ecosystem/upstream': 'pinned upstream snapshots',
             'benchmarks/results/history':'immutable benchmark history',
             'benchmarks/results/raw':'immutable raw measurements'}


def audit():
    active = Counter()
    epochs = {}
    def raise_walk_error(error):
        raise error
    for directory, dirs, files in os.walk(ROOT, onerror=raise_walk_error):
        base = Path(directory).relative_to(ROOT)
        if base == Path('.'):
            dirs[:] = [d for d in dirs if d not in OMIT]
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for path in [base/n for n in dirs+files] + ([base] if base==Path('.') else []):
            st = (ROOT/path).lstat()
            kind = 'directory' if stat.S_ISDIR(st.st_mode) else 'link' if stat.S_ISLNK(st.st_mode) else 'file'
            bucket = next((label for prefix,label in PRESERVED.items()
                           if path.is_relative_to(prefix)), 'active')
            if bucket=='active':
                active[kind] += 1
            if st.st_mtime_ns < 86400 * 10**9:
                epochs.setdefault(bucket,[]).append(str(path))
    for paths in epochs.values():
        paths.sort()
    return {'field':'lstat mtime, first UTC day of 1970 or earlier',
            'excluded_roots':sorted(OMIT),'active_scanned':dict(active),'epoch_paths':epochs}


if __name__ == '__main__':
    report=audit()
    print(json.dumps(report,indent=2))
    raise SystemExit(bool(report['epoch_paths'].get('active')))
