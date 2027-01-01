# Clyth performance record

The [native algorithm qualification](V1-NATIVE-ALGORITHMS.md) records the four focused comparisons and the change from benchmark-local heapsort to the library integer sort.

From the compiler checkout run `./build.sh` then `./benchmark.sh smoke` for a Clyth-only rehearsal. The maintained unattended entrypoint is `./benchmark.sh`. [Campaign preparation, selection, resumption and publication](CAMPAIGNS.md)

The [benchmark guide](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html#workloads) describes the release workloads and displays the two most recent campaigns. The [release dataset](https://mali5820k.github.io/clyth-docs/assets/benchmarks/releases.json) identifies each measured application, compiler or runtime, host and workload. The [endurance dataset](https://mali5820k.github.io/clyth-docs/assets/benchmarks/endurance.json) covers sustained HTTP/1.1 and collection workloads.

Running a campaign generates `results/latest.json`, `results/summary.csv` and chart data locally. The source archive includes the runners and schema. Download the datasets above for existing measurements.

Run the following commands from the repository root on Linux. Use the [extracted Linux SDK and preparation commands](CAMPAIGNS.md). The [four-hour endurance suite](CAMPAIGNS.md#extended-endurance-suite) covers eight languages, a persistent web service and three collection lifecycles. Private builds, logs and caches go under `.build/`. Select CPUs in the process affinity mask and leave the machine idle during timings.

## Collections and release kernels

~~~sh
# Build, validate checksums and measure all available language implementations.
python3 -B benchmarks/harness/run.py --sizes 1024 16384 --samples 7 --warmups 12 --iterations 128 --seed 173 --cpu 2 --steady-window 32 --jit-startup
# Use the raw path printed by run.py for a fresh confirmation.
python3 -B benchmarks/harness/verify_steady.py benchmarks/results/raw/b9d9c1cd1b1fdca38d92d329769e111d4e888145df95991cef1afe7e4f41d0e0.json.gz

# Select one operation or category. A build-only command is available separately.
python3 -B benchmarks/harness/run.py --languages clyth,c,cpp --case map.replace --sizes 16384
python3 -B benchmarks/harness/build.py --languages java,csharp,javascript

# Use a fresh output path for the matched Clyth and C campaign.
python3 -B benchmarks/harness/native_suite.py --output .build/native-suite --pairs 24
python3 -B benchmarks/harness/import_campaign.py .build/native-suite
~~~

The **matched native track** builds Clyth standard-library containers and pinned C controls. It retains 56 collection phases, six lookup cases, 14 managed-record cases, seven additional large-table cases and four release kernels. Cases distinguish growth, element access, independent copies, mutation, hit/miss lookup, iteration, removal and cleanup. One release kernel measures cached file I/O without a native comparator. Results identify the C control used, including inline records versus allocated records. CC and RapidHash revisions are pinned under `third-party/`. [Matched workloads](harness/matched/README.md)

The **idiomatic track** includes separate independent-copy, preallocated-copy, fixed-needle and runtime-counted-search cases at two sizes. Each language directory contains its executable application source. Inputs, timed boundaries, checksums and intentionally unsupported combinations are in [the operation catalog](configs/idiomatic.json). This track compares developer-facing collection choices. For example, fixed-array sorting permits different sorting algorithms. A Java boxed list or a JavaScript object node has a different representation from an inline C value.

| Language | Implementation and availability on the recorded host |
|---|---|
| Clyth | Qualified public compiler and native standard library. Indexed List has no exposed stable interior cursor. The production frontend rejects the binary64 recurrence. |
| C | CC containers with RapidHash where applicable, native arrays and counted byte operations |
| C++ | C++20 standard fixed arrays, vectors, lists, unordered collections and strings |
| Rust | Stable collections, fixed arrays and strings supplied in source. The qualified host has rustc 1.99.1 with LLVM 22.1.8. Stable LinkedList has no interior edit cursor for the known-node case. |
| Go | Arrays, slices, container/list, built-in maps and strings. Built-in maps have no injectable key hash. |
| Java | OpenJDK arrays, ArrayList, LinkedList, HashMap, HashSet and strings. A JDK compiler module suffices when the javac executable is absent. |
| C# | .NET 11 RC3 release build. Tiered JIT and Native AOT compile the same C# application and have separate implementation IDs. |
| JavaScript | Node.js arrays, typed arrays, Map, Set and explicit linked nodes. Map has no injectable key hash. |

The forced-collision case controls the hash equivalence classes of distinct keys. The known-node case excludes locating the cursor from timing. Unavailable operations carry reasons. Each idiomatic trial runs a fresh process, times the kernel internally and checks a result against the harness oracle. The first invocation captures cold kernel behavior. The warm series uses the median of measured iterations within a block. Process startup is outside both. Fresh launch, in-process warmup, post-warmup observations and verified timing plateaus have distinct phase IDs. The [toolchain manifest](configs/toolchains-v1.json) records the installed Rust and .NET versions. Language order is shuffled with the recorded seed. Absolute ns/op includes the work specified by the case.

All eight languages implement the preallocated-copy and counted-search cases. Rust, C++, C and Clyth also time deterministic reclamation in the owned-copy case. Managed garbage collection has a different reclamation boundary. The owned-copy clock includes destination acquisition, mutation, inspection and destruction. Preallocated copy times only the copy. Fixed-needle search allows full constant specialization. Counted search loads binary input, including embedded NUL, before the clock. The older `array.copy` mixed allocation boundaries and has no cross-language ratio in the current export.

For managed runtimes, `--jit-startup` adds separate fresh-process launch/parse/exit measurements with zero kernel iterations and warm OS caches. `--steady-window 32 --iterations 128` checks the final four windows within each process. A separate timing-plateau series requires all four medians within 5%, at least 50 ms of timed work, and a pass in every block. Warmup iteration times and unsuccessful checks stay in the raw record. Timing alone cannot establish which machine-code tier ran.

## HTTP

For the v1.1.0 release comparison, use the [campaign commands](CAMPAIGNS.md) and [framework configurations](HTTP-APPLICATIONS.md). The sustained trials use eight persistent connections. Compare their rates separately from the single-connection tests below.

### Single-connection controls

The focused HTTP/2 workload uses plaintext prior knowledge, one connection, 16 outstanding streams, a 13-byte response, and separate pinned server and client CPUs. Clyth and native inline C serve the same response. Upstream C's file handler is a separate series. The H2 build requires the bundled SDK and source archives, Python with tar extraction filters, CMake, Ninja, Make and Perl. Wire validation needs libnghttp2 and local loopback access.

~~~sh
python3 -B benchmarks/harness/h2_build.py --native --out .build/h2-release -j 4
python3 -B packages/native/tests/plaintext.py .build/h2-release/clyth-server .build/h2-wire.log
python3 -B benchmarks/harness/h2/benchmark_h2o.py --clyth .build/h2-release/clyth-server --upstream-inline .build/h2-release/c-inline --upstream .build/h2-release/c-file --work .build/h2-timing --pairs 24 --requests 65536 --warmup 4096 --server-cpu 2 --client-cpu 6
python3 -B benchmarks/harness/import_campaign.py --h2 .build/h2-timing/h2o-pair.json --h2-provenance .build/h2-release/provenance.json
~~~

The native build checks archive digests, uses static musl linking and saves its build commands, application and executable hashes. Add `--keep-build` to retain dependency build trees. The H2 driver supports `--throughput-only` after wire validation. Run `--hardware-counters` separately with permission to access PMU events. Its results are diagnostic. The release evidence also includes allocation attribution and balanced shutdown from separately instrumented processes. [Wire, build and cleanup evidence](../tests/release/README.md)

The sequential HTTP/1.1 control uses a single persistent connection, a sequential validating Python client, plaintext and the same 13-byte inline response. Its throughput includes client limitations. The V1.0.0 run measured C++ POSIX, Rust TCP, Go net/http, Node HTTP, Java Netty, Java Spring Boot and two ASP.NET Core/Kestrel builds (tiered JIT and Native AOT). The Java builds use source and target level 17 with the installed JDK 25. The project-local Maven 3.9.9 binary distribution was verified against SHA-512 a555254d6b53d267965a3404ecb14e53c3827c09c3b94b5678835887ab404556bfaf78dcfe03ba76fa2508649dca8531c74bca4d5846513522404d48e8c4ac8b. Dependency preparation requires access to Maven Central once. HTTP timing builds use the offline cache. Supply the installed Maven path to both commands.

~~~sh
python3 -B benchmarks/harness/prepare_java.py --maven /path/to/mvn
python3 -B benchmarks/harness/http1.py --maven /path/to/mvn --samples 7 --requests 4096 --warmup 512 --server-cpu 2 --client-cpu 6
~~~

## Publication and interpretation

~~~sh
python3 -B benchmarks/harness/publish.py
python3 -B tests/benchmarks/test_publication.py
~~~

The [versioned schema](results/schema-v1.json) describes the public index. Raw files under `results/raw/` are gzip-compressed and named for the SHA-256 of their uncompressed contents. Small content-addressed supplements carry additional host, diagnostic and provenance evidence. `results/history/v1/` keeps each run, including exploratory runs. Publication refuses a changed historical record. The newest qualified results for each comparison configuration, release and implementation appear in `latest.json`. Consumers can fetch the index without fetching raw samples. Join stable workload, machine and build IDs to their dictionaries. Compare like units, measurement phases and workload configurations on the same host. Content digests identify source inputs even for a checkout without Git metadata.

Raw samples retain their order, including outliers. The summary reports sample count, median, range, standard deviation, coefficient of variation, IQR and a distribution-free median confidence interval when sample count permits. Paired ratios use the lane divided by its native C control in the same block. A lower ratio favors the lane for latency and a higher one favors it for throughput. Tiny median differences inside the uncertainty of the comparison do not establish a speed lead. The local chart table `results/charts/history.csv` keeps distinct release and toolchain identities for trends.

The historical 24-block single-connection HTTP/2 test measured 417,188 req/s for Clyth, 416,992 for native inline C and 350,157 for the native file handler on its original build. The 262,144-key managed insertion test measured 62.01 ns/op for Clyth and 59.45 ns/op for its inline C control. Publication retains such gaps alongside favorable cases.

The [benchmark summary](SUMMARY.md) compares the language results and investigates four timing differences. Historical campaign inventory in the full repository maps the retired drivers and their unique workloads.

The [concurrent HTTP and sustained efficiency portfolio](HTTP-APPLICATIONS.md) includes framework versions, affinity, protocols, natural GC and native lifecycle measurements, and reproduction commands. The [production packaging audit](CODEGEN-AUDIT.md) verifies the collection dependency boundary.
