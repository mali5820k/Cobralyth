# Order-preserving compact Map copies

This private experiment extends the [verified compact-clone study](../clone-locality/README.md). The scope is independent copies of large integer-key Maps whose value is a compiler-certified, fieldwise-copyable record with an owned string. The public SDK and compiler-owned library stay at the qualified release.

## Implementation

- [storage.in](storage.in) certifies a reversible affine integer domain across all resident keys. The first sample only proposes a domain. A complete check controls publication. The original grouped control bytes and slot order survive cloning. Dense physical reads compute their address directly. Enumerations read a logical-slot-to-ordinal directory in the unused portion of the payload allocation. Neither normal Maps nor eligible clones maintain insertion order.
- [columns.py](columns.py) packs the value descriptors together. Separate marks record the source logical slots, distinguish holes, and prevent partially constructed children from being destroyed twice. The pre-existing two blocks suffice.
- [candidate.py](candidate.py) builds the private SDKs, including a trusted 64-bit rotate lowered to LLVM funnel shift. The leaf replacement variants use the already validated row address when replacing a managed value.
- [copy-layout.clyth](copy-layout.clyth) and [scoped.py](scoped.py) implement the scoped alternative. A trusted type can supply an equivalent private copy recipe and mark concrete methods that accept its layout. Kite admits a direct local copy only when every later lexical use of its destination resolves to an opted-in method. Aliasing the Map, moving or returning it, passing it to a function, arbitrary insertion, rehashing, and callback reduction all select the ordinary recipe. Removing or extracting an element preserves the placement of surviving values. An unknown use rejects the optimization across the entire local activation. Both recipes perform independent construction. The use check selects performance policy and confers no lifetime or native-access privileges.
- [history.clyth](history.clyth) compares independently populated controls after each structural edit. [selection.clyth](selection.clyth) exercises admission and rollback. [scope-gate.py](scope-gate.py) checks the emitted copy calls. [transition.clyth](transition.clyth) measures exactly one previously absent insertion after a clone plus a separate batch of following insertions.

[ordinary-layout.clyth](ordinary-layout.clyth) independently selects a trusted method variant for an ordinary-layout receiver after checking every use of the local. A mutable alias, an unknown call, or a whole-owner transfer disables that dispatch. The public method remains available on all uncertain paths. The final SDK scopes the layout annotations to eligible type families, and the existing forwarding-method analysis skips the trusted, zero-instruction contracts for scalar and void results. Managed results retain their independent-copy call boundary. A subsequent inlining hint can still apply to the method. No public method, container provider option, or allocator setting is added.

## Reproduction

Use Python 3.12+, the pinned production SDK (including Zig/musl/mimalloc), GCC, GNU time, and binutils. CPU 2 must be available for the recorded affinity. The preceding study provides the pinned Boost and native-control headers. Build from the repository root. Set a fresh output directory for new receipts.

```bash
set -eu
old=experimental/clone-locality
d=experimental/ordered-clone
out=.build/clone-locality/replay-ordered
mkdir -p "$out"
python3 -B "$old/dependencies.py"
python3 -B "$old/candidates.py" --recorded-inputs direct partitioned
lanes=(ordered ordered-leaf column column-leaf column-shared column-scoped column-scoped-outline column-scoped-project column-scoped-dispatch column-scoped-inline column-scoped-native column-scoped-values)
python3 -B "$d/candidate.py" "${lanes[@]}"
python3 -B "$old/compare.py" prepare production partitioned std "${lanes[@]}"
python3 -B "$old/legacy.py" prepare production partitioned std "${lanes[@]}"
python3 -B "$old/scalar.py" prepare production std boost-flat "${lanes[@]}"
python3 -B "$d/gates.py" "$out" "${lanes[@]}"
python3 -B "$d/scope-gate.py" "$out/scope.json"
python3 -B "$d/measure.py" prepare --out "$out"
python3 -B "$d/measure.py" measure --out "$out"
python3 -B "$d/measure.py" confirm --out "$out"
python3 -B "$d/scoped-panel.py" --out "$out"
python3 -B "$d/finish.py" --out "$out/values" --lanes column-scoped-values
python3 -B "$d/application.py" column-scoped-values "$out/values/identifier.json"
python3 -B "$d/scope-gate.py" "$out/values/scope.json" column-scoped-values
python3 -B "$d/dispatch-check.py" column-scoped-values "$out/values/dispatch-check.json"
python3 -B "$d/admission.py" column-scoped-values "$out/values/admission.json"
python3 -B "$d/diagnostics.py" --out "$out/values" --lanes production column-scoped-values
python3 -B "$d/measure.py" report --out "$out/values"
python3 -B "$d/diagnostics.py" --out "$out"
python3 -B "$d/measure.py" report --out "$out"
python3 -B scripts/verify-release.py --development
```

The scalar controls also require the pinned key files prepared by the preceding storage-projection study. The PMU diagnostic records availability and running time. The memory diagnostic covers complete native program lifetimes. The targeted panels use the preserved native control, fixed keys, independent seeds and interleaved orders. Their timings exclude diagnostic instrumentation.

## Implementation provenance

The CC-derived row ownership/publication contract comes from Jackson L. Allan's Convenient Containers, MIT, revision `2d62942eb2369b5387e0c4f2aa06f052004d16e0`. Group-of-15 control metadata, overflow bits, logical slots and anti-drift erasure come from the existing Boost.Unordered port under BSL-1.0, credited to Joaquin M Lopez Munoz, Christian Mazakas and Braden Ganetsky. The scalar hash and its prior attribution carry through the existing production library. The reversible ordinal, enumeration directory, staging marks, in-place restoration, scoped copy-site selection and LLVM lowering are original Clyth work, MIT. Other native hash-table providers from the prior study are research references. No additional upstream implementation was incorporated here. Revisions, upstream URLs, copyright notices and complete license texts are recorded in [ExternalLicenses.json](../../ExternalLicenses.json) and the [upstream study manifest](../clone-locality/PROVENANCE.md).

Recover the final private SDK directly from its measured sources with the following command. The destination must be a new project-local build directory. The command verifies the public launcher, archive, source units, rebuilt frontend and platform object by SHA-256.

```bash
python3 -B experimental/ordered-clone/checkpoint.py \
  --out benchmarks/results/experiments/ordered-clone-2026-11-29/values \
  --restore column-scoped-values .build/ordered-clone-sdk
```
