# Focused v1.1.0 comparison

Use two installed Linux SDK prefixes and a fresh directory. From the compiler source root, run the following commands.

```sh
testdir=compiler/development/architecture/performance-v110
work="$PWD/.build/compare-v110"
python3 -B "$testdir/compare.py" "$BEFORE/bin/clythc" "$AFTER/bin/clythc" "$work"
python3 -B "$testdir/audit.py" "$BEFORE" "$AFTER" "$work"
```

The comparison compiles the same three sources with each SDK and records 32 randomized paired trials in observations.json. It checks the application results. Collection case 2 verifies each inserted value. The first sample excludes setup. The warm sample is the median of the next nine runs with a fresh collection each time. The second script instruments only calls to realloc inside dense.grow, using the emitted LLVM IR. The extra growth in the collections process is for a different element width. The width4 count isolates the 32-bit vector. Never use the instrumented binaries for timing.

Check that only private append prefixes qualify and isolate the effect on later phases with one executable. Use the same working directory from compare.py.

```sh
python3 -B "$testdir/private-prefix.py" "$AFTER/bin/clythc" "$work/guards"
python3 -B "$testdir/isolate.py" "$AFTER" "$work"
```

The allocation audit compares the earlier SDK before the local and int32 optimizations to the current candidate. For comparison against the immediately preceding v1.1.0 build, run compare.py and isolate.py without audit.py. Both v1.1.0 builds already have the local and int32 improvements. The isolation control changes just one decision in the test IR. The test executable reads the mode once before initial capacity selection. Its 48 paired trials compare the later List phases under different allocator histories. Its switch is absent from production.

### Reproduce the List allocation history

Use the SDK with private Vector reservation as BEFORE and the build with the full-page retention change as AFTER. Run compare.py and isolate.py above first.

```sh
python3 -B "$testdir/list-history.py" "$BEFORE" "$AFTER" "$work"
python3 -B "$testdir/history-control.py" "$work"
```

The first audit checks application IR identity, instruments allocations and frees, and collects peak resident memory from uninstrumented processes. The second test crosses two choices in one executable, using 48 shuffled rounds on one CPU. The row 2/1 uses two retained full pages and the optimized Vector reservation. The row 0/1 changes just the allocator setting. Rows ending in /0 disable the reservation in this test executable. The tests require Linux, a matching LLVM toolchain and no mimalloc environment overrides. Compare checksums and phase counts before interpreting timings.

Check independent integer List copies separately from the matched program. Run from a fresh output directory with no allocator overrides.

```sh
python3 -B "$testdir/list-sizes.py" "$BEFORE/bin/clythc" "$AFTER/bin/clythc" "$work/sizes"
```

The size sweep uses 24 interleaved pairs per size. It changes the original list after copying it, drains the copy in order and checks every value against the sequence 1 through n. The final phase includes the mutation, verification and transfers. The combined column is the median of per-run totals. Compare like sizes. A page fault may move between phases as memory fills. The sweep deliberately omits earlier Vector activity, so its numbers are separate from the matched workload.

The Linux target uses 32 KiB slices, separate small-page metadata and a 128 MiB initial virtual reservation. This is a starting size. Check alignment, growth beyond that reservation and handoff to another thread using the installed musl driver.

```sh
sdk=$(dirname "$(dirname "$(readlink -f "$AFTER/bin/clythc")")")
"$sdk/libexec/zig-c.sh" -g0 -fno-builtin -pthread "$testdir/allocator-capacity.c" "$sdk/lib/allocator.o" -o "$work/capacity"
"$work/capacity"
```

The test requests 192 MiB concurrently and touches the ends of every block. It does not require all 192 MiB to be physically resident. The SDK retains upstream alignment, growth and free semantics. Allocator options can change timings, resident memory and which phase first touches an operating-system page.

### Integer Map and Set growth

The lifecycle test builds a new collection without reserving space, inserts a permutation of the integers from 0 to 16,383, checks every entry and releases the collection. One reported operation is an entire batch. A Map read compares the value with the loop counter plus one. A Set read checks membership. Neither operation measures insertion alone.

For a checkout with the frozen v1.1.0 SDK and its corresponding clyth-stdlib checkout alongside Cobralyth, set BEFORE to the directory containing bin/clythc. The following builds the new library in a private directory and leaves the installed SDK unchanged. The compiler's normal architecture build also applies integer-growth.patch when it prepares its own target sources. Apply the patch only once.

```sh
arch="$PWD/compiler/development/architecture"
trial=$(mktemp -d "$PWD/.build/map-set.XXXXXXXX")
prefix=$(dirname "$(dirname "$(realpath "$BEFORE/bin/clythc")")")
cp -R ../clyth-stdlib/core "$trial/core"
patch --fuzz=0 -p2 -d "$trial/core/src" < "$arch/integer-growth.patch"
python3 -B "$trial/core/build-target.py" --sdk "$prefix" --out "$trial/target"
manifest="$trial/target/manifest.json"
python3 -B "$arch/build.py" --self-host --default-target-manifest "$manifest" \
  --default-target-sha256 "$(sha256sum "$manifest" | cut -d' ' -f1)" > "$trial/build.log"
AFTER="$(tail -1 "$trial/build.log")/selfhost-generation-3"
```

The phase comparison uses each target with both compilers. Approve the two local manifests in a private data directory first. Only use SDKs and libraries whose source you trust.

```sh
export XDG_DATA_HOME="$trial/data"
for sdk in "$prefix" "$AFTER"; do
  file=$(realpath "$sdk/target-library.json")
  "$AFTER/bin/clythc" install-stdlib "$file" "$(sha256sum "$file" | cut -d' ' -f1)"
done
python3 -B "$arch/performance-v110/integer-growth.py" \
  "$BEFORE/bin/clythc" "$AFTER/bin/clythc" "$trial/results" --phases --cpu 0
```

Use an allowed, idle core. Add `--peers .build/http-portfolio/lifecycle/apps.json` for existing Java and .NET builds. The default is three alternating rounds with three seconds of warmup and five measured seconds per run. Use `--seconds 300 --pairs 1` for five minutes per lane. The script stores its measurements under the specified output directory and leaves the published campaigns unchanged.

The uninstrumented binaries run the original workload. A separate diagnostic inserts clock reads at phase boundaries, times 2,000 batches and drops the first 80 from the medians. Release time includes the return and clock overhead. The audit build counts allocator calls, logical releases, peak requested bytes and peak allocator-usable bytes, in that order. These are simultaneous live allocations in one batch. Process RSS also includes allocator pages, program code and runtime state. Never compare instrumented throughput against an uninstrumented run.

The correctness test checks 100,000 keys across five distributions. It checks insert results and values independently, deletes rows before growth, reinserts them, overwrites values, clones and clears the original collections, then compares complete iteration order between SDKs. It also covers wide keys, owned string values and a call that changes a global used by the right operand of a comparison.

Two changes address different parts of the test.

* On doubling, an existing home group splits into two children. When both children are empty, the library can put each undisplaced integer row in the next free lane of the appropriate child. A prior spill or a displaced row sends the remaining rows through the normal probe sequence. Existing-key updates still check for a hit first. Hashes, capacities, occupancy limits and row sizes stay the same.
* In a loop comparison such as `read(i) != i + 1`, the compiler can compute a local integer step independently of the call. In the earlier optimized assembly, the next iteration took its index from the returned value on the equal path. That forced a wait for each lookup. Compare the loop back-edge in the two builds. The new code still checks every value, but can start the next lookup using the incremented index. Globals and operations that can have side effects keep their original evaluation order.

### Recheck a short HTTP/2 result

Use the two compiled Clyth benchmark servers and the same prepared Go load generator for both. Run on an otherwise idle host. From the repository root, select the appropriate cores for the machine. For the i5-13600K comparison the server used CPU 0 and the client used 8, 10, 12 and 13.

```sh
python3 -B compiler/development/architecture/performance-v110/paired-h2.py \
  "$OLD_SERVER" "$NEW_SERVER" "$PWD/.build/h2-pairs" \
  --seconds 4 --pairs 6 --cpu 0 --clients 8 10 12 13
```

Each pair starts a fresh server per build, alternates which build runs first and uses the same three-second warmup, eight loopback connections and eight streams per connection. This is cleartext HTTP/2 with prior knowledge. Check the executable hashes, response validation, client and server CPU per request, and the range of paired differences. Keep different durations and CPU assignments separate. Each worker has a per-second histogram, so the amount of memory held by the load generator depends on the duration.
