# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Look up a relocated input in an immutable native benchmark receipt."""
from pathlib import Path


def recorded_digest(hashes, path):
    if str(path) in hashes:
        return hashes[str(path)]
    candidates = {value for name, value in hashes.items() if Path(name).name == path.name}
    if len(candidates) != 1:
        raise ValueError(f"missing or ambiguous receipt entry for {path.name}")
    return candidates.pop()
