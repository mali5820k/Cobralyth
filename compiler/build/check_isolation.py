# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Counterexample for the stage allowlist, using the same kernel policy as emissions."""
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from seal import restrict

allowed, *hidden = map(Path,sys.argv[1:])
restrict([(str(allowed),False)])
with allowed.open('rb') as f:
    assert f.read(1)
for forbidden in hidden:
    try:
        with forbidden.open('rb') as f:
            f.read(1)
    except PermissionError:
        print('denied',forbidden)
    else:
        raise SystemExit(f'leaked dependency: {forbidden}')
