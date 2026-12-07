# Running the benchmark suite

From the checkout root on the prepared Linux machine, run:

```sh
./benchmark.sh
```

The command prints a timestamped campaign ID, builds applications, validates their outputs, measures installed implementations and publishes under `benchmarks/results/`. For a memorable resume ID use `./benchmark.sh run --id my-run`. A fresh ID measures the build phases as well. Close competing CPU-intensive applications before timing.

## What runs

| Group | Measurement |
|---|---|
| Idiomatic collections and scalars | Fifteen cases at 16,384 elements. Six interleaved fresh-process blocks, four warmup and 32 timed iterations. Startup for managed JITs is measured once per block on the first case. A JIT timing plateau requires four stable windows, sufficient elapsed time and agreement in every block. Otherwise the result remains a warm-kernel observation. |
| Matched native implementations | Native collection phases, lookup mixes, managed and large records, and scalar kernels; all six orderings of the managed controls. |
| Matched H2O | Plaintext one-connection HTTP/2 comparison against both the C inline and separately labeled C file handler. |
| Concurrent HTTP | Each supported framework/protocol at one and four workers. Eight persistent connections, one stream per HTTP/1.1 connection or eight per HTTP/2 connection. Synchronous TCP controls use one connection per worker. Six shuffled blocks, 250 ms warmup and 500 ms measurement per trial. |
| Runtime efficiency | One four-second observation following three seconds of warmup for each collection implementation and eligible HTTP framework/protocol. The timer includes complete Vector lifecycles and natural reclamation. Time series record CPU, RSS and GC where available. |

The eight languages are Clyth, C, C++, Rust, Go, Java, C# and JavaScript. .NET JIT and Native AOT have separate records. Data structures, handler semantics, failure counts, listener topology, manifests and settings accompany each result. Each HTTP replica and its runtime threads share one physical core; the load generator uses a disjoint fixed set. The benchmark checks response content and connection reuse. To select specific physical cores, pass `--server-cpus 0,2,4,6 --client-cpus 8,10,12,13` on the qualification machine.

A four-second window cannot establish long-term heap retention, GC behavior across infrequent full collections or steady-state saturation. A zero event count applies only to the observed interval. The short HTTP trials measure a fixed offered concurrency. Extreme tails are sample-size dependent. Use the historical long-run observations where that distinction matters. Statistical intervals in the schema use independent blocks. Unsupported operations or missing toolchains appear in the availability records.

## Dependencies

Install the language toolchains and offline dependencies before timing. Linux procfs, `taskset`, GNU `timeout`, loopback networking, CMake, Ninja, Make and Perl are required for the native comparisons. The selected `dist/clythc` is verified before use. .NET Native AOT needs the local native toolchain and runtime pack. Java requires a JDK and the pinned Maven dependencies. Optional Fedora 44 preparation for Boost headers and Cargo is documented in `harness/http/fedora-tools.sh`. Dependency downloads are separate from timed execution:

```sh
./benchmark.sh prepare --fetch --id prepared-dependencies
./benchmark.sh plan
```

The actual run uses the offline caches, invokes the compilers and builds H2O from the pinned sources in its campaign tree. A dependency failure must remain visible in the catalog; a previously built native server is insufficient evidence of a successful rebuild.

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

| Operation and phase | Clyth | C++ | Rust |
|---|---:|---:|---:|
| Vector growth, first timed kernel in a fresh process | 5.779 | 1.967 | 1.001 |
| Vector growth, warmed kernel | 0.178 | 0.523 | 0.468 |
| Reserved Map insertion, sixteen keys per hash, warmed kernel | 967.874 | 28.896 | 426.392 |

The custom record hash returns integers from 0 through 1,023. Clyth chooses the starting table group from the high hash bits, so every key starts in group zero and insertion has to probe beyond it as the table fills. The timed case includes key insertion and excludes reservation and post-insertion validation. The measurements establish the size of the gap for this hash distribution; they do not isolate time attributable to each probe or to owning the record key.

For a diagnostic subset, use `--case vector.growth --languages clyth,cpp,rust` or `--tracks concurrent --implementations java-netty,kestrel`. The default measures the entire suite. The original November 28 campaign has its own [recovery report and comparison tables](results/campaigns/v1-final/SUMMARY.md).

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

The Clyth HTTP/1.1 lane uses the public `web@0.1.1` persistent listener. The separate Clyth HTTP/2 lane uses the native H2O adapter. The harness checks connection reuse and response content before accepting either. Native Boost.Beast and Fiber support HTTP/1.1 in these adapters. Their HTTP/2 cells remain unavailable.
