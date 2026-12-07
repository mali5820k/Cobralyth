# V1.0.0 collection benchmarks

Run from the checkout. The matrix builds the Clyth workload through the supplied public compiler and the C control with that release’s pinned musl toolchain, CC and RapidHash. Both use release optimization. Every timing phase has a checked operation count and checksum.

```sh
python3 -B benchmarks/harness/matched/native_matrix.py /absolute/path/to/clythc .build/collection-release --pairs 12
```

The 56 phases include contiguous Vector, doubly linked List, Map, Set, counted strings, and independently owned records. Both programs end the lifetime of the text-key workload before allocating the managed records. Report absolute nanoseconds per operation and the Clyth/C ratio. Hashes and raw per-process measurements live in the output directory’s `results.json`.

Use `compare.py BEFORE AFTER RESULT --rounds 18` to compare two compiler builds against one identical C control. It checks input digests, pins the CPU, warms the processes, and balances all six execution orders. The primary CC matrix includes a successful-lookup workload. The supplemental `lookup.clyth` and `lookup-reference.c` exercise hit-only, mixed, and missing keys with the same observable missing-key behavior.

`access-codegen.py BEFORE_CLI AFTER_CLI MATRIX OUTPUT` captures emitted and optimized LLVM, machine-code excerpts, and independent same-algorithm timings for counted substring search and suffix removal. Keep these results distinct from the primary CC matrix. Run detailed instrumented tests separately from the clean timing trials.

The managed-record comparison uses two native CC controls. One stores eligible records inline as Kite does. The other stores separately allocated descriptors. Both duplicate mutable counted payloads and check mutation after an embedded NUL. `lookup.py` exercises all-hit, half-hit and all-miss queries with the same missing-key result in both languages.

~~~sh
python3 -B benchmarks/harness/matched/lookup.py "$CLI" .build/lookup --pairs 24
python3 -B benchmarks/harness/matched/records.py "$CLI" .build/record-layout --rounds 24
python3 -B benchmarks/harness/matched/phase-counters.py "$CLI" .build/record-layout .build/record-events --pairs 6
python3 -B benchmarks/harness/matched/phase-counters.py "$CLI" .build/record-layout .build/record-allocations --pairs 6 --allocations
~~~

The counter driver accepts either a completed primary matrix or a managed-record run. It verifies source and binary inputs against the timing receipt, relinks diagnostic executables, pins the same CPU, and checks every workload checksum. Hardware trials require permission to count user-mode events. Allocation trials report calls and requested bytes per operation. Published results are available in [the canonical index](../../results/latest.json).
