# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Regenerate the comparison tables from recorded samples without benchmarking."""
import json
import random
from pathlib import Path
from statistics import median
from compare_sdks import PUB, LANES

NAMES = dict(zip(LANES, ("Qualified CC","STC tables","M*LIB DICT","M*LIB OA","CC + inline string","CC + STC Vector","CC + M*LIB Vector","DICT + inline string","OA + inline string")))
NAMES["native-c"]="Native C H2O"
lines=[]

def load(name):
    return json.loads((PUB/name).read_text())

def section(head, description):
    lines.extend(["",f"## {head}","",description,""])

def table(headers,rows):
    lines.append("| "+" | ".join(headers)+" |")
    lines.append("|"+"|".join("---" for _ in headers)+"|")
    for r in rows:
        lines.append("| "+" | ".join(str(v) for v in r)+" |")
    lines.append("")

def num(x):
    return f"{x:,.2f}"

def interval(values):
    rng=random.Random(2918)
    draws=sorted(median(rng.choices(values,k=len(values))) for _ in range(5000))
    return f"{100*(median(values)-1):+.2f}% [{100*(draws[124]-1):+.2f}, {100*(draws[4874]-1):+.2f}]"

def generate():
    lines.clear()
    lines.extend(["# Private SDK performance comparison","",
        "Six experimental SDKs appear alongside the qualified CC distribution and two new combinations. The combinations keep CC Vector growth and add lexical public-string copying to M*LIB DICT or DICT_OA. They cover the managed-insert and scalar-insert winners."])
    lines.extend(["","**Application result.** CC tables with the private public-string lowering reduced wall time on the identifier-family index in both trials. DICT and OA also benefited from short copies relative to their own table-only builds, but both combinations were slower than qualified CC on that application. For frozen H2O, adding the string lowering produced the same server ELF for each table provider."])
    summary=load("9f1de4ae838879f9.json")
    d=summary["medianNsPerOp"]
    section("What an application can use","Selecting a private SDK changes the implementation of ordinary `Map<K,V>`, `Set<T>`, `Vector<T>` or eligible local `string` copies as indicated. The Vector SDKs change the contiguous growth policy. In the string SDKs, the full 24-byte representation, counted view and checked terminated suffix require the explicit experimental types `StcString`, `StcView`, and `StcZView`. Stored fields, escaping strings and module ABIs still use the qualified public representation where required. The qualified distribution uses CC and its production string.")
    providers=["cc","stc","mlib-dict","mlib-oa"]
    columns=["CC","STC","DICT","OA"]
    lanes=[lang+"-"+p for lang in ("clyth","native") for p in providers]
    headers=["Operation",*["Clyth "+s for s in columns],*["Native "+s for s in columns]]
    section("Scalar Map and Set","Median ns/op over 12 measured, interleaved blocks. Native C controls use their pinned libraries, RapidHash, release assertions disabled and identical checksums. The generated input stays within the native OA control's non-sentinel key domain. CPU "+str(summary["cpu"])+". [Raw timings](9f1de4ae838879f9.json)")
    for size in (1024,65536):
        lines.extend([f"**{size:,} integer keys**",""])
        table(headers, [[k.rsplit(".",1)[0],*[num(v[n]) for n in lanes]] for k,v in d.items() if k.endswith("."+str(size))])
    ext=load("managed-vector.json")
    section("Managed records and Vector growth","Median ns/op over nine measured, interleaved blocks on CPU 2. Managed Set keys and Map values contain an independently copied 32-byte counted string with an embedded NUL. Tables are reserved before insertion. Native controls implement the same copy and cleanup boundaries. [Raw samples, binary hashes and whole-process RSS](managed-vector.json)")
    managed=ext["managed.262144"]["rows"]
    def times(rows,lane,op):
        return median(x["ns"]/x["count"] for x in rows if x["op"]==op and x["lane"]==lane and not x["warmup"])
    labels={"insert":"Set insert","copy":"Set copy","mixed":"Set mixed lookup","remove":"Set erase","map_insert":"Map insert","map_copy":"Map copy","map_get_copy":"Map get + independent copy"}
    table(headers,[[label,*[num(times(managed,l,op)) for l in lanes]] for op,label in labels.items()])
    v_lanes=[lang+"-"+p for lang in ("clyth","native") for p in ("cc","stc","mlib")]
    table(["Append count","Clyth CC","Clyth STC","Clyth M*LIB","Native CC","Native STC","Native M*LIB"],[
        [f"{n:,}",*[num(times(ext["vector."+str(n)]["rows"],l,"append")) for l in v_lanes]] for n in (1024,262144)])
    section("Counted strings","Median ns/op, same corpus and observable result across four lanes. The third column of timings compiles the production workload's exact public string source with the private SDK. [Corpus sizes, samples and checksums](9f1de4ae838879f9.json)")
    sl=["clyth-production","clyth-stc","clyth-public-inline","native-stc"]
    table(["Workload","Production","Explicit StcString","Public inline","Native STC"],[[k.split(".")[1],*[num(v[n]) for n in sl]] for k,v in d.items() if k.startswith("strings.")])
    section("Allocation counts","Counts sum calls to malloc, calloc and realloc in separately instrumented operation windows. Reallocation counts as one call. Setup, observations after the timed operation and final container teardown fall outside the window. The raw files separate allocation kinds, free calls and requested bytes. A zero count in an erase phase can coexist with thousands of frees. [Strings and scalar tables](allocations.json) · [Managed rows and Vector](sdk-phase-allocations.json)")
    a=load("allocations.json")
    def count(k):
        return f"{sum(sum(r[1:4]) for r in a[k]['rows']):,}"
    table(["Corpus operation","Production","Explicit StcString","Public inline","Native STC"],[
        [op,*[count(f"string.{i}.{n}") for n in sl]] for i,op in enumerate(("copy","concat","find","slice"),1)])
    table(headers, [[op,*[count(f"table.{i}.{n}") for n in lanes]] for i,op in enumerate(("Map insert","Map replace","Map hit","Map miss","Map erase","Set insert","Set hit","Set erase"),1)])
    lines.extend(["Scalar counts cover 65,536 elements. Managed counts below cover 262,144 elements.",""])
    a2=load("sdk-phase-allocations.json")
    def calls(kind,n,op,l):
        v=a2[f"{kind}.{n}.{op}.{l}"];return f"{v['malloc']+v['calloc']+v['realloc']:,}"
    table(headers,[[label,*[calls("managed",262144,op,l) for l in lanes]] for op,label in labels.items()])
    table(["Vector append count","Clyth CC","Clyth STC","Clyth M*LIB","Native CC","Native STC","Native M*LIB"],[
        [f"{n:,}",*[calls("vector",n,"append",l) for l in v_lanes]] for n in (1024,262144)])
    section("Compiler self-build through process exit","Each lane's private copy of its CLI built its complete compiler source, invoked Zig, linked a native compiler, and exited. The resulting frontend launched Stage 3. Stage 2 and 3 produced identical LLVM and executable hashes in every lane. Timings are separate stage medians, in seconds, from three shuffled blocks following one warmup block. CPU 2, shared warm Zig caches. The string lanes build the compiler including their overlay, so timings include its additional source. [Exact launch commands, frontend identities, source digests and samples](sdk-selfbuild.json)")
    bs=load("sdk-selfbuild.json")["records"]
    table(["SDK","Stage 2 s","Stage 3 s","Stage 3 ELF SHA-256 prefix"],[[NAMES[k],*[f"{median(r['ns'] for r in bs if r['lane']==k and r['stage']==s and not r['warmup'])/1e9:.3f}" for s in (2,3)],next(r["executable"][:12] for r in bs if r["lane"]==k)] for k in LANES])
    ca=load("sdk-compiler-allocations.json")
    lines.extend(["During a separate canonical emission audit the frontend reproduced the same LLVM digest as its clean self-build. Counts cover the compiler and its Clyth platform objects. Zig, the linker, libc internals and the shell are outside this allocator measurement. [Frontend allocation audit](sdk-compiler-allocations.json)",""])
    table(["SDK","Frontend allocation attempts","Peak live bytes","Live at exit"],[[NAMES[n],v["attempts"],f"{v['peakLiveBytes']:,}",v['live']] for n,v in ca.items()])
    app=load("applications.json")["canonical"]
    lines.append("The prior frontend-only benchmark emitted LLVM for the same unmodified input in "+ " versus ".join(f"{median(r['ns'] for r in app['rows'] if r['lane']==k and not r['warmup'])/1e6:.2f} ms ({k})" for k in ("production","private"))+". [Frontend timings and historical JSON build diagnostics](applications.json)")
    section("Frozen H2O","Fifteen interleaved blocks on CPUs 2 (server) and 6 (client). Each measured run served 65,536 requests after 4,096 warmup requests, one plaintext HTTP/2 connection, batches of 16, identical 13-byte response. Every SDK ran the wire check on its own server. Byte-identical server executables share one timing lane. Latencies are medians of trial percentiles. CPU/request includes startup, warmup and shutdown. Relative throughput uses the median within-block ratio against CC and a 95% percentile bootstrap interval across blocks. Repeated use of the same ELF is marked explicitly. [Raw wire, identity, timing and diagnostic records](sdk-h2.json)")
    h=load("sdk-h2.json")["results"]
    hr=[]
    for k,v in h.items():
        measured=v.get("timingLane",k);rows=h[measured]["timings"]
        metrics=[median(r[m] for r in rows) for m in ("requests_per_second","p50_us","p95_us","p99_us","server_cpu_ns_per_request")]
        effect=interval([r["requests_per_second"]/c["requests_per_second"] for r,c in zip(rows,h["cc"]["timings"])])
        diag=v.get("counts",{}).get("4096",{})
        hr.append([NAMES[k],NAMES[measured] if measured!=k else "own",f"{metrics[0]:,.0f}",*[num(x) for x in metrics[1:]],effect,diag.get("allocations","—"),diag.get("peakLiveBytes","—")])
    table(["SDK","Timed ELF","req/s","p50 µs","p95 µs","p99 µs","CPU ns/req","Paired throughput Δ [95%], %","Audit allocations","Audit peak bytes"],hr)
    lines.append("The separate 4,096-request allocation runs had 16 warmups and zero live allocations on Clyth shutdown. Counts cover the complete process. Native C allocation counts were not instrumented.")
    table(["SDK","Bucket get","Place","Remove","Capacity calls","Short copies","Heap copies","StcString construction"],[
        [NAMES[k],*[v['counts']['4096']['counts'][m] for m in ('buckets.get','buckets.place','buckets.remove','vector.capacity','inline.copy','external.copy','stc.construct')]] for k,v in h.items() if k!="native-c"])
    section("Case-insensitive source concordance","This additional application indexes words in the canonical compiler and H2O module sources. It preserves the first spelling and input order while grouping case-insensitively. Each executable used identical public Clyth source. Its complete output was checked against an independent Python implementation in every run. Wall time includes process startup, file I/O, indexing, output and teardown. Allocation and provider-call diagnostics ran separately. Twenty-one interleaved measured blocks following warmup on CPU 2. This measures a text and table application with its own workload mix. [Source](../../../experimental/containers/tests/source-index.clyth) · [Corpus, checksums and samples](sdk-concordance.json)")
    for receipt in ("sdk-concordance.json","sdk-families.json"):
        if receipt=="sdk-families.json":
            section("Identifier-family index","This variant groups identifiers differing only in ASCII case or the value of a decimal digit. It keeps the first spelling for display and transforms a separate key in place. That extra requirement exercises an independent public string snapshot. All SDKs compiled the same variant. The corpus, process timing, independent output oracle, warmup and interleaving are the same as above. Compare providers within each task. [Key construction](../../../experimental/containers/tests/identifier-family-key.clyth.in) · [Samples and executed operation counts](sdk-families.json)")
        c=load(receipt)
        lines.extend([f"The corpus contained {c['tokens']:,} ASCII identifier matches and {c['distinct']:,} distinct normalized keys in {c['inputBytes']:,} bytes.",""])
        def series(k):
            return [r['ns'] for r in c['rows'] if r['lane']==k and not r['warmup']]
        table(["SDK","Median ms","Paired wall Δ [95%], %","Audit allocations","Peak live bytes","Inline copies"],[
            [NAMES[k],num(median(series(k))/1e6),interval([x/y for x,y in zip(series(k),series("cc"))]),f"{v['allocations']:,}",f"{v['peakLiveBytes']:,}",f"{v['counts']['inline.copy']:,}"] for k,v in c['lanes'].items()])
        lines.extend(["Within-provider incremental comparison. Negative wall-time deltas favor the combination.",""])
        table(["Combination","Against table alone","Against inline string alone"],[
            [NAMES[k],*[interval([x/y for x,y in zip(series(k),series(control))]) for control in (k.removesuffix("-cstr"),"cc-cstr")]] for k in ("mlib-dict-cstr","mlib-oa-cstr")])
    section("Independent scheduling confirmation","Fifteen more measured blocks used the same identifier-family executables and corpus, a separate warmup, and a different random order. Every run checked the full output digest. Percentages are paired wall-time deltas within this session. [Confirmation samples](sdk-families-confirmation.json)")
    c=load("sdk-families-confirmation.json")
    table(["SDK","Median ms","Paired wall Δ versus CC [95%], %"],[
        [NAMES[k],num(median(series(k))/1e6),interval([x/y for x,y in zip(series(k),series("cc"))])] for k in LANES])
    section("Coverage and remaining gaps","The qualified Clyth compiler and standard library remain the production selection. The original interleaved H2O runs remain available [separately](h2.json). The [allocation-failure and lifetime gates](validation.json) cover the six individual SDKs. The two combinations have application correctness checks, zero-live application audits and self-build convergence. Full qualification of the combinations remains open.")
    lines.append("CC led large scalar erase and managed Map get-and-copy among Clyth providers. M*LIB DICT improved managed insertion, while DICT and OA made independent managed Set copying more expensive. Owning string slices still cost over twice native STC. The corpus search showed small differences. The historical JSON parser could not build with either compiler, so JSON has no application timing. List, Unicode transformations and terminated views have no new alternative-provider performance comparison here.")
    (PUB/"SDK-COMPARISON.md").write_text("\n".join(lines)+"\n")

if __name__=="__main__": generate()
