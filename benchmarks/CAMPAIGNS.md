# Running the benchmark suite

## First run

On Linux x86-64, start at the top of the compiler checkout with the [SDK build tools](../README.md#build-the-complete-v110-sdk), procfs, GNU timeout, taskset, Go, loopback networking and at least two physical cores. No Clyth packages need to be downloaded.

```sh
./build.sh
./benchmark.sh smoke
```

This command measures Vector growth, HTTP/1.1 and HTTP/2 for four seconds each after warmup. It verifies positive operation counts in all three application records. The summary counts the separate historical series, which can be zero for a rehearsal. Look for three immutable runs and the verification line. The output path is printed under `.build/bench-smoke/`. Rehearsals leave `benchmarks/results/latest.json` unchanged.

To replay the publication checks on a rehearsal, paste the absolute output directory printed by the command in place of `/path/to/run.XXXXXXXX`. The test reads the recorded measurements and rebuilds the report in a temporary directory. No timed workloads run.

```sh
CLYTH_BENCH_RESULTS=/path/to/run.XXXXXXXX python3 -B -m unittest discover -s tests/benchmarks
```

For a full campaign, omit the environment variable. The historical v1.0.0 provenance test requires the archived raw runs. It is skipped when none are present. A partial historical set or a missing report for those inputs fails the check. The [documentation site](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html) has the historical comparisons.

The harness selects **one** complete SDK in order of preference. An explicit absolute `CLYTH_BENCH_SDK` wins, then `dist/clyth-1.1.0`, then the SDK containing `clythc` on PATH. To test a downloaded portable SDK instead, check its SHA-256 against the release manifest, extract it and export `CLYTH_BENCH_SDK` pointing at the directory containing `bin/`.

## Eight-language comparison

Install the [comparison dependencies](#dependencies) and use at least eight available physical cores for the default four-worker sweep with four load generators. The following commands use the published four- and twelve-second efficiency windows. Preparation can fetch dependencies for the comparison frameworks. Use the same ID, SDK directory and options when resuming.

```sh
set -eu
id="v1-1-0-$(date -u +%Y%m%dT%H%M%SZ)"
echo "$id"
./benchmark.sh plan --id "$id" --efficiency-seconds 4,12
./benchmark.sh prepare --fetch --require-all --id "$id" --efficiency-seconds 4,12
./benchmark.sh run --id "$id" --efficiency-seconds 4,12
```

The command prints a timestamped campaign ID, builds applications, validates their outputs, measures installed implementations and publishes under `benchmarks/results/`. For a memorable resume ID use `./benchmark.sh run --id my-run`. A fresh ID measures the build phases as well. Close competing CPU-intensive applications before timing.

## Comparing two releases

The example requests both windows. Omitting the duration option from all three commands selects only 12 seconds. Use a fresh ID. A timed invocation still has a 20-minute limit. If it runs out of time, repeat the exact run command to resume. Match both the duration and the load generator before comparing HTTP rates. The archived v1.0.0 four-second HTTP runs used an older client whose heap size varied with the requested duration. Keep those observations separate from measurements with the current client.

### HTTP latency storage

For sustained HTTP/1.1 and HTTP/2 tests, each stream counts latencies in a private histogram. When a second ends, the stream merges its counts into a shared report and reuses the same counters. There is no shared lock on ordinary per-request updates. The report starts with 901 rows regardless of the requested duration. That covers all published tests through 15 minutes, including requests still in flight at the deadline. Longer custom runs add another block only if needed. The client builds the JSON report after timing stops.

Check `settings.load_sha256` in the application results. At the same connection and stream counts, the histogram storage stays fixed across the published windows. The six-trial concurrent comparisons use individual latency samples instead. Run the allocation, rollover and count checks from the checkout root with Go and its race detector installed.

```sh
go test -race benchmarks/harness/http/load.go benchmarks/harness/http/load_test.go
```

## Extended endurance suite

Use the same SDK and dependencies as above. The endurance suite works offline after preparation. It has a separate time budget and output directory. The first command prints the exact order without launching any workloads.

```sh
long_id="v1-1-0-long-$(date -u +%Y%m%dT%H%M%SZ)"
./benchmark.sh endurance --plan --id "$long_id"
./benchmark.sh endurance --id "$long_id"
```

Each of eight languages runs one continuous process per workload, with three untimed warmup seconds. A seeded shuffle changes the order between workloads. The 32 measurements take four hours plus builds, warmups and shutdown. Use `--smoke` with a different ID for a four-second rehearsal. Smoke records are excluded from release reporting.

| Workload | Time per language | One operation |
|---|---:|---|
| HTTP/1.1 | 15 minutes | One validated 13-byte plaintext response over an existing TCP connection |
| Vector | 5 minutes | Grow an empty vector, check all 16,384 integers and release the batch |
| Map | 5 minutes | Insert 16,384 integer pairs, verify all values by key and release the batch |
| Set | 5 minutes | Insert 16,384 integers, verify all memberships and release the batch |

The server uses one process on one logical CPU. Eight persistent loopback connections have one outstanding request each. The client uses four different physical cores. The application checks the status, protocol, body and connection count. The adapters are Clyth HTTP, C H2O, C++ Beast, Rust Hyper, Go net/http, Java Netty, C# Kestrel and Node.js HTTP. The four C# endurance workloads use .NET 11 RC3 tiered JIT. The shorter comparison covers additional frameworks, HTTP/2 and .NET Native AOT.

Collections use the same single CPU. Each starts empty with default growth. The key at index i is `(i * 40503 + seed) & 16383`. The seed starts at 173 and advances after every batch. Map values are `i + 1`. Go uses a map with empty struct values for Set. Cleanup follows the runtime’s ordinary behavior without forcing GC. Rates include validation, instrumentation and normal reclamation during the interval. A per-second histogram supplies latency estimates. A single continuous run describes this machine and period, not variation between independent runs.

Use `--server-cpu 0 --client-cpus 8,10,12,13` only on a host with this topology. The default chooses disjoint physical cores and records the CPU masks, Linux hybrid PMU classification where available and tool versions. Keep the machine otherwise idle.

Each completed window is stored with a hash under `benchmarks/results/endurance/<ID>/`. Repeat the command with the same ID to verify and reuse those windows. An interrupted window restarts from the beginning. Only a complete, validated set produces `summary.json`. The shorter campaign and its `latest.json` are independent.

## What runs

| Group | Measurement |
|---|---|
| Idiomatic collections and scalars | Fifteen cases at 16,384 elements. Six interleaved fresh-process blocks, four warmup and 32 timed iterations. Startup for managed JITs is measured once per block on the first case. A JIT timing plateau requires four stable windows, sufficient elapsed time and agreement in every block. Otherwise the result remains a warm-kernel observation. |
| Matched native implementations | Native collection phases, lookup mixes, managed and large records, and scalar kernels; all six orderings of the managed controls. |
| Matched H2O | Plaintext one-connection HTTP/2 comparison against both the C inline and separately labeled C file handler. |
| Concurrent HTTP | Each supported framework/protocol at one and four workers. Eight persistent connections, one stream per HTTP/1.1 connection or eight per HTTP/2 connection. Synchronous TCP controls use one connection per worker. Six shuffled blocks, 250 ms warmup and 500 ms measurement per trial. |
| Runtime efficiency | One 12-second observation by default following three seconds of warmup for each collection implementation and eligible HTTP framework/protocol. The timer includes complete Vector lifecycles and natural reclamation. Time series record CPU, RSS and GC where available. |

The eight languages are Clyth, C, C++, Rust, Go, Java, C# and JavaScript. .NET JIT and Native AOT have separate records. Data structures, handler semantics, failure counts, listener topology, manifests and settings accompany each result. Each HTTP replica and its runtime threads share one physical core; the load generator uses a disjoint fixed set. The benchmark checks response content and connection reuse. To select specific physical cores, pass `--server-cpus 0,2,4,6 --client-cpus 8,10,12,13` on the qualification machine.

A short window cannot establish long-term heap retention, GC behavior across infrequent full collections or steady-state saturation. A zero event count applies only to the observed interval. The short HTTP trials measure a fixed offered concurrency. Extreme tails are sample-size dependent. Use the historical long-run observations where that distinction matters. Statistical intervals in the schema use independent blocks. Unsupported operations or missing toolchains appear in the availability records.

## Dependencies

Alongside the SDK tools, install GCC and G++, Boost.Beast headers, Rust with Cargo, Go 1.24+, Node.js, JDK 17+ with Maven, and the .NET 11 SDK with ASP.NET Core, Clang and zlib development headers for Native AOT. Make sure their commands are on PATH. Allow access to the Maven, Cargo, Go and NuGet repositories during preparation. Check `--require-all` before reporting a complete comparison. Install the language toolchains and offline dependencies before timing. Linux procfs, `taskset`, GNU `timeout`, loopback networking, CMake, Ninja, Make and Perl are required for the native comparisons. The harness checks the selected SDK version, bootstrap receipt and frontend hash. HTTP applications use the bundled `clyth-http` module. The adapters change only the import lines. Check the printed SDK path and compiler hash before comparing runs. The manifest records the bundled HTTP and native dependency inputs. .NET Native AOT needs the local native toolchain and runtime pack. Java requires a JDK and the pinned Maven dependencies. Optional Fedora 44 preparation for Boost headers and Cargo is documented in `harness/http/fedora-tools.sh`. Dependency downloads are separate from timed execution:

```sh
./benchmark.sh prepare --fetch --require-all --id "$id" --efficiency-seconds 4,12
```

Preparation builds the C H2O comparison from its pinned source. The timed command checks the prepared binaries and uses the offline caches. A dependency failure must remain visible in the catalog; a previously built native server is insufficient evidence of a successful rebuild.

## Interruption, limits and publication

The top-level command supervises the full process group, including build tools and listeners. Measurement and normal publication have a 1,136-second deadline; the remainder is reserved for publishing committed observations if time expires. A final OS-level deadline caps the entire invocation below 1,200 seconds. A time-limited run returns status 124 and its groups retain their completion status.

```sh
./benchmark.sh publish --id my-run
./benchmark.sh run --id my-run
```

Publication reads receipts and checkpointed samples without executing benchmark programs. Raw streams are verified against their SHA-256, immutable campaign manifests record completed, partial and incomplete groups, and the existing website schema preserves historical measurements. The status index is at `benchmarks/results/campaigns/<ID>/index.json`. Complete chart-ready output remains in `latest.json`, `summary.csv`, `history/` and `applications/`. Repeating the run checks input and executable identities before resuming. Use a fresh ID after changing a toolchain, source, or measurement setting.

### Charts for a single release campaign

Start with `campaigns/<ID>/charts.json`. Each group links to its own immutable history records and, where applicable, its application index. The `efficiency_cells` list includes the original metrics, configuration, observation count and time-series path. Resolve paths against the results directory. For an existing publication, produce the same index without rebuilding or timing anything:

```sh
python3 -B benchmarks/harness/campaign_charts.py --results benchmarks/results --campaign v1-final-r6 > campaign-charts.json
```

- For an operation chart, select qualified records from that campaign, matching workload, phase, size, units and comparison group. A fresh process's first timed kernel excludes launch. Scheduled warm measurements and verified timing plateaus have distinct phase IDs.
- For HTTP charts, separate protocol, worker count, connection count, streams and listener model. The synchronous POSIX and Rust TCP controls use distinct implementation IDs from Beast and Hyper. Use the campaign's server catalog in `evidence` to label build failures; use the application index for protocol support. Leave unavailable cells empty. Global historical charts and the 32-connection summary can contain other campaigns.
- Runtime-efficiency cells are descriptive. Four seconds gives one independent observation per configuration and falls below the 16-second minimum for the timing-stability test. Plot per-second samples as a time series. Preserve missing counters and percentiles as unavailable.
- Keep deliberately poor custom hashes visible as a separate workload. The grouped-key insertion test reserves capacity before timing, inserts distinct keys with sixteen keys per hash and verifies their values after timing.

In the revision 6 run, the HTTP/1.1 comparison required persistent connections. The Clyth H2O adapter speaks HTTP/2. The separate HTTP framework's HTTP/1.1 listener serves one request per connection and closes it. Neither supplied a comparable HTTP/1.1 measurement.

#### Findings for `v1-final-r6`

All 23 scheduled groups completed on the measured host. Five optional HTTP implementations had no timing: Beast lacked the Boost headers, Hyper lacked Cargo, Fiber's pinned module was absent from the offline cache, and both Netty and Spring lacked Maven. The Java collection lane and the C++, Rust and Go controls still ran. The original Beast and Fiber receipts retained the failed command; inspecting the include paths and module cache and repeating dependency checks identified the missing inputs. On the Fedora 44 host, the pinned Boost/Cargo helper is `bash benchmarks/harness/http/fedora-tools.sh`. With Maven on PATH, use `./benchmark.sh prepare --fetch --id http-deps` to populate the language dependency caches before a future run. Use a fresh campaign ID for new measurements after changing dependencies.

The four-second groups contain nine Vector lifecycle observations, five HTTP/1.1 observations and six HTTP/2 observations. Each configuration ran once. The six-block operation measurements below are medians at 16,384 elements, in ns per operation (lower is faster).

| Operation and phase | Clyth (ns/op) | C++ (ns/op) | Rust (ns/op) |
|---|---:|---:|---:|
| Vector growth, first timed kernel in a fresh process | 5.779 | 1.967 | 1.001 |
| Vector growth, warmed kernel | 0.178 | 0.523 | 0.468 |
| Reserved Map insertion, sixteen keys per hash, warmed kernel | 967.874 | 28.896 | 426.392 |

The custom record hash returns integers from 0 through 1,023. Clyth chooses the starting table group from the high hash bits, so every key starts in group zero and insertion has to probe beyond it as the table fills. The timed case includes key insertion and excludes reservation and post-insertion validation. The measurements establish the size of the gap for this hash distribution; they do not isolate time attributable to each probe or to owning the record key.

For a diagnostic subset, use `--case vector.growth --languages clyth,cpp,rust` or `--tracks concurrent --implementations java-netty,kestrel`. The default measures the entire suite. See the [workload guide](https://mali5820k.github.io/clyth-docs/docs/benchmarking.html#workloads) for timing boundaries and units.

## Timing verification on the i5-13600K

The initial bounded run (`bounded-v1`) completed through publication in 517.83 seconds with all eight languages. Its server catalog records three missing framework dependencies. After preparing those dependencies, `bounded-all-frameworks` built all nine collection/runtime entries and all 13 server entries, including fresh H2O applications and native controls. It completed all 252 concurrent HTTP trials without request failures. The operator stopped that verification at 522.24 seconds during the HTTP runtime-efficiency group. Its partial publication is separate from the completed first run. The final all-framework suite has no measured time through exit yet.

The 20-minute limit is enforced independently of those measurements. The supervisor retires the timed process group at 18:56 and limits recovery publication to the remaining allowance. GNU timeout sends TERM at 19:57 and escalates to KILL after two seconds. The deadline tests use short-lived stand-ins, including a child that ignores TERM.

## Reproducing framework preparation on Fedora 44

On a machine with the language SDKs installed, check that a JDK (including `javac`), Maven, Cargo, the Boost headers and a C++20 compiler are available. For system packages, the Fedora command is `sudo dnf install boost-devel cargo maven java-25-openjdk-devel gcc-c++`. The project-local Fedora helper above is an alternative for Cargo and Boost. On the qualification host the builds used Boost 1.90.0, Cargo/Rust 1.99.1, Maven 3.9.11 and JDK 25. The package manifests pin Hyper 1.6 and Tokio 1.44.2, Fiber 2.52.9, Netty 4.1.118.Final and Spring Boot 3.4.3.

From the checkout where timing will take place:

```sh
./benchmark.sh prepare --fetch --require-all
./benchmark.sh run
```

Preparation populates Cargo and Go module caches under `.build/http-portfolio/deps/` and the Maven repository under `.build/bench-platform/maven/`. Keep these caches in the same checkout. On an already prepared host, omit `--fetch` to verify an offline build. The timed command chooses a new ID and rebuilds against those caches. Supply an existing ID only to resume that exact campaign. Preparation and protocol checks produce no definitive timing results.

The Clyth HTTP/1.1 persistent listener and the HTTP/2 H2O adapter both use the SDK’s `clyth-http` module. The harness checks connection reuse and response content before accepting either. Native Boost.Beast and Fiber support HTTP/1.1 in these adapters. Their HTTP/2 cells remain unavailable.

## Export completed measurements to the documentation site

Run this in the compiler checkout. Set `--export-dir` to the root of a local `clyth-docs` checkout. Set `CAMPAIGN_ID` and `ENDURANCE_ID` to the IDs printed by your completed runs. The command can publish either set of results independently.

```bash
./benchmark.sh export --id "$CAMPAIGN_ID" \
    --endurance-id "$ENDURANCE_ID" \
    --export-dir ../clyth-docs
```

The exporter runs the site's importers and static build in a temporary copy. It updates the generated pages and benchmark data only after validation. An incomplete run cannot replace published results. Open `index.html` locally and review the changes with `git -C ../clyth-docs diff --stat`. Nothing is pushed. You can also supply `--export-dir` when running the campaign so that a successful run performs the export.
