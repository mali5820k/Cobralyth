# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build an isolated scalar-hash experiment using the selected Clyth release."""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from attribution import private_notices
import layouts

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = Path(os.environ.get("CLYTH_TABLE_WORK", ROOT / ".build/table-study")).resolve()
PINNED = "clyth-v1.0.0-57ee75718de667ac792f4d2b010745b15d1a0909f36c6c7dc4cac5faa93a433e"
SDK = Path(os.environ.get("CLYTH_TABLE_BASE", ROOT / "dist/releases" / PINNED)).resolve()


def campaign_source(directory, name):
    # The maintained table has moved forward. Rebuild historical comparisons
    # from their actual inputs, including the CC benchmark control.
    recovery=ROOT/"benchmarks/results/experiments/table-selection-2026-11-28/recovery"
    archived=recovery/(Path(name).name+".gz")
    if archived.is_file():
        return gzip.decompress(archived.read_bytes()).decode()
    return (directory/name).read_text()


def checked(text, old, new):
    if text.count(old) != 1:
        raise ValueError("source changed: " + old)
    return text.replace(old, new)


def build(grouped=False, high=False, integrated=False, addressed=False, positioned=False, prefetched=False, layout=None):
    prefix = WORK / (layout+"-sdk" if layout else "prefetched-sdk" if prefetched else "positioned-sdk" if positioned else "addressed-sdk" if addressed else "integrated-sdk" if integrated else "group-sdk" if grouped else "high-sdk" if high else "scalar-sdk")
    for sub in ("inputs/compiler", "lib", "libexec", "bin", "tmp"):
        (prefix / sub).mkdir(parents=True, exist_ok=True)
    for rel in ("bin/clythc", *("libexec/" + f.name for f in (SDK / "libexec").iterdir() if f.name != "frontend"),
                "lib/allocator.o", "lib/standard.o", "ExternalLicenses.json"):
        shutil.copy2(SDK / rel, prefix / rel)
    private_notices(prefix,SDK,grouped or high)
    if not (prefix / "zig").exists():
        (prefix / "zig").symlink_to(SDK / "zig")
    env = dict(os.environ, TMPDIR=str(prefix / "tmp"),
               ZIG_GLOBAL_CACHE_DIR=str(ROOT / ".build/clythc/zig-global"),
               ZIG_LOCAL_CACHE_DIR=str(ROOT / ".build/clythc/zig-local"))
    compiler = ROOT / "compiler/selfhost"
    sources = prefix / "inputs/compiler"
    shutil.copyfile(compiler / "sources.txt", sources / "sources.txt")
    for name in (sources / "sources.txt").read_text().splitlines():
        text = campaign_source(compiler, name)
        if name == "specialize.clyth" and '"intrinsic_for_integer"' not in text:
            # Trusted specialization only. The negative region retains exactly the original
            # string, managed-record and custom-hash expression for all noninteger keys.
            text = checked(text, "if (selected) {", """
            bool integer=integerBits(simpleType(first))!=0;
            if (named(pos,"intrinsic_for_integer")) { selected=integer; }
            if (named(pos,"intrinsic_for_noninteger")) { selected=!integer; }
            if (selected) {""")
            text = checked(text, "if (region) { i=representationRegion", """
            if (named(i,"intrinsic_for_integer")) { region=true; } if (named(i,"intrinsic_for_noninteger")) { region=true; }
            if (region) { i=representationRegion""")
        if addressed and name == "llvm.clyth":
            # Trusted body-entry hints change code placement only. Both methods
            # still compile through ordinary typing, effects and ABI lowering.
            text = checked(text, '    if (activeRecordField>=0) { if (delegateTarget[f]>=0) { emitText(" alwaysinline"); } }',
                           (HERE/"body-hint.clyth").read_text())
        if addressed and name == "native_spans.clyth":
            text = checked(text, 'if (named(n,"intrinsic_SpanWidth"))',
                           'if (named(n,"intrinsic_InlineBody")) { return 35; } if (named(n,"intrinsic_OutlineBody")) { return 35; }\n    if (named(n,"intrinsic_SpanWidth"))')
            text = checked(text, "if (op==1) { return true; }", "if (op==35) { return true; } if (op==1) { return true; }")
            text = checked(text, "if (op==21)", 'if (op==35) { need(41); if (cursor!=bodyBegin[activeFunction]+4) { return error("code placement hint must open an intrinsic method"); } currentType=voidType; return 0; }\n    if (op==21)')
        if prefetched and name == "llvm.clyth":
            text=checked(text,"declare ptr @memchr(ptr,i32,i64)","declare void @llvm.prefetch.p0(ptr,i32 immarg,i32 immarg,i32 immarg)\\ndeclare ptr @memchr(ptr,i32,i64)")
        if prefetched and name == "native_spans.clyth":
            text=checked(text, 'if (named(n,"intrinsic_SpanWidth"))','if (named(n,"intrinsic_PrefetchRead")) { return 38; }\n    if (named(n,"intrinsic_SpanWidth"))')
            text=checked(text,"    if (op==3) { need(41);", """    if (op==38) {
        need(41); emitText("  call void @llvm.prefetch.p0(ptr "); reg(p); emitText(",i32 0,i32 3,i32 1)\\n");
        currentType=voidType; return 0;
    }
    if (op==3) { need(41);""")
            text=checked(text,"if (op==1) { return true; }","if (op==38) { return true; } if (op==1) { return true; }")
        if positioned and name == "native_spans.clyth":
            text = checked(text, 'if (named(n,"intrinsic_SpanWidth"))', 'if (named(n,"intrinsic_ShiftRight64")) { return 36; } if (named(n,"intrinsic_MatchPattern16")) { return 37; }\n    if (named(n,"intrinsic_SpanWidth"))')
            text = checked(text, "if (op==1) { return true; }", "if (op==36 || op==37) { return true; } if (op==1) { return true; }")
            text = checked(text, "if (op==21)", """if (op==36) {
        int32 word=spanWord(); need(44); int32 shift=spanWord(); need(41);
        int32 bits=fresh(); result(bits); emitText("and i64 "); reg(shift); emitText(",63\\n");
        int32 id=fresh(); result(id); emitText("lshr i64 "); reg(word); emitText(","); reg(bits); emitText("\\n");
        currentType=wide; return id;
    }
    if (op==21)""")
        if grouped and name == "native_spans.clyth":
            text = checked(text, 'if (named(n,"intrinsic_SpanWidth"))', 'if (named(n,"intrinsic_MatchBytes16")) { return 34; }\n    if (named(n,"intrinsic_SpanWidth"))')
            text = checked(text, "if (op==1) { return true; }", "if (op==34) { return true; } if (op==1) { return true; }")
            text = checked(text, "if (op==27)", (HERE/"match_bytes.clyth").read_text() + "\n    if (op==27)")
        if layout:
            text=layouts.compiler_source(name,text)
        (sources / name).write_text(text)
    stdlib = ROOT / "stdlib"
    parts = []
    for name in (stdlib / "sources.txt").read_text().splitlines():
        text = campaign_source(stdlib, name)
        if name == "collections/buckets.clyth" and not integrated:
            if "private uint64 scalarHash(" in text:
                start=text.index("    // Table-private integer specialization.")
                stop=text.index("    private uint64 storedHash",start)
                text=text[:start]+text[stop:]
                text=text.replace("this.queryHash(key)","hash_value(key)")
                text=checked(text, """intrinsic_for_integer(K) { return this.scalarHash(cast<uint64>(intrinsic_SpanLoad(address,K))); }
        intrinsic_for_noninteger(K) {
            intrinsic_for_plain(K) { return intrinsic_SpanHash(address,K); }
        }""","intrinsic_for_plain(K) { return intrinsic_SpanHash(address,K); }")
            if grouped:
                template = (ROOT/"experimental/containers/providers/buckets.clyth").read_text()
                topology = (HERE/"group15.clyth").read_text()
                if not positioned:
                    topology=topology.split("// Cached-position experiment.")[0]
                if addressed:
                    # For scalar keys use one continuation for later candidates,
                    # both for index consumers (erase) and payload consumers.
                    signature = "private int32 find(Q key,uint64 hash) {"
                    topology = checked(topology,signature,signature+"\n        intrinsic_for_plain(K) { return this.groupedIndex(key,hash); }\n        intrinsic_for_owned(K) {")
                    topology = checked(topology,"        return -1;\n    }","        return -1;\n        }\n    }")
                    topology = checked(topology,"uint64 ctrl,bool wantSlot) {","uint64 ctrl,bool wantSlot) {\n        intrinsic_OutlineBody();")
                    topology = checked(topology,"private uint64 groupedRow(Q key,uint64 hash) {","private uint64 groupedRow(Q key,uint64 hash) {\n        intrinsic_InlineBody();")
                    start = template.index("        int32 slot=this.find(key,hash);", template.index("private uint64 lookupRow"))
                    end = template.index("\n    }",start)
                    template = template[:start] + "        intrinsic_InlineBody(); return this.groupedRow(key,hash);" + template[end:]
                if positioned:
                    template=checked(template,"this.count=0; this.resetTopology();","this.count=0; this.limit=0; this.groupShift=63;")
                    # Both allocations have committed when resetTopology runs.
                    topology=checked(topology, "this.limit=this.occupancyLimit(this.cap);", "this.limit=this.occupancyLimit(this.cap); this.cacheGroupPosition();")
                    topology=checked(topology, "intrinsic_WordProduct product=new intrinsic_WordProduct(hash,cast<uint64>(count));\n        return cast<int32>(product.upper());", "return cast<int32>(intrinsic_ShiftRight64(hash,cast<uint64>(this.groupShift)));")
                    topology=topology.replace("this.overflowBit(", "this.overflowMask(")
                    topology=topology.replace("uint8 tag=this.fingerprint(hash);", "uint32 tag=this.matchWord(hash);")
                    topology=topology.replace("intrinsic_MatchBytes16(ctrl,tag)", "intrinsic_MatchPattern16(ctrl,tag)")
                    topology=topology.replace("intrinsic_MatchBytes16(ctrl,this.fingerprint(hash))","intrinsic_MatchPattern16(ctrl,this.matchWord(hash))")
                    topology=checked(topology, "private int32 find(Q key,uint64 hash) {", "private int32 find(Q key,uint64 hash) {\n        intrinsic_InlineBody();")
                    template=checked(template, "bool contains(Q key) { return this.lookupRow(key,hash_value(key))!=0; }", """bool contains(Q key) {
        intrinsic_InlineBody();
        intrinsic_for_owned(K) { return this.find(key,hash_value(key))>=0; }
        intrinsic_for_plain(K) { return this.lookupRow(key,hash_value(key))!=0; }
    }""")
                    formals="Q key,intrinsic_for_plain(V) { V } intrinsic_for_owned(V) { view<V> } value"
                    template=checked(template,formals+",bool replace) {",formals+",bool replace) {\n            intrinsic_InlineBody();")
                    template=checked(template,"            K k=key; V v=value;", "            return this.insertMissing(key,value,hash);\n        }\n        private bool insertMissing("+formals+",uint64 hash) {\n            intrinsic_OutlineBody();\n            K k=key; V v=value;")
                if prefetched:
                    # Mirror FOA's prefetch only for a nonempty match mask.
                    # No equality callback may invalidate a retained address.
                    base="intrinsic_SpanOffset(this.data,cast<uint64>(group)*15,this.width())"
                    topology=checked(topology,"            while(matched!=0) {","            if (matched!=0) { intrinsic_PrefetchRead("+base+"); }\n            while(matched!=0) {")
                    topology=checked(topology,"uint64 row=this.matchedRow(group,intrinsic_LowestLane(matched),key,hash);","uint64 start="+base+"; intrinsic_PrefetchRead(start);\n                uint64 row=intrinsic_SpanOffset(start,cast<uint64>(intrinsic_LowestLane(matched)),this.width());")
                    topology=checked(topology,"if (intrinsic_Likely(row!=0)) { return row; }","if (intrinsic_Likely(this.matches(row,key,hash))) { return row; }")
                if layout:
                    template,topology=layouts.table_source(template,topology,layout)
                row = next(line for line in topology.splitlines() if "private uint64 rowWidth" in line)
                text = checked(checked(template, "// PROVIDER ROW WIDTH", row),
                               "// PROVIDER TOPOLOGY", topology.replace(row,""))
            text = text.replace("hash_value(key)", "this.queryHash(key)")
            method = "private uint64 hashAddress" if grouped else "private uint64 storedHash"
            address = "addr" if grouped else "address"
            text = checked(text, method, """
    private uint64 queryHash(Q key) {
        intrinsic_for_integer(K) { return tableScalarMix(cast<uint64>(key)); }
        intrinsic_for_noninteger(K) { return hash_value(key); }
    }
    """ + method)
            text = checked(text, f"return intrinsic_SpanHash({address},K);",
                           """intrinsic_for_integer(K) { return tableScalarMix(cast<uint64>(intrinsic_SpanLoad(address,K))); }
            intrinsic_for_noninteger(K) { return intrinsic_SpanHash(address,K); }""".replace("address",address))
            if high:
                text = text.replace("bit_and(hash,this.mask)", "this.tableHome(hash,this.cap)")
                text = text.replace("ccFragment(hash)", "this.tableFragment(hash)")
                for expr, capacity in (("hash","cap"),("victim","cap"),("hash","this.cap")):
                    text = text.replace(f"ccHome({expr},{capacity})", f"cast<int32>(this.tableHome({expr},{capacity}))")
                text = checked(text, "private uint64 storedHash", (HERE/"high.clyth").read_text()+"\n    private uint64 storedHash")
            text = (HERE / "scalar.clyth").read_text() + "\n" + text
        if layout=="spread" and name=="collections/buckets.clyth":
            # Keep the independently stored full hash and fingerprint consistent
            # on queries, insertion and rehash. Mix both halves into group choice.
            text=checked(text,"return hash_native_rapid_mix(key,cast<uint64>(11400714819323198485));","uint64 folded=hash_native_rapid_mix(key,cast<uint64>(11400714819323198485)); return bit_xor(folded,folded*4294967296);")
        parts.append(text)
    content = "\n".join(parts).encode()
    abi = [line.split() for line in (ROOT / "compiler/seed-go/foreign.tsv").read_text().splitlines()
           if line and not line.startswith("#")]
    embedded = prefix / "inputs/prelude.c"
    embedded.write_text("static const unsigned char prelude[]={" + ",".join(map(str, content)) + "};\n"
        "int clyth_trustedLength(void){return sizeof prelude;}\n"
        "int clyth_trustedByte(int i){return (unsigned)i<sizeof prelude?prelude[i]:-1;}\n"
        "static const char *const names[][2]={" + ",".join("{" + ",".join(map(json.dumps, p)) + "}" for p in abi) + "};\n"
        "int clyth_contractCount(void){return sizeof names/sizeof names[0];}\n"
        "int clyth_contractByte(int p,int r,int i){if(p<0||p>=clyth_contractCount()||r<0||r>1||i<0)return -1;"
        "const char*s=names[p][r];return (unsigned)i<__builtin_strlen(s)?(unsigned char)s[i]:-1;}\n")
    def run(*args):
        subprocess.run(args, check=True, env=env, cwd=ROOT)
    obj = prefix / "lib/platform.o"
    cc = SDK / "libexec/zig-c.sh"
    run(cc, "-g0", "-ffunction-sections", "-fdata-sections", "-DCLYTH_TYPED_EXCEPTIONS", "-include",
        embedded, "-c", ROOT / "runtime/seed-platform.c", "-o", obj)
    llvm = prefix / "inputs/compiler.ll"
    run(SDK / "bin/clythc", "emit-llvm", sources, "-o", llvm)
    run(cc, llvm, obj, prefix / "lib/standard.o", prefix / "lib/allocator.o", "-g0", "-s",
        "-Wno-override-module", "-Wl,--gc-sections", "-o", prefix / "libexec/frontend")
    (prefix / "identity.json").write_text(json.dumps({
        "base": SDK.name, "library_sha256": hashlib.sha256(content).hexdigest(),
        "files": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (obj, llvm, prefix/"libexec/frontend")}},
        indent=2) + "\n")


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--grouped",action="store_true")
    parser.add_argument("--high",action="store_true")
    parser.add_argument("--integrated",action="store_true")
    parser.add_argument("--addressed",action="store_true",help="group15 with validated payload-address lookup")
    parser.add_argument("--positioned",action="store_true",help="cached group position, repeated-word filter and out-of-line insertion miss")
    parser.add_argument("--prefetched",action="store_true",help="also prefetch the first candidate payload group")
    parser.add_argument("--layout",choices=["split","cluster","reverse","linear","compact","spread","balanced","sequenced"])
    opts=parser.parse_args()
    if opts.layout:opts.prefetched=True
    if opts.prefetched:opts.positioned=True
    if opts.high and opts.grouped:parser.error("choose either --high or --grouped")
    build(opts.grouped or opts.addressed or opts.positioned,opts.high,opts.integrated,opts.addressed or opts.positioned,opts.positioned,opts.prefetched,opts.layout)
