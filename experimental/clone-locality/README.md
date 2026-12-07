# Managed-payload locality experiments

These are private SDKs derived from production release `860b7c05f937629bbb70b3a2236f9c5c416c5d4769b9f5ccf9db28dbc4accc3d`. The public launcher does not select any of them. Results, the exact input checkpoint, confidence intervals, address traces, ELF fingerprints and failure audits are under [benchmarks/results/experiments/clone-locality-2026-11-29](../../benchmarks/results/experiments/clone-locality-2026-11-29/README.md). Implementation lineage and licenses are in [PROVENANCE.md](PROVENANCE.md).

Use Bash from the repository root. Required locally are the qualified Clyth SDK with its pinned Zig, Python 3.12+, GCC with C++20, GNU time, binutils, CMake and Ninja. The recorded host was Linux x86-64. CPU 2 must be available to repeat the pinned schedule. Network access is only needed to prepare missing upstream sources. Use the Boost 1.90 headers prepared by benchmarks/harness/http/fedora-tools.sh in .build/http-portfolio/deps/usr/include. The core header digest is checked during preparation.

```bash
d=experimental/clone-locality
python3 -B "$d/dependencies.py"
python3 -B "$d/candidates.py" --recorded-inputs direct partitioned
p=(production direct partitioned std boost-flat boost-node ankerl segmented emilib2 emhash8 absl emilib2-mix emhash8-mix)
python3 -B "$d/compare.py" prepare "${p[@]}"
python3 -B "$d/legacy.py" prepare "${p[@]}"
python3 -B "$d/scalar.py" prepare "${p[@]}"
python3 -B "$d/qualify.py" direct partitioned
python3 -B "$d/legacy.py" measure "${p[@]}" --id repeat-original --seed 728941 --blocks 15
python3 -B "$d/compare.py" measure "${p[@]}" --id repeat-distributions --seed 190421 --blocks 15 --reuse-pathology-screen
python3 -B "$d/scalar.py" measure "${p[@]}" --id repeat-scalar --seed 22154 --blocks 9
python3 -B "$d/report.py"
python3 -B scripts/verify-release.py --development
```

Use fresh run IDs. The timing drivers fail on an existing ID. The release records each screen and confirmation separately. `--reuse-pathology-screen` verifies inputs and binary digests before referencing the original complete emhash8 and failed emilib2 high-bit trials. Omitting the switch retests both. The original native controls use their own hash and STL/allocator configurations. The `-mix` controls use ankerl's real integer hasher through the upstream customization point.

Without `--recorded-inputs`, candidates.py generates a private SDK from the maintained Clyth sources. The exact measured inputs preserve pre-attribution-comment source offsets, compiler fragments and prelude bytes. The recorded route checks both frontend and platform object digests after rebuilding. Building writes only to .build. The older `packed` lane reproduces a known wrong result on resize-hash.clyth and is retained exclusively for diagnosis. The two final variants pass this case.

The resources.py and trace.py diagnostics run separately from timed programs. The allocation wrapper instruments native allocator calls. The address trace samples the actual copy receiver and source string pointer. The applications.py panel uses the independently generated identifier-concordance oracle and the existing scalar traversal. Large differential or performance suites are outside this experiment.
