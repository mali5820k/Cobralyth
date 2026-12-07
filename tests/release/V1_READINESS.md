# Clyth V1.0.0 release qualification

The production SDK is `clyth-v1.0.0-7433f852809b4f802cd61a070a4b7e9cbff6ed75d391f3a03d2241109e372e47`. The prior qualified `7a151421…` SDK and the separate development SDK remain recoverable. The [release manifest](v1-release.json) pins the frontend, LLVM, runtime, allocator, library and toolchain inputs. The [source-only receipt](v1-release-source-only.json) records a 730-file isolated bootstrap. Stage 2 and Stage 3 emitted identical LLVM and compiler binaries.

## Compiler and developer tools

The CLI and stdio LSP consume the same source ranges, codes, related locations, hints and suggestions. The terminal prints independent diagnostics at the left margin and nests each source excerpt beneath the event it explains. The [owner, borrow and invalidation example](v1-release-evidence/invalidated-view.txt), [typo example](v1-release-evidence/typo.txt) and [multiple-error example](v1-release-evidence/multiple-errors.txt) are captured CLI output. Editor actions disclose semantic changes and must recheck against the current project buffers. Opt-in Kite remarks identify concrete decisions in the compiled source. [Diagnostic reference](../../compiler/DIAGNOSTICS.md)

The public diagnostic gate covered 193 conformance inputs and 12 focused scenarios. Linux stdio tests covered unsaved project buffers, UTF-16 positions, imports, hover, definition, references, signatures, invalidated views, concurrent loans and code actions. Five editor packages reproduced byte for byte. Desktop GUI operation on macOS and Windows was not exercised. The symbol index is partial on incomplete or ambiguous expressions. Independent delimiter errors can be recovered together. Most semantic rejections still require the first error to be corrected before another check.

## Native, package and application validation

| Gate | Evidence |
|---|---|
| Native ownership and failure cleanup | 521 audited executions across 20 paths, including handler boundaries, native worker joins, owned results, scoped loans and JSON failures. [Audit](v1-release-evidence/failure-injection.json) |
| Native JSON | 9,943 strict differential cases against a separate yyjson executable, zero discrepancies. The shipped tree/parser implementation is Clyth code. [Oracle results](v1-release-evidence/json-oracle.json) |
| Core and native interoperability | Sealed link replay and five native executions verified collection implementations. Direct managed allocation uses the qualified mimalloc provider with musl. SIGINT and SIGTERM shutdown checks exited successfully. [Link evidence](v1-release-evidence/native-containers.json) · [Signals](v1-release-evidence/signals.json) |
| Application code generation | Previous and current SDKs emitted byte-identical LLVM and ELF for managed Map cloning, array sorting, value/view behavior, JSON and H2O. New throughput measurements were reserved for the release operator. [Hashes](v1-release-evidence/code-equivalence.json) |
| Redistribution | Repeat installation into a prefix containing spaces, detached and isolated native build, execution and removal passed. H2O's locally built module propagates its notices into the application. [Install receipt](v1-release-evidence/install.json) · [Application attribution](v1-release-evidence/application-notices.json) |
| Documentation | The separate documentation tree includes an undated specification PDF, a source-derived compiler map and checked examples of copying, nested workers and JSON. [Artifacts and example hashes](v1-release-evidence/documentation.json) |
| Benchmark tooling | Deadline and publication checks passed. The published history retained 114 immutable runs and 7,971 result series. [Deadline tests](v1-release-evidence/benchmark-deadline.txt) · [Publication](v1-release-evidence/publication.txt) |

The release archive reproduced byte for byte and installed after extraction with all package symlinks contained inside it. The detached installed compiler built and ran a program successfully. [Archive hash and test](v1-release-evidence/sdk-archive.json)

The active timestamp audit found zero erroneous epoch entries. Preserved historical source, pinned upstreams, frozen translations and sealed SDKs retain their recorded dates. Generated distribution archives deliberately normalize member timestamps. The independent website tree contained zero epoch-dated entries. [Timestamp inventory](v1-release-evidence/timestamps.json)

The [public conformance profile](../../compiler/CONFORMANCE.md) describes conservative branch-dependent ownership and concurrent loan restrictions. Unrestricted foreign callbacks and automatic package distribution fall outside this SDK. Local package archives and ordered multi-file manifests work offline. General TLS/cryptography bindings remain deferred. The native SDK was qualified on x86-64 Linux.

## Reproduce

Run from the compiler checkout. Bootstrap and isolation prerequisites are listed in [the bootstrap guide](../../compiler/BOOTSTRAP.md). SDK packaging also requires GNU tar and zstd.

```sh
./build_bootstrapped_binary.sh
./build_bootstrapped_binary.sh --verify-source-only
python3 -B scripts/verify-release.py --development
python3 -B tests/release/check-diagnostics.py .build/diagnostic-check --compiler dist/clythc
python3 -B tests/release/check-v1-lifecycles.py dist/clythc .build/lifecycle-check --language-gates
./scripts/test-lsp.sh
./scripts/package-lsp.sh
python3 -B tests/release/check-editor.py .build/editor-check --compiler dist/clythc --lsp .build/lsp/bin/linux-x64/clyth-lsp --language-gates
python3 -B tests/release/check-install.py .build/install-check --compiler dist/clythc
python3 -B scripts/audit-licenses.py
python3 -B scripts/audit-timestamps.py
./scripts/package-sdk.sh
./install.sh
./uninstall.sh
```

Run `./benchmark.sh plan` to inspect the schedule. The operator's comprehensive measurement command is `./benchmark.sh run --id v1-final`.
