# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Render the selected V1.0.0 release from published, content-addressed histories."""
import json
from pathlib import Path
from common import BENCH, RESULTS, encode


def render(results, catalog, histories, write):
    selected=json.loads(catalog.read_text())
    by_id={h['run']:h for h in histories}
    sources=selected['sources']
    docs={}
    links={}
    for name,identity in sources.items():
        h=by_id[identity]
        if h['qualification']!='qualified':
            raise ValueError('unqualified baseline input: '+identity)
        links[name]=h['file']
        docs[name]=json.loads((results/h['file']).read_text())
    release=selected['release']
    cases=docs['idiomatic']['records']
    clyth={r['release'] for r in cases if r['language']=='clyth'}
    if clyth!={release}:raise ValueError('release identity differs from measured Clyth lane')
    names=['clyth-stdlib','c-stdlib','cpp-stdlib','rust-stdlib','go-stdlib','java-stdlib','dotnet-tiered-jit','dotnet-native-aot','javascript-stdlib']
    lines=['# Clyth V1.0.0 performance baseline','',
        'The public compiler is `'+release+'`. The release passed byte-identical Stage 2 and Stage 3 LLVM and executable checks. The measurements use the 13th Gen Intel Core i5-13600K host recorded in the raw runs.','',
        '## Collection and scalar results','',
        'Median ns/op at 16,384 elements or queries, with seven shuffled blocks on CPU 2. Each block contributes one median after twelve in-process warmups. These warm measurements cover all nine implementations. The separate confirmation identifies which managed-runtime cells reached a timing plateau. A dash indicates an unavailable equivalent operation. The machine-readable results include both sizes, spread, paired comparisons and median confidence intervals. [Full matrix]('+links['idiomatic']+')','',
        '| Workload | Clyth | C | C++ | Rust | Go | Java | .NET JIT | .NET AOT | Node |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for case in sorted({r['workload'] for r in cases if r['size']==16384}):
        values={r['implementation']:r['statistics']['median'] for r in cases if r['workload']==case and r['size']==16384 and r['phase']=='warm-kernel'}
        lines.append('| '+case+' | '+' | '.join(f'{values[k]:.2f}' if k in values else '—' for k in names)+' |')
    lines+=['','The allocated independent array copy includes mutation, validation and destruction. The preallocated copy times only the bulk move. GC-driven reclamation cannot supply the deterministic release boundary. The fixed-needle search permits constant specialization. The counted search uses runtime binary input. Hash tables keep their native hashing and layouts. Rust and Clyth lack an equivalent public interior linked-list cursor. Go and JavaScript lack the required custom hash hook. The current Clyth scalar profile cannot run the binary64 recurrence.','',
            '## Managed runtime phases','',
            'Cold startup includes fresh process launch, input parsing and exit, with warm OS caches. The first kernel and the following warmup invocations have distinct records. The independent JIT confirmation checks four final windows, including a holdout. Their medians must agree within 5% with at least 50 ms of timed work, in every block. This verifies observed timing stability. Compiler tier transitions were not instrumented. [Confirmation]('+links['jit_confirmation']+')','']
    raw=next(r for r in json.loads((results/'latest.json').read_text())['availability'] if r['run']==sources['jit_confirmation'])
    for name,lang in [('OpenJDK','java'),('.NET 11 RC3 JIT','csharp'),('Node/V8','javascript')]:
        checks=[r for r in raw['timing_plateaus'] if r['language']==lang]
        start=next(r for r in cases if r['language']==lang and r['phase']=='fresh-process')
        lines.append(f"- {name} measured {start['statistics']['median']/1e6:.2f} ms median fresh startup. {sum(r['verified'] for r in checks)} of {len(checks)} workload/size cells passed independent confirmation.")
    lines+=['','## Production selection','',
            'CC remains the default for Vector, doubly linked List, Map and Set. M*LIB DICT improved managed insertion and OA improved large scalar insertion, but their lookup, erase or independent-copy costs offset those gains on the measured applications. The experimental STC and M*LIB Vector growth policies did not displace the production implementation. Fixed arrays use Kite native lowering. [SDK comparisons, allocations and self-builds](experimental-providers/SDK-COMPARISON.md) · [Matched release suite]('+links['native_campaign']+')','',
            'At 65,536 elements, the STC and M*LIB native singly linked controls appended in about 11.6 ns/element, versus 16.3 for the public doubly linked Clyth List. The alternatives carry one link per node and do not provide the production list’s bidirectional layout. Both list sizes include prepend, append, forward traversal, independent clone/check/drop and teardown. [List measurements]('+links['linked_lists']+')','',
            'Ordinary public string copies and slices use activation-local counted storage for eligible short results. The long and escaping paths retain the owning ABI. On the mixed corpus, the confirmed owning slice measured 3.25 ns/op versus 11.13 previously and 4.12 for native STC. Timed allocation calls fell from 160,941 to 6,971 over 198,656 owning slices. The identifier-family application fell from 4.67 to 4.02 ms, with its complete output verified. The experiment and final SDK have identical compiler frontend and native object hashes. The final release adds output-path collision protection in the launcher. [Initial comparison]('+links['string_primary']+') · [Independent confirmation]('+links['string_confirmation']+')','',
            'A separate hardware-counter run measured 190.14 retired instructions per owning slice in the previous SDK, 82.52 in the qualified implementation and 96.56 in native STC. In the 65,536-element list append, both native singly linked controls requested 16 bytes per element and public Clyth requested 20. Each made one allocation per element. The diagnostic receipt includes process peak RSS samples and per-phase allocation and PMU counts. [Diagnostic measurements](raw/evidence/8f2c92f48e496198b178e8d5848abcc534b9070aa9707b89a9770230d8c0d3f5.json)','',
            'The independent Kite alias correction emits conservative byte alignment and leaves disjoint-type metadata off raw accesses. The optimized mixed tag/byte/unaligned-word test passed. Reinstating the false disjoint annotation changed its native exit status from 0 to 1. The public slice fixture passed each of 181 injected failures with zero live allocations. The legacy JSON application still fails module and syntax admission and has no timing.','',
            '## HTTP/2 plaintext','',
            'Eighteen interleaved blocks used one connection, 16 outstanding streams, 4,096 warmup requests and 65,536 measured requests per block on server/client CPUs 2 and 6. The file handler has a different response path. The two Clyth release lanes produced the same server executable. [Wire validations, hashes and samples]('+links['http2']+')','',
            '| Server | req/s | p99 µs | server CPU ns/request |','|---|---:|---:|---:|']
    import gzip
    h=json.loads(gzip.decompress((results/'raw'/(sources['http2']+'.json.gz')).read_bytes()))['report']
    for lane,v in h['summary'].items():
        lines.append(f"| {lane} | {v['requests_per_second']['median']:,.0f} | {v['p99_us']['median']:.2f} | {v['server_cpu_ns_per_request']['median']:.0f} |")
    lines+=['','## HTTP/1.1 plaintext','',
            'A persistent sequential client checks every 13-byte response. These rates include client limitations and belong to a separate comparison from multiplexed H2O. Spring/Tomcat’s keep-alive request limit was disabled to preserve the connection for the complete trial. [Server start, warmup, timing, latency and RSS]('+links['http1']+')','',
            '| Implementation | req/s | p99 µs | peak RSS KiB |','|---|---:|---:|---:|']
    records=docs['http1']['records']
    for impl in sorted({r['implementation'] for r in records}):
        v={r['operation']:r['statistics']['median'] for r in records if r['implementation']==impl and r['phase']=='warm-server'}
        lines.append(f"| {impl} | {v['requests_per_second']:,.0f} | {v['p99_us']:.2f} | {v['peak_rss_kib']:,.0f} |")
    lines+=['','The Java services use Netty and Spring Boot as separate implementations. Both .NET HTTP lanes execute the same Kestrel handler. The .NET SDK and runtime are release candidates. Native AOT is recorded separately throughout.','',
            '## Bootstrap and reproduction','',
            'In the qualification bootstrap, Stage 1 emission plus linking took 4.40 s after the Go seed was built. The Stage 2 and Stage 3 public build commands took 4.82 s and 2.97 s respectively. These are individual wall times with different cache histories. The release receipt preserves each command, source hash and generation hash. See the [benchmark README](../README.md) for reproduction and [release selection](releases/v1.0.0.json) for the immutable input IDs.','']
    exported=dict(selected,histories=links)
    name='releases/v1.0.0.json'
    write(results/name,encode(exported),True)
    write(results/'V1.0.0.md','\n'.join(lines).encode())
    return name
