# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND BSL-1.0
# SPDX-FileCopyrightText: Copyright 2022-2025 Joaquin M Lopez Munoz.
# SPDX-FileCopyrightText: Copyright 2023 Christian Mazakas.
# SPDX-FileCopyrightText: Copyright 2024 Braden Ganetsky.
# Provenance (tables-boost-unordered): Candidate deltas on Boost-derived group traversal, candidate payload prefetch/projection and anti-drift erase operations. Clyth owns the fallible value/commit and private tooling code.
# See ExternalLicenses.json for revisions, original notices and license texts.
"""Isolated changes to the current Boost-derived Clyth library, leaving its notices in place."""
import gzip
import json
from pathlib import Path

def replace(s, old, new):
    if s.count(old)!=1: raise ValueError(old)
    return s.replace(old,new)

def prelude(root,out,cc,group_bases=False,membership_only=False,typed_tags=False,scalar_erase=False):
    library=root/'stdlib'
    parts=[]
    for name in (library/'sources.txt').read_text().splitlines():
        # The qualification receipts predate the attribution-only prelude edit.
        frozen=root/'benchmarks/results/experiments/storage-preservation-2026-11-28/inputs'/(Path(name).name+'.gz')
        text=gzip.decompress(frozen.read_bytes()).decode() if frozen.is_file() else (library/name).read_text()
        if scalar_erase:
            if name=='collections/buckets.clyth':
                original='intrinsic_SpanWrite(ctrl+cast<uint64>(lane),uint8,cast<uint8>(0));'
                text=replace(text,original+' this.count=this.count-1;',"""bool trivial=true;
        intrinsic_for_owned(K) { trivial=false; } intrinsic_for_owned(V) { trivial=false; }
        intrinsic_for_string(K) { trivial=false; } intrinsic_for_string(V) { trivial=false; }
        if (trivial) { intrinsic_TagWrite(ctrl,cast<uint64>(lane),cast<uint8>(0),uint8); }
        else { """+original+""" } this.count=this.count-1;""")
            parts.append(text)
            continue
        if membership_only:
            if name=='collections/buckets.clyth':
                text=replace(text,'intrinsic_for_owned(K) { return this.find(key,this.queryHash(key))>=0; }', """intrinsic_for_owned(K) { uint64 h=this.queryHash(key);
            if (!intrinsic_KeyNeedsHash(K)) { return this.firstCandidate(key,h,false)!=0; }
            return this.find(key,h)>=0;
        }""")
                if typed_tags:
                    text=replace(text,'intrinsic_SpanWrite(ctrl+cast<uint64>(lane),uint8,cast<uint8>(0)); this.count','intrinsic_TagWrite(ctrl,cast<uint64>(lane),cast<uint8>(0),uint8); this.count')
            parts.append(text)
            continue
        if name=='collections/buckets.clyth':
            # Only the committed control byte belongs to the occupancy domain.
            # Payload and arbitrary native byte accesses retain their normal alias rules.
            text=replace(text,'intrinsic_SpanWrite(ctrl+cast<uint64>(lane),uint8,cast<uint8>(0)); this.count', 'intrinsic_TagWrite(ctrl,cast<uint64>(lane),cast<uint8>(0),uint8); this.count')
            text=replace(text,'if (bit_and(intrinsic_SpanLoad(ctrl+15,uint8),this.overflowMask(hash))!=0) { this.limit=this.limit-1; }','uint64 flags=cast<uint64>(intrinsic_SpanLoad(ctrl+15,uint8));\n        this.limit=this.limit-cast<int32>(bit_and(intrinsic_ShiftRight64(flags,bit_and(hash,7)),1));')
            # Diagnostic scalar get-or-initialize; unchanged public application is also measured.
            text=replace(text,'        V get(Q key) {','''        intrinsic_for_plain(K) { intrinsic_for_integer(V) {
            V getOrInitialize(Q key,V initial) {
                uint64 hash=this.queryHash(key); uint64 row=this.lookupRow(key,hash);
                if (row!=0) { return intrinsic_SpanLoad(row,V); }
                this.insertMissing(key,initial,hash); return initial;
            }
        } }
        V get(Q key) {''')
            if group_bases:
                # Blob equality/user hooks may change backing. The projected-key
                # certificate already verifies the copy/hash/equality bodies.
                text=replace(text,'int32 step=0;\n        while (true) {\n            while (matched!=0) {', """int32 step=0;
        bool stable=true; intrinsic_for_owned(K) { stable=!intrinsic_KeyNeedsHash(K); }
        while (true) {
            uint64 base=0;
            if (stable && matched!=0) { base=this.payloadGroup(this.origin(this.data,this.tags),cast<uint64>(group)); }
            while (matched!=0) {""")
                text=replace(text,'int32 lane=intrinsic_LowestLane(matched); uint64 row=this.matchedRow(group,lane,key,hash);', """int32 lane=intrinsic_LowestLane(matched); uint64 row=0;
                if (stable) {
                    uint64 candidate=intrinsic_SpanOffset(base,cast<uint64>(lane),this.width());
                    if (this.matches(candidate,key,hash)) { row=candidate; }
                } else { row=this.matchedRow(group,lane,key,hash); }""")
                text=replace(text,'intrinsic_for_owned(K) { return this.find(key,this.queryHash(key))>=0; }', """intrinsic_for_owned(K) { uint64 h=this.queryHash(key);
            if (!intrinsic_KeyNeedsHash(K)) { return this.firstCandidate(key,h,false)!=0; }
            return this.find(key,h)>=0;
        }""")
        if name=='collections/map.clyth':
            text=replace(text,'        bool contains_key(K key)', '''        intrinsic_for_integer(V) { V getOrInitialize(K key,V initial) { return this.buckets.getOrInitialize(key,initial); } }
        bool contains_key(K key)''')
        parts.append(text)
    src=out/'inputs/stdlib.clyth';src.write_text('\n'.join(parts))
    abi=[line.split() for line in (root/'compiler/seed-go/foreign.tsv').read_text().splitlines() if line and not line.startswith('#')]
    header=out/'inputs/prelude.c'
    header.write_text('static const unsigned char prelude[]={'+','.join(map(str,src.read_bytes()))+'};\n'
        'int clyth_trustedLength(void){return sizeof prelude;}\nint clyth_trustedByte(int i){return (unsigned)i<sizeof prelude?prelude[i]:-1;}\n'
        'static const char *const names[][2]={'+','.join('{'+','.join(map(json.dumps,p))+'}' for p in abi)+'};\n'
        'int clyth_contractCount(void){return sizeof names/sizeof names[0];}\nint clyth_contractByte(int p,int r,int i){if(p<0||p>=clyth_contractCount()||r<0||r>1||i<0)return -1;const char*s=names[p][r];return (unsigned)i<__builtin_strlen(s)?(unsigned char)s[i]:-1;}\n')
    cc('-g0','-ffunction-sections','-fdata-sections','-DCLYTH_TYPED_EXCEPTIONS','-include',header,'-c',root/'runtime/seed-platform.c','-o',out/'lib/platform.o')

def compiler(name,s):
    if name=='native_spans.clyth':
        s=replace(s,'int32 value=expression(1); value=contextual(value,currentType,u16Type); need(41);','''int32 value=expression(1); int32 t=currentType;
        if (accept(44)) {
            require(parseType(),u8Type); value=contextual(value,t,u8Type); need(41);
            int32 addr=fresh(); result(addr); emitText("getelementptr i8,ptr "); reg(p);
            emitText(",i64 "); reg(index); emitText("\\n");
            storeStorage(addr,value,u8Type,3); currentType=voidType; return 0;
        }
        value=contextual(value,t,u16Type); need(41);''')
    if name=='llvm.clyth':
        # Expose a small native record projection/copy to its consumer. This
        # hint changes inlining only; all copy, null and unwind paths remain.
        s=replace(s,'    if (outlineBody) { emitText(" noinline"); }','''    if (activeRecordField>=0 && bodyEnd[f]-bodyBegin[f]<100) {
        int32 p=bodyBegin[f]+1;
        while (p<bodyEnd[f]-3) {
            if (named(p,"return") && named(p+1,"intrinsic_ValueCopy") && starts[p+1]<trustedLength()) { inlineBody=true; }
            p=p+1;
        }
    }
    if (outlineBody) { emitText(" noinline"); }''')
    return s

def fused_client(s):
    return replace(s,'''    if (index.contains_key(folded)) {
        int32 slot=index.get(folded);
        counts[slot]=counts[slot]+1;
    } else {
        index.put(folded,names.size());''','''    int32 next=names.size();
    int32 slot=index.getOrInitialize(folded,next);
    if (slot!=next) {
        counts[slot]=counts[slot]+1;
    } else {''')
