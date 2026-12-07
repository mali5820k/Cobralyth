# V1.0.0 release verification

The [V1.0.0 release handoff](V1_READINESS.md) records the current production SDK. The earlier qualification and performance records below retain their original release identities.

The public SDK is pinned by the [constant-address and bounded-read qualification](v1-constant-choices.json). It retains the [literal-row release](v1-literal-rows.json) as a recovery point. The [paired measurements and code generation evidence](../../benchmarks/results/experiments/boost-path-2026-11-28/README.md) document the choice. Its Stage 2 and Stage 3 frontends and LLVM match byte for byte. It retains the preceding [licensing package](v1-licensing.json), production CC tables, and native objects. [Targeted search and table measurements](../../benchmarks/results/experiments/literal-group-2026-11-28/README.md). The preceding package reproduced the [fundamentals performance release](v1-fundamentals.json) byte for byte. It reproduced the sealed source-only package and passed the [targeted performance and correctness gates](../../benchmarks/V1-NATIVE-ALGORITHMS.md). The earlier language SDK remains available for recovery.

The [qualified V1 language release](v1-language-qualification.json) preceded the current [production selection](../../compiler/production-release.txt). Its two clean, source-only builds reproduce their respective complete SDKs. The preceding allocator release remains available for recovery. In the allocator release, the canonical LLVM matched its preceding Vector release. Both generations of that compiler emitted frontend `bec0916f9489…`. [Clean source-only reproduction](allocator-source-only.json) · [Allocator qualification](allocator.json) · [Raw bootstrap](allocator-bootstrap.json.gz) · [Allocator performance and memory](../../benchmarks/results/releases/allocator-qualification/README.md)

The historical dense-append release preceded the independently qualified [Vector lifecycle lowering](vector-lifecycle.json). The ordinary bootstrap reproduced identical Stage 2 and Stage 3 LLVM (`0a255026f075…`) and executables (`bf0ef1969ada…`). The growth regression checks values observed through a view after every append, then injects failure at each of three reallocations. The publication retains the preceding compiler and its measurements. [Qualification receipt](vector-append.json) · [Full bootstrap commands and results](vector-append-bootstrap.json.gz) · [Comparative benchmarks](../../benchmarks/SUMMARY.md)

### Preceding qualified release

The earlier sealed 291-file checkout reproduced its qualified compiler payload. [Release label lineage](v1-labels.json) records the updated launcher banner and historical package identity. The same frontend hash ties that release to the existing small-record register-return ABI, inline copy proofs, managed Map publication, native cleanup and H2O performance qualification. The unsuccessful Map placement experiments were excluded. [Source-only receipt](source-only.json) · [Performance qualification](performance-baseline.json) · [Experimental comparisons and selection decision](map-experiment-disposition.json)

| Check | Result and evidence |
|---|---|
| Go seed → Stage 1 → Stage 2 → Stage 3 | The seed emitted Stage 1. Stage 1 and Stage 2 public drivers built the next generation. Stage 2 and Stage 3 matched byte for byte. LLVM SHA-256 starts with `1afd058c6afe`, native frontend with `fee7c15c8e33`. [Generation inputs, flags and hashes](production-generations.json) |
| Production conformance | Stage 3 passed 99 native execution cases and 38 expected rejections. The driver also checked modules, native ABI and injected allocation failures including 30 managed Map descriptor failures. [Exact production commands](production-commands.json.gz) |
| Development selection | The separate int32 routine build also converged byte for byte. Its frontend SHA-256 starts with `944c6b5b8bde`. The root production selection remained pinned. [Development generations](development-generations.json) · [Commands](development-commands.json.gz) |
| Rebuilt HTTP/2 apps | The public compiler reproduced the qualified Clyth server hash `4af03a12ca28…`. Both C controls were rebuilt from pinned sources. [Executable and LLVM hashes](rebuilt-h2-binaries.json) · [Native provenance](rebuilt-h2-provenance.json) · [Build commands](rebuilt-h2-commands.json) |
| Protocol and cleanup | Wire checks passed for all three servers. The separate Clyth native allocation audit reached zero live allocations on both runs. [Wire receipt](rebuilt-h2-wire.json) · [Allocation deltas](rebuilt-h2-allocations.json) · [Shutdown audit](rebuilt-h2-heap.txt) |

~~~sh
./build_bootstrapped_binary.sh --verify-source-only
./build_bootstrapped_binary.sh
./build_bootstrapped_binary.sh --development
python3 -B scripts/verify-release.py --development
python3 -B tests/benchmarks/test_publication.py
~~~

Detailed production benchmark runs, including samples and statistical uncertainty, are in [the persistent performance record](../../benchmarks/results/latest.json). The [benchmark guide](../../benchmarks/README.md) gives the reproduction commands and workload boundaries.

## Release preparation

Both SDKs provide the native JSON application, multiargument and owned-result Clythroutines, typed exception propagation, general iteration and compiler-backed editor diagnostics. The production SDK retains pinned musl and mimalloc. [Feature coverage](../../compiler/CONFORMANCE.md) · [Executable requirements](requirements/README.md) · [Preceding development receipt](v1-development-readiness.json)

From the repository root, use the release-specific compiler for candidate checks.

```sh
./build_bootstrapped_binary.sh --development
./build_bootstrapped_binary.sh --verify-development-source-only
cli="$PWD/dist/releases/$(cat compiler/development/release.txt)/bin/clythc"
out="$PWD/.build/release-check"
mkdir -p "$out/tmp"
export TMPDIR="$out/tmp" GOCACHE="$out/go-cache"
python3 -B scripts/verify-release.py --development
python3 -B tests/release/check-v1-lifecycles.py "$cli" "$out/cleanup" --language-gates
python3 -B tests/release/compare-routines.py "$cli" "$out/pthread"
python3 -B tests/release/check-signals.py "$cli" "$out/signals"
./scripts/test-lsp.sh
python3 -B tests/release/check-editor.py "$out/editor" --compiler "$cli" --language-gates
CLYTH_LSP_DIST="$out/editor-packages" ./scripts/package-lsp.sh
"$cli" build benchmarks/clyth/json/native.clyth -o "$out/json"
cc -O2 -Iecosystem/upstream/yyjson/src ecosystem/tests/yyjson_oracle.c ecosystem/upstream/yyjson/src/yyjson.c -o "$out/oracle"
python3 -B ecosystem/tests/json_differential.py --native "$out/json" --native-arg check --native-arg 1 --oracle "$out/oracle" --out "$out/differential.json"
```

Use `PREFIX="$HOME/.local" ./install.sh` to install the selected production SDK. The release benchmark entrypoint is `./benchmark.sh`. Each campaign publishes a content-addressed record. The documentation website and official benchmark measurements have their own release schedule.

The grouped Map and Set release preserves the previous fixed-search compiler as its recovery predecessor. Its sealed SDK reproduced the four measured table executables byte for byte. [Production qualification](v1-grouped-tables.json) · [Source-only bootstrap](v1-grouped-tables-source-only.json) · [Comparisons and known trade-offs](../../benchmarks/results/experiments/table-selection-2026-11-28/README.md)
