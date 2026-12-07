Build final compiler with selectors unset. Use focused.py for opt-in transport checks,
then deferred-finish focused/bridge safety and convergence.py for default fallback.
Build_h2.py freezes identical H2 source/compiler options and produces separate
control/experiment executables and kept-build paths. h2_correctness.py exercises
headers, pending dynamic eviction, close and shutdown, without benchmarking.

Only after correctness/convergence pass: instrument_parameters.py on each kept
build (once); instrument_metadata.py relinks test-only allocation/estate accounting.
accounting_batch.py runs one matched 100/200 request slope batch on pinned CPUs.
This is sequential diagnostic request rate, not saturated server throughput.
It includes debug quarantine/assertion costs. It does not establish C parity.

No competitor source is needed. No H2 application/library source is modified.
All selectors are internal audited intent, not automatic proof. Never enable the
experiment on arbitrary code merely to obtain smaller estate counts.
