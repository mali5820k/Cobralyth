# Amendment 1 native ownership cutover

The development CLI compiles the published DMA example through replacement Kite and links it to the audited C test provider. It also compiles and runs two modules from the canonical compiler. The complete canonical compiler still stops at frontend ownership admission.

## Recovery and reproduction

Run the following from the Cobralyth project root. Use fresh lane names on subsequent runs.

```sh
W=.build/kite-rewrite/amendment1-native
python3 -B scripts/compiler/release_build.py --compiler .build/kite-rewrite/compiler-16/program --lane "$W/recovered-host" --jobs 4 --cpus 2,4,6,8 --timeout 600
python3 -B compiler/clyth/bootstrap-v1/tests/native-contract/check.py "$W/recovered-host" "$W/recovered-tests"
env TMPDIR="$PWD/$W/tmp" CLYTH_OG_AUDIT=1 "$W/recovered-host/program" --core-ir-self-test
python3 -B scripts/compiler/release_build.py --compiler "$W/recovered-host/program" --lane "$W/canonical-replay" --kite-runtime .build/kite-rewrite/memory-runtime-19/libkite_memory.a --jobs 4 --cpus 2,4,6,8 --timeout 180
```

The validated binary is `production-cutover/program`. Its SHA-256 is `a72e8fe1e203748bce1b0e6560029e895399c4818485fb534acdcab69f4d9974`. The recovery compiler `.build/kite-rewrite/compiler-16/program` built it in 115.18 seconds with Zig 0.16.0, -O2, -g0 and four jobs. `production-cutover/receipt.json` records the build inputs, commands, link and exit. All 1,378 individual input hashes can be checked against that receipt's source_inputs map. The controlled source-input digest is `d355842d4c95cfd4221a4cc4f6d453776e28653353f295a85b3ea7918dfbe3f0`.

`source-checkpoint.tar.gz` contains the compiler source, command entry point and focused fixtures. The archive digest, additions and changed files are listed in `source-checkpoint.json`. The before-state is `inputs/compiler-before.tar.gz`. `inputs/amendment.json` identifies the official package and the two byte-matched local specification files. `protected-final.check` confirms the original recovery references.

## Implemented boundary

- The lexer classifies the reserved identifier family in the canonical token module. The parser admits intrinsic_OnFree as a direct compiler operation. The semantic loader authenticates built-in syntax trees against the embedded source.
- The operator can authorize a specific source with --trusted-adapter or attest named C acquire/release symbols with repeated --native-owner-pair options. The source file cannot grant itself authority. The currently supported pair describes a nullable fresh result, an exact consuming non-throwing release, no retention and conservative access to foreign state. See the focused fixture README.
- The constructor checker in internal/compiler/semantic/native_contracts.clyth identifies the native allocation, its typed observations, registration, conditional explicit release and fallible setup. Unknown foreign calls and unproved shapes receive diagnostics. Normalization captures the fresh handle before fallible work. The old destination is retained until replacement commits.
- Kite records the pair in the module and verifies it on calls, including after specialization. Its verifier checks the allocation origin, matching release, non-null control flow and release state before emission. The executable calls the native release directly. The provider checks address identity, release family and outstanding handles.
- Trusted managed-field adapters use ordinary aggregate layout and cleanup. The native allocation audit covers a string nested inside a record on the normal and exceptional paths. General mixtures of managed descendants and owned native fields in one wrapper still need a complete verified field plan.
- Ordinary functions compiled from the embedded prelude receive the same native-access restrictions when selected. Importing a scalar wrapper that reaches an uncontracted pointer ABI cannot acquire authority through its location.
- The production lexer now consumes the actual value-returning keyword/operator classifier. The shared value-buffer source no longer imports the raw text-copy helpers. The native test program imports each actual compiler module.

## Validation

- `conformance/results.json` records 47/47 passing checks, executable commands, hashes where applicable, and compiler shutdown audits. The original DMA spelling, two distinct release families with identical pointer signatures, null acquisition, moves, replacement, failure before registration, explicit release, and invalid views were exercised. `conformance/managed-fields.ll` and `conformance/audit-execute.log` show the generated cleanup and three allocations balanced by three frees. The finalizer in the C provider also checks that every test handle was released.
- `core-self-test.status` is zero. `core-self-test.log` contains the shutdown audit. The source-level portion now checks ordinary views, transfer and use-after-destruction, and separately rejects ordinary raw-pointer APIs. Internal SSA tests include forged native calls with a missing contract identity or hidden write effects.
- Fresh output trees reproduced the LLVM and native binaries byte for byte for the exact DMA example, compiler token classifier and compiler value buffer. The six comparisons and their commands are in `repeat/results.json`.
- The unmodified historical 39-case comparison is in `../value-cutover/amendment1-compatibility/results.json`. It records 32 passes. Three previous successes use raw-pointer APIs in ordinary code. Four prior negative cases now fail earlier with the trust-boundary diagnostic. All seven still have their original expectations and raw logs. Of the 17 passing native cases, nine matched the earlier audit LLVM byte for byte. The other eight were compiled from the current IR and passed their native allocation checks. This comparison does not establish compiler generation convergence.

## Canonical admission

`canonical-at-checkpoint/command.txt` names the exact executable that attempted the public self-rebuild. It exited 2 in 4.27 seconds at semantic analysis with peak RSS of 515,708 KiB. Shutdown had zero live entities, live regions and dynamic guards. The replay stopped before compiler LLVM emission, linking or generation comparison. H2O was not rebuilt or timed.

`canonical-frontier.json` records the first raw-pointer declaration diagnostic per affected path. There were 190 paths, 171 in Kite. The first reported declaration was end_build_analysis_views(AnalysisResult* result) in internal/compiler/driver/build.clyth. The grouped diagnostics describe declarations. They do not establish that all 190 have distinct root causes.

A concrete blocker for migration to ordinary value containers is in `compiler-buffer/replay.clyth`. This uses the actual ValueBuffer implementation. The initial append, repeated growth, truncation and publication can be compiled in separate lifetimes, as shown by the passing compiler-buffer gate. Combining an earlier append with subsequent loop growth and final publication fails laec.allocation-generation. Replay that fixture through the current public compiler and require a distinct allocation generation and exactly-once release for each replaced backing on both the normal and throwing paths. A second reproduction of missing descriptor presence is archived in `migrated-index/source-reproducer.tar.gz`. The active snapshot index implementation was restored after that experiment. These failures are retained without an ownership exemption for the compiler.

Further migration requires verified interprocedural value and container contracts, mixed managed/native field initialization and cleanup, and conversion of the compiler and remaining built-in raw-pointer APIs. The published Clyth compiler and H2O baselines remain the recovery and performance references.
