# Native OG generated-code sanitizer validation

Run after `validate_language.py` has built the source-frozen compiler fixtures:

```
python og/scripts/asan_native.py --suite /path/to/language-results \
  --work /tmp/og-asan --zig /path/to/pinned/zig
```

The script takes original `unit-N.ll` files from each recorded fixture build,
renames `main`, adds LLVM's `sanitize_address` function attribute, and compiles
through Zig 0.16.0's GNU-target backend at O0 with explicit
`-fsanitize=address`. It verifies emitted ASAN access-check symbols with `nm`;
the attribute alone does not cause Zig to run the instrumentation pass. Generated OG and exception runtime C
are independently compiled with the system C compiler's ASAN+UBSan. A C harness
calls the actual Clyth fixture main 10,000 times, preserving its native/exception
cleanup and catch control flow.

Compiler9: all ten fixtures passed, 100,000 calls total. The stronger native
pending-argument exception fixture passed another 10,000 calls. All eleven
runs mechanically verified generated LLVM ASAN instrumentation. Cases include direct
native allocation/borrow, indexed replacement and destruction, skipped and
executed short-circuit allocation, unique return consumption/discard/null/two
results/two arguments, exception while a result is pending, and exception after local binding.
Results record hashes of the original generated LLVM inputs.

This is memory-safety validation, not a benchmark or production build setting.
LeakSanitizer is unavailable and disabled. Native allocation/free balance is
measured separately by `og/scripts/validate_native_allocations.py`; these ASAN
results do not independently establish leak freedom. Large generated files,
binaries and raw logs remain outside the source checkpoint.

Compiler12 NativeString: literal, runtime-owned echo, and owned-result exception
fixtures each passed 10,000 repeated calls with generated LLVM ASAN symbols
verified. Inputs cover small/large runtime-owned backing, empty strings and
embedded NUL. The exception fixture combines a Core-native string producer with
an AST caller that holds/mutates the returned string and explicitly raises;
this validates the mixed cleanup boundary, not pure-Core explicit-raise lowering.

Final runtime recertification: `results-compiler12-strings-fixed.json` is the
matching final-runtime receipt for all three string fixtures (30,000 calls).
It records both LLVM and compiled native-runtime SHA-256 values; OG runtime
begins `3e4c7711`. The earlier string receipt predates the rejected dirty-queue
runtime experiment and is historical, not the final runtime certification.
