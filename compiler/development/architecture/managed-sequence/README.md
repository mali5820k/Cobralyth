# Archived managed-sequence investigation

These files reproduce a pre-v1.1.0 compiler investigation against its original checkpoint. The historical syntax below is rejected by the current compiler. Use the [v1.1.0 examples](../examples/returned-views/) for current code.

This experiment implements a generic growable collection as an ordinary Clyth record with a private owned field. The compiler checks two statements against the method bodies. A `backing_from this.entries` result borrows the field or one of its live elements. An `adopts item into this.entries` method moves the supplied object into the field once insertion succeeds. A failing insertion leaves a named source with its caller. These rules apply to other records with the same operations.

The implementation uses the SDK’s existing growable storage for the private field. Its addresses, size, capacity, checked access and growth still use compiler/runtime primitives. The default SDK continues to ship its qualified Vector implementation.

## Build and run

From the Cobralyth source root, use an existing, converged rev2 architecture checkout containing `selfhost/` and `selfhost-generation-3/`. Choose new output directories for each run.

```bash
python3 -B compiler/development/architecture/managed-sequence/build.py \
  --checkpoint "$REV2_ARCHITECTURE_CHECKPOINT" --out "$PWD/.build/sequence-experiment"
SDK="$PWD/.build/sequence-experiment/selfhost-generation-3"
"$SDK/bin/clythc" --version
python3 -B compiler/development/architecture/managed-sequence/compare.py \
  --sdk "$SDK" --work "$PWD/.build/sequence-timing"
```

The first command verifies the starting compiler and source receipt, applies the experimental overlay to a copy, reproduces the experimental compiler twice, and exercises normal `build-module` and `build` commands. See `selfhost-generations.json` for the resulting SHA-256 values and `qualification/checks.json` alongside the individual command logs. The release compiler stays independently selectable.

A minimal client can import the separately compiled `sequence` module.

```clyth
import sequence
struct Sample { int32 number; }

int32 main() {
    Sequence<Sample> samples = new Sequence<Sample>();
    Sample item = new Sample();
    item.number = 12;
    view<Sample> original = item;
    samples.push(item);
    view<Sample> stored = samples.at(0);
    stored.number = 45;
    if (original.number != 45) { return 1; }
    samples.clear();
    return samples.size();
}
```

For this example, compile the module and the client separately.

```bash
"$SDK/bin/clythc" build-module compiler/development/architecture/managed-sequence/sequence.clyth \
  --name sequence -o "$PWD/.build/sequence.cmod"
"$SDK/bin/clythc" build main.clyth --module "sequence=$PWD/.build/sequence.cmod" -o "$PWD/.build/sample"
"$PWD/.build/sample"
```

## Scope and evidence

* Growing an owned record field preserves the identities of existing elements. A view obtained before a successful insertion remains usable through either the original object’s alias or the new collection. The former owner cannot be reused after a successful move.
* Clearing an owned field expires its element views, including views into an element's nested owned fields. The collection descriptor itself stays live. Clearing a different collection preserves the first one’s views. The compiler currently proves this on a lexical receiver with structurally non-reentrant cleanup. Methods that forward destructive calls need a separate verified effect. User-defined destructors remain unsupported for that destructive call.
* The `Rows` fixture checks independent deep copying of a record that itself contains an owned vector, indexing through a separately compiled helper, iteration, access control, and object identity during repeated growth. Its indexed writer edits a field on the existing object. Replacing an entire indexed object would require separate transfer and backing-invalidation guarantees.
* A generic-token scanner adapted from `compiler/selfhost/specialize.clyth` reads owned token records through a separately compiled library. Tests check nested angle brackets, a mutation that changes which bracket closes the argument, an unterminated input, and a stale read after clear. Only the token table type and its projection change.
* The three borrow spellings, failed growth, empty and negative indices, a violating effect declaration, inaccessible private storage, and local-borrow escape all have independent expected results. A test-only allocator checks failure rollback and leak-free cleanup. Source, commands and state changes remain visible in the qualification directory.
* The timing command builds the same Position initialization/read/checksum workload twice. It times the normal storage, bounds and cleanup code with counters disabled, checks the expected checksum in every round, and saves optimized LLVM, assembly, raw samples and medians. These timings characterize a microbenchmark on the test machine.

The original Clyth compiler and the experimental changes retain their source-level MIT notices. No third-party container implementation is incorporated by this experiment.
