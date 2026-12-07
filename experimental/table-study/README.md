# Map and Set study

[Final production selection and reproduction](../../benchmarks/results/experiments/table-selection-2026-11-28/README.md) · [Earlier campaign and controls](../../benchmarks/results/experimental-providers/TABLE-STUDY.md)

The experiment builds complete, private Clyth SDKs. Ordinary Map and Set source compiles through their normal CLI. The initial campaign selected the folded integer hash on CC/Verstable. The final campaign selected the native grouped implementation for production. A separate Boost-derived grouped topology and a high-bit CC indexing variant expose the trade between scalar search, growth, and managed values. All experimental frontends and temporaries live under .build/table-study.

## Native inputs and standalone reproduction

The CPU-2 runs used x86-64 Linux, GCC 16, Rust 1.99.1 and the pinned Zig 0.16.0/musl Clyth SDK identified in build.py. The original qualified recovery SDK is selected explicitly from dist/releases. An alternative baseline can be supplied with CLYTH_TABLE_BASE. Retain its identity with any rerun. Exact historical reproduction also requires the campaign source checkpoint. Rebuilding with subsequently modified compiler or library source constitutes a new experiment.

Provide Boost 1.90.0 headers and the unpacked hashbrown 0.17.2 crate. The defaults locate both in the existing HTTP benchmark dependency directory. Supply --boost-include or --hashbrown to controls.py build for alternate paths. Controls use release defaults without ISA-specific flags. The hashbrown matched lane builds the real crate with the stable allocator, inline-more and an explicitly supplied fold for int32. The Rust idiomatic lane leaves the standard RandomState intact. Each C++ emilib2 container has its own executable because the upstream Map and Set headers define overlapping names.

From the project root:

~~~sh
python3 -B experimental/table-study/controls.py prepare
python3 -B experimental/table-study/controls.py build
python3 -B experimental/table-study/build.py
python3 -B experimental/table-study/build.py --grouped
python3 -B experimental/table-study/build.py --high
python3 -B experimental/table-study/apps.py
python3 -B experimental/table-study/qualify.py scalar
python3 -B experimental/table-study/qualify.py group
python3 -B experimental/table-study/qualify.py high
python3 -B experimental/table-study/run.py --cpu 2 --id tables-native-local --seed 82047 --reps 5
python3 -B experimental/table-study/run_group.py --high --cpu 2 --id tables-final-local --seed 3115 --reps 5
python3 -B experimental/table-study/run_group.py --high --cpu 2 --id tables-confirm-local --seed 5155 --reps 7 --subset dense-16384 random-16384 dense-24576 random-65536 same-low16-16384 same-home-high-512 same-home-folded-512
~~~

The first command fetches exact upstream pins into the build area and checks content digests. The remaining commands run offline. For the final canonical source use build.py --integrated and qualify.py integrated. The integrated compiler uses a private method for the mixer. The integer/noninteger specialization discriminator is reusable compiler code and works within the Go bootstrap parser’s supported subset. To repeat resource-only measures run memory.py --cpu 2 --input-run tables-final-local --id tables-memory-local after collection measurements. The RSS probe launches each executable from GNU time and includes the complete process lifecycle. The Python-generator RSS floor in older timing receipts makes those raw RSS fields unusable for this purpose.

Each timing receipt stores executable hashes, the input generator seed and dataset digests, operation durations, order, environment and explicit failed cells. For the Clyth/native shared-input matrix, an insertion and replacement pass precede verified hit, miss and erase phases. The independent large managed application verifies copies, transfer and embedded-NUL content. Checkpoints retaining the exact emitted IR, assembly, patch and private compiler generations are under .build/table-study.

## Sources and licenses

- CC controls and the common payload handling derive from Jackson L. Allan’s CC/Verstable. The existing RapidHash implementation supplies its native wide multiply-and-fold primitive. Their exact texts and original credits are in the project registry.
- The choice of one folded multiplication and its scalar multiplier is adapted from Martin Leitner-Ankerl’s unordered_dense v4.8.1, commit 3234af2c03549bc85656bfd3a86993bf1cd8aef1. The upstream header credits Wang Yi’s wyhash. The precise original wyhash revision was not supplied by unordered_dense. The verified Unlicense text is included alongside the MIT notice. [Pinned header](https://github.com/martinus/unordered_dense/blob/3234af2c03549bc85656bfd3a86993bf1cd8aef1/include/ankerl/unordered_dense.h) · [MIT](ANKERL-LICENSE.txt) · [Unlicense](WYHASH-LICENSE.txt)
- Group15 metadata, hash reduction, filtered overflow bits, high-bit group positioning, quadratic groups and erase accounting derive from Boost.Unordered 1.90.0. group15.clyth credits Joaquin M Lopez Munoz, Christian Mazakas and Braden Ganetsky. high.clyth adapts only the selection of disjoint index/fingerprint bits. Byte-equality-mask lowering in match_bytes.clyth was independently implemented in Kite using a typed 16-byte LLVM load, compare and result bitcast. [Pinned FOA source](https://github.com/boostorg/unordered/blob/11e05a3c4c449a46819f0030e7d105fbc154d476/include/boost/unordered/detail/foa/core.hpp) · [Boost license](BOOST-LICENSE.txt)
- emilib2 is native comparison code only, pinned at e7c21567a8b28130c9ba290829f4220a50337877. emilib2_check.cpp exercises the aligned-key failure through the upstream public API. [Native source](https://github.com/ktprime/emhash/tree/e7c21567a8b28130c9ba290829f4220a50337877/include/emilib) · [Project license](EMHASH-LICENSE.txt) · [Header notice](EMILIB2-NOTICE.txt)
- hashbrown 0.17.2 supplies the upstream SwissTable control. Its code is confined to the benchmark executable. [Pinned crate](https://github.com/rust-lang/hashbrown/tree/838464314d0fac9e797c9dc1da99e5a4c07c54ae) · [MIT](HASHBROWN-MIT.txt) · [Apache 2.0](HASHBROWN-APACHE.txt)

attribution.py documents the exact components and emits private SDK and application notices. User applications link native Clyth tables. Boost, emilib2, unordered_dense and hashbrown reference headers or libraries never enter the Clyth production link.

## Returning the validated payload address

The addressed candidate keeps the 15-slot Boost topology. The first matching lane returns the actual payload address. A miss or another matching fingerprint can enter the out-of-line continuation. Erasure still retains the slot number needed to update metadata. Managed replacement retains its existing slot-based path and calculates the payload address after independent copy construction. The native Clyth address transport and trusted Kite code-placement hints are original work. The Boost-derived operations and their licenses are listed above.

The [confirmation and release decision](../../benchmarks/results/experiments/literal-group-2026-11-28/README.md) include both the rebuilt index-returning control and the preceding production CC table. To reproduce on a new checkout, prepare the native controls as above, and run the following from the root. Both native control hashes are recorded in each receipt. Use fresh run IDs on subsequent invocations.

~~~sh
export CLYTH_TABLE_BASE="$PWD/dist/releases/clyth-v1.0.0-7ee6b68b7598c18ac0422a06feed18bdb3d316377cef33f774fe88420ac9d139"
python3 -B experimental/table-study/build.py --grouped
python3 -B experimental/table-study/build.py --addressed
python3 -B experimental/table-study/apps.py --addressed
python3 -B experimental/table-study/qualify.py addressed
python3 -B experimental/table-study/run_group.py --addressed --cpu 2 --id table-address-local --seed 12421 --reps 9 --subset dense-16384 random-16384 same-low16-16384 random-65536 same-home-folded-512
~~~

The measurement used the private compiler source at the time of the experiment. The evidence directory includes unified diffs from the selected production source to each measured private compiler. The generated private SDKs and qualification receipt are under the directory selected by `CLYTH_TABLE_WORK`, which defaults to `.build/table-study`.

## Cached group position, folded failure edges and payload prefetch

The [Boost comparison](../../benchmarks/results/experiments/boost-path-2026-11-28/README.md) includes the unchanged direct-address control, three private candidates, native Boost, and production CC. The private lookup uses the shift for the last committed group allocation, a repeated-fingerprint word and an outlined insertion miss. Managed membership consumes the checked slot directly. The prefetch variant also computes a candidate group's payload base in native width and requests a read prefetch after a nonempty fingerprint match. Managed equality, independent copying and rollback use the normal contracts.

For a fresh experiment, set `CLYTH_TABLE_BASE` to an absolute sealed SDK directory and `CLYTH_TABLE_WORK` to an empty project-local output directory. Prepare native controls as above. The flags below build the grouped table with the current compiler source. The historical lanes can be reproduced from the exact archived prelude and compiler patches linked in the comparison.

~~~sh
python3 -B experimental/table-study/build.py --addressed
python3 -B experimental/table-study/build.py --positioned
python3 -B experimental/table-study/build.py --prefetched
python3 -B experimental/table-study/apps.py --prefetched
python3 -B experimental/table-study/apps.py --positioned
python3 -B experimental/table-study/qualify.py positioned
python3 -B experimental/table-study/qualify.py prefetched
~~~

To build the standalone addressed binaries required by the comparison, compile both workload sources with the addressed SDK. The four-byte key stream is generated by the runner and reused across lanes. Use a fresh receipt ID for each run.

~~~sh
"$CLYTH_TABLE_WORK/addressed-sdk/bin/clythc" build experimental/table-study/workload.clyth -o "$CLYTH_TABLE_WORK/addressed"
"$CLYTH_TABLE_WORK/addressed-sdk/bin/clythc" build benchmarks/clyth/matched/record-large.clyth -o "$CLYTH_TABLE_WORK/managed-addressed"
python3 -B experimental/table-study/run_group.py --positioned --prefetched --cpu 2 --id boost-path-local --seed 8053 --reps 9 --subset dense-16384 random-16384 same-low16-16384 dense-24576 random-24576 random-65536 same-home-folded-512 same-home-high-512
~~~

For diagnostics, `probe_counts.py SDK EMITTED_LL OUTPUT DATASET...` instruments a separate executable. Add `--managed` for the large record workload. The evidence includes the two counter increments applied to a private copy of Boost's pinned header. Original Boost headers and timed controls retain their original bytes. The fixed-search runs use `experimental/fundamentals/verify-performance.py`.

## Preserved topology and owned-row cloning

The [layout comparison](../../benchmarks/results/experiments/group-layout-2026-11-28/README.md) compares separate metadata and payload allocations, paired groups, and payload groups indexed backwards from the control directory. The first-lane fingerprint and overflow logic in `layout-probe.clyth` derives from the pinned Boost.Unordered implementation. The layout variants, duplicate-ownership cleanup boundary and trusted Kite native span operations are original Clyth work. Private SDK applications include the applicable Boost notice.

For reproduction, prepare the native controls above in the selected work directory. The application lane named `production` uses the sealed public SDK directly. The comparison used the previous prefetched binaries with the hashes preserved in the raw receipts. Fresh builds must use equivalent sources and record their own hashes.

~~~sh
export CLYTH_TABLE_BASE="$(dirname "$(dirname "$(readlink -f dist/clythc)")")"
export CLYTH_TABLE_WORK="$PWD/.build/reproduce-layout"
export TMPDIR="$CLYTH_TABLE_WORK/tmp"
mkdir -p "$TMPDIR"
python3 -B experimental/table-study/controls.py prepare
python3 -B experimental/table-study/controls.py build
python3 -B experimental/table-study/build.py --prefetched
python3 -B experimental/table-study/apps.py --prefetched
"$CLYTH_TABLE_BASE/bin/clythc" build experimental/table-study/workload.clyth -o "$CLYTH_TABLE_WORK/production"
"$CLYTH_TABLE_BASE/bin/clythc" build benchmarks/clyth/matched/record-large.clyth -o "$CLYTH_TABLE_WORK/managed-production"
for lane in split cluster reverse; do
  python3 -B experimental/table-study/build.py --layout "$lane"
  python3 -B experimental/table-study/apps.py --layout "$lane"
  python3 -B experimental/table-study/qualify.py "$lane"
done
python3 -B experimental/table-study/layout_apps.py build
cases="dense-16384 random-16384 same-low16-16384 stride256-16384 dense-24576 random-24576 random-65536 same-home-folded-512 same-home-high-512"
for phase in screen confirm; do
  if [ "$phase" = screen ]; then seed=29281; reps=7; else seed=77291; reps=9; fi
  id="layout-local-$phase"
  python3 -B experimental/table-study/run_group.py --layouts --cpu 2 --id "$id" --seed "$seed" --reps "$reps" --subset $cases
  python3 -B experimental/table-study/layout_apps.py measure --cpu 2 --id "$id" --seed "$seed" --reps "$reps"
done
python3 -B experimental/table-study/layout_results.py layout-local-screen layout-local-confirm "$CLYTH_TABLE_WORK/summary.json"
~~~

Clone counters use a separately instrumented executable. The operation marker uses the managed workload's own timed boundaries.

~~~sh
python3 -B experimental/table-study/probe_counts.py "$CLYTH_TABLE_WORK/split-sdk" "$CLYTH_TABLE_WORK/managed-split.ll" "$CLYTH_TABLE_WORK/clone-split" "$CLYTH_TABLE_WORK" --managed --clone
~~~
