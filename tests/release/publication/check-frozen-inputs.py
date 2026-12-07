#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare release-checkout bootstrap inputs against the source-only production qualification."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def check():
    inputs = json.loads((HERE/'bootstrap-inputs.json').read_bytes())
    receipt = json.loads((HERE/'frozen-bootstrap-inputs.json').read_bytes())
    if len(inputs)!=receipt['inputsChecked']:
        raise ValueError('incomplete bootstrap inventory')
    for name, expected in inputs.items():
        path=ROOT/name
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=expected:
                raise ValueError('changed bootstrap input: '+name)
    selected = (ROOT/'compiler/production-release.txt').read_text().strip()
    if selected!=receipt['sourceOnlyRun']['release']:
        raise ValueError('production SDK pin differs')
    print(f'{len(inputs)} production inputs match the source-only bootstrap for {selected}.')


if __name__=='__main__':
    check()
