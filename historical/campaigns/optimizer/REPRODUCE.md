# Reproducing the optimizer checks

Run from the extracted source root. `B0` below is the matching verified recovery
compiler, kept separately from this source-only deliverable. `ZIG` is the pinned
Zig 0.16.0 executable. Keep generated work outside the source tree. This pass
was restored from the previous self-hosted checkpoint, not from a fresh Go-seed
bootstrap. Go seed/LSP tests are included in the release gates.

```sh
export CLYTH_TOOLCHAIN_CACHE=/tmp/clyth-optimizer-toolchain
export CLYTH_GO=/path/to/go
python3 release/convergence.py --compiler "$B0" --zig "$ZIG" --out /tmp/clyth-convergence
python3 optimizer/scripts/validate.py --compiler /tmp/clyth-convergence/stage2/clyth --zig "$ZIG" --out /tmp/clyth-validation
python3 optimizer/scripts/measure_observation.py --compiler "$B0" --zig "$ZIG" --out /tmp/clyth-observation
python3 optimizer/scripts/measure_character.py --compiler "$B0" --zig "$ZIG" --out /tmp/clyth-character
```

To compare compile time, supply the previous storage-forwarding recovery compiler
and the new converged compiler to `optimizer/scripts/measure_build.py`. Both build
the same final source; both retain return storage forwarding. Do not run other
validation/compilation commands during timed samples.

Diagnostics only:
- `CLYTH_CORE_IR_DISABLE=observation-window` disables the new temporal rule.
- `CLYTH_CORE_CHARACTER_LITERALS=0` isolates the Core coverage change.

Production defaults remain Core ON / Zig 0.16.0 O2 / LTO OFF / MECC ON / -j4.
The scripts set those build flags explicitly; neither diagnostic is a new default.

`optimizer/results/` contains current concise results. Older `rvo/` and ecosystem
reports describe prior milestones; `optimizer/REPORT.md` is the current report.
`ecosystem/tests/restore_check.py` verifies extraction hashes, rebuilds all units,
compares exact stripped output, and runs nine probes. Its detailed restore receipt
and the recovery executable belong to the separate internal development backup,
not this deliverable. The source archive manifest is integrity metadata only.
