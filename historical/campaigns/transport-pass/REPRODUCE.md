# Reproduce the compile-time transport checks

Use Zig0.16.0 and the normal verified recovery compiler to build
compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth with MECC/Core ON, O2, LTO OFF,
and-j4. Keep all experimental ownership selectors unset for production.
Run the new compiler's --core-ir-self-test first.

Run transport-pass/scripts/validate.py with --compiler, --zig and --work paths.
Optionally pass --baseline to compare the preceding compiler's codegen. All
runtime decisions in the certified consuming functions must have zero direct
custody/estate calls and no clyth_static_* symbols. Negative and mixed cases
check that MECC is preserved. JSON/CSV results are under transport-pass/results.

For sanitizer validation, keep a build of tests/closed_generation.clyth using
CLYTH_KEEP_TEMP=1. Pass that printed build directory to scripts/asan_validate.py
with --build, --zig and --work. It recompiles generated LLVM with ASAN under a
GNU validation target and loops work()10000 times. Production settings do not
change. Pass its work directory as --support to scripts/asan_exception.py, plus
--ir pointing at the validator's exception_fault-after.ll, --zig and --work.
That test deliberately forces an otherwise non-null guard to fail after capture,
before field clear, then requires the typed catch to succeed without ASAN errors.

For exact convergence, first build the CURRENT candidate. Pass that compiler to
deferred-finish/scripts/convergence.py. Comparing code emitted by an old optimizer
against code emitted by a new optimizer is a bootstrap warmup, not a fixed-point
test. The gate compares all88 units and stripped executables using the candidate.

The old checked experiment requires CLYTH_STATIC_OWNERSHIP_DEBUG=1 and its audit
type/field selectors. static-experiment/scripts/focused.py enables this explicitly.
The debug C runtime is unchanged. No runtime ownership table is linked in normal
production. No H2-specific compiler rule, public type/layout or ABI was added.

H2 currently fails global generation closure. Do not interpret the historical
checked-table27 ->3 adoption result as a production result or run a table-free
performance claim from it. This pass deliberately did not benchmark H2.
