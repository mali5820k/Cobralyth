# HTTP applications and sustained runtime efficiency

The historical sequential HTTP/1.1 client and the single-connection H2O benchmark have their own immutable records. The concurrent portfolio uses a validating Go 1.26 client. Each connection has its own transport, is primed before warmup, and persists into the timed phase. The client verifies protocol, status 200 and the exact 13 bytes of `Hello, World!` on every GET /. Extra dials, response errors, and replacement connections invalidate a trial. Closed-loop latency includes scheduling, queuing, transmission and response consumption. An open-loop arrival process would give different overload latency.

## Implementations

| Stable ID | Application and runtime | HTTP/1.1 | Plaintext HTTP/2 prior knowledge |
|---|---|---|---|
| clyth-h2o | Clyth v1.1.0 SDK, clyth-http HTTP/2 listener, Zig 0.16.0 | Separate HTTP/1.1 adapter | Yes |
| clyth-web-http1 | Clyth v1.1.0 SDK, clyth-http, app router and epoll listener | Yes | Dedicated persistent HTTP/1.1 adapter |
| c-h2o | H2O 2.3.0-DEV, upstream 8c95f0682c3ff573c8ab6451ed3587b82eb15a4d, inline handler, Zig/musl | Yes | Yes |
| cpp-beast | Boost 1.90.0 Beast and Asio coroutines, GCC 16.2.1, C++20 -O2 | Yes | Beast HTTP/1 parser only |
| rust-hyper | Hyper 1.6.0, hyper-util 0.1.11, Tokio 1.44.2, rustc 1.99.1, release opt-level 2 | Yes | Yes |
| go-net-http | Go 1.26.10 standard net/http | Yes | Yes |
| go-fiber | Fiber v2.52.9, fasthttp v1.51.0, Go 1.26.10 | Yes | fasthttp adapter serves HTTP/1.1 |
| java-netty | Netty 4.1.118.Final NIO, OpenJDK 25.0.5 | Yes | Yes, native HTTP/2 frame codec and multiplexer |
| java-spring | Spring Boot 3.4.3, embedded Tomcat 10.1.36, OpenJDK 25.0.5 | Yes | Yes |
| kestrel | ASP.NET Core Kestrel 11.0.0-rc.3.26522.148, .NET 11 RC3 tiered JIT | Yes | Yes |
| kestrel-native-aot | Same Kestrel handler, SDK 11.0.100-rc.3.26522.148, Fedora x64 Native AOT | Yes | Yes |
| node-http | Node 22.22.2, node:http and node:http2, nghttp2 1.68.1 | Yes | Yes |
| cpp-posix | Synchronous POSIX TCP control, GCC 16.2.1 | One active connection per replica | Unsupported |
| rust-tcp | Synchronous std::net TCP control, rustc 1.99.1 | One active connection per replica | Unsupported |

The raw build manifests carry exact commands, source and executable hashes and the dependency lockfiles or Maven JAR digests. Netty and Spring have separate implementation IDs. The H2O application serves inline bytes. Historical file-handler runs have their own group.

## Concurrent measurements

One-worker trials pin the server to logical CPU 0. Four-worker trials use four independently launched instances, pinned individually to 0, 2, 4 and 6. Connections are assigned round-robin to their ports. This measures horizontal worker scaling without adding a proxy or changing the frozen Clyth listener. It does not measure sharing a listener, heap or GC between four threads. With one connection only one worker receives requests even in the four-worker deployment. Auxiliary threads inherit the same CPU mask as their worker. The monitor samples the actual masks of all live threads. CPU 0/2/4/6 correspond to physical cores 0/1/2/3. Client CPUs 8/10/12/13 use physical cores 4/5/6/7 on the same socket. The raw host record includes sibling masks.

The December 27 v1.1.0 release campaign fixes eight connections, warms up for 250 ms and measures for 500 ms in each of six blocks. This track keeps individual latency samples. See the [campaign guide](CAMPAIGNS.md#http-latency-storage) for the separate sustained client.

The standalone sweep uses 1, 8, 32 and 128 persistent connections. HTTP/1.1 maintains one outstanding request per connection. HTTP/2 permits eight concurrent streams per connection. Startup measures process launch to listener readiness. Each measurement follows connection priming and 0.5 s warmup. Six shuffled blocks measure one second per configuration plus in-flight completion. Per-request percentiles use nearest rank. Peak aggregate RSS is the largest simultaneously sampled sum. Per-process kernel high-water marks are retained separately. Summed RSS can count shared pages in multiple processes. Client CPU/request is available to diagnose driver saturation. Flat throughput alone cannot distinguish a saturated client from a saturated server.

## Sustained efficiency

Collection applications repeatedly allocate an empty growable sequence, append 16,384 int32 values, verify every value against a changing permutation, and exit its scope. One operation is a complete sequence lifecycle. C uses pinned CC, C++ std::vector, Rust Vec, Clyth Vector, Go slices, Java ArrayList<Integer>, C# List<int>, and Node ordinary arrays. Java boxing and native growth policies are part of the observations. The external clock includes natural GC and native cleanup. Process exit status, CPU through exit, RSS, startup and three warmup seconds have separate records.

The sustained HTTP series uses one server CPU, eight connections, and three warmup seconds. Each supported HTTP/1.1 adapter serves one request per connection at a time. HTTP/2 uses eight streams per connection with cleartext prior knowledge. The release campaign runs 11 configurations for HTTP/1.1 and nine for HTTP/2. The synchronous TCP controls cannot accept eight simultaneous persistent connections. Each duration uses a fresh process. One-second bins contain completed operations, latency histograms and RSS/CPU observations. Throughput per MiB uses median resident memory. GC is never explicitly requested. HTTP retains one second of idle RSS after the validated clients disconnect. Native allocator probes run separately and disclose instrumentation cost.

Go records cumulative allocation, free, pause, heap and GC CPU counters. Java records total thread allocations and heap, plus GC pauses and reported event CPU from unified logging. Node records V8 observed GC events, durations, heap and allocation between observed collections. .NET uses runtime allocation, generation, heap and cumulative pause counters under JIT and AOT. Generation counts overlap. The overall .NET event count uses generation 0's inclusive count. Total GC CPU is unavailable where the runtime cannot attribute it. Native heap activity has separate scope and units. The website uses exported summaries. Raw per-second histograms remain in the local results directory. Each sustained application/duration is one independent run. Window dispersion does not give a confidence interval for repeatability across runs.

## Reproduction

Use the qualified public compiler, the pinned H2O build from the benchmark README, a JDK, Maven and its offline cache, the indicated Rust and Go toolchains, Boost headers, and the .NET 11 Native AOT packs. The optional Fedora helper checks package SHA-256 digests and extracts Cargo and Boost inside the workspace. Release measurements and allocator diagnostics should run sequentially on an otherwise idle host.

    bash benchmarks/harness/http/fedora-tools.sh
    python3 -B benchmarks/harness/prepare_java.py --help
    python3 -B benchmarks/harness/http_prepare.py --fetch --maven /path/to/mvn
    python3 -B benchmarks/harness/lifecycle_build.py
    python3 -B benchmarks/harness/http_portfolio.py
    python3 -B benchmarks/harness/runtime_efficiency.py --track collection --durations 30,60,300 --name sustained-collections
    python3 -B benchmarks/harness/runtime_efficiency.py --track http --durations 30,60,300 --name sustained-http
    python3 -B benchmarks/harness/allocator_probe.py
    python3 -B benchmarks/harness/publish.py
    python3 -B tests/benchmarks/test_publication.py

The portable entry point is generated file `results/latest.json`. Application records have a protocol, implementation, worker topology, concurrency and phase. Its application_portfolio index links compact per-run summaries and independently downloadable compressed time series. See also the [bounded code generation and production packaging audit](CODEGEN-AUDIT.md).

## Reading the efficiency data

The generated application index `results/applications/index.json` identifies the immutable source run for each summary. A sustained run's `index.json` links a compressed timeline for each implementation and duration. Its sibling `lifetimes.json` reports total CPU from process launch through observed exit, divided by all completed operations, including warmup and HTTP connection priming. This is a different denominator from the measurement-period CPU/request. HTTP servers are explicitly stopped after the client drains and the idle RSS reading. Exit status and any signal escalation are recorded. An operating system reclaiming a terminated process is distinct from a type destructor running.

One-second timeline values are observations within one execution. The final four windows check throughput and p99 stability. Warmup and plateau status do not establish an optimizer tier. Measurement-period collection CPU includes teardown. HTTP has both measured-window CPU and full-process CPU. Native allocation-call diagnostics include direct calls even when the allocator reuses storage. Requested bytes are not resident memory or additional bytes obtained from the operating system. Managed allocation and pause metrics likewise follow the named runtime interface. Go reports its runtime GC CPU-class estimate, which can overestimate actual CPU. Compare that field only with other Go CPU-class counters. Java reports CPU for logged events at a coarser resolution. V8's bytes between collections exclude incomplete intervals. Missing metrics are explicit. CPU seconds spent on GC cannot in general be inferred from elapsed pause time.

Each request completes only after protocol, status and every response byte are validated. The tail latency reported here is closed-loop response latency under the stated connection limits. It does not measure externally queued arrivals during overload. Managed-runtime observers are active in the sustained efficiency track; the separate six-block throughput sweep uses clean servers.

RSS is reported in KiB in the JSON. HTTP sampled peak is simultaneous across active workers. Linux `wait4` lifetime high-water is a separate field and can include the fork/exec launcher footprint. Use sampled server RSS to interpret the resident footprint of very small executables. Collector event time, process CPU and elapsed time have separate units and scopes. The native C H2O reference is a frozen stripped static executable with no malloc hooks; only its timing and process memory are available here.

For chart axes, collection windows carry their observed endpoint in `unix_ms` and elapsed nanoseconds. HTTP windows carry the second offset from the start of the measured phase. A trailing HTTP bin counts requests already in flight at the deadline, so its count is retained without treating that partial bin as another second of throughput. GC samples retain their own observation timestamps. Per-second histogram percentiles require at least ten expected observations in the reported extreme tail.
