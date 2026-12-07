# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND BSL-1.0
# SPDX-FileCopyrightText: Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)
# Provenance (cc): Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
# SPDX-FileCopyrightText: Copyright 2022-2025 Joaquin M Lopez Munoz.
# SPDX-FileCopyrightText: Copyright 2023 Christian Mazakas.
# SPDX-FileCopyrightText: Copyright 2024 Braden Ganetsky.
# Provenance (tables-boost-unordered): Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
# See ExternalLicenses.json for revisions, original notices and license texts.
"""Construct isolated SDKs with the exact production frontend as bootstrap launcher."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
WORK=ROOT/'.build/clone-locality'
SDK=ROOT/'dist/releases/clyth-v1.0.0-860b7c05f937629bbb70b3a2236f9c5c416c5d4769b9f5ccf9db28dbc4accc3d'
sys.path.insert(0,str(ROOT/'experimental/probe-reuse'))
import build as old
from table import replace
old.BASE=SDK
old.WORK=WORK

def run(*args,**kw):
    (WORK/'tmp').mkdir(parents=True,exist_ok=True)
    env=os.environ|dict(TMPDIR=str(WORK/'tmp'),ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'))
    return subprocess.run(args,env=env,check=True,**kw)

def build(lane,recorded=False):
    w=WORK/(lane+'-sdk')
    for d in ('bin','libexec','lib'):shutil.copytree(SDK/d,w/d,dirs_exist_ok=True)
    for n in ('ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','LICENSE','licenses','zig'):
        if not (w/n).exists():(w/n).symlink_to(SDK/n)
    src=w/'inputs/compiler';shutil.copytree(ROOT/'compiler/selfhost',src,dirs_exist_ok=True)
    def edit(name,before,after):
        f=src/name;f.write_text(replace(f.read_text(),before,after))
    def add(name,source):
        (src/name).write_text(source)
        with (src/'sources.txt').open('a') as f:f.write(name+'\n')
    if recorded:
        folder=ROOT/'benchmarks/results/experiments/clone-locality-2026-11-29'
        receipt=json.loads((folder/'measured-source.json').read_text())
        archive=folder/'measured-source.tar.gz'
        if receipt['release']!=SDK.name or hashlib.sha256(archive.read_bytes()).hexdigest()!=receipt['sha256']:
            raise ValueError('Measured source checkpoint differs')
        with tarfile.open(archive) as tar:
            for member in tar:
                if not member.name.startswith(lane+'/'):continue
                name=Path(member.name).relative_to(lane)
                if '..' in name.parts or not member.isfile():raise ValueError(name)
                data=tar.extractfile(member).read()
                if hashlib.sha256(data).hexdigest()!=receipt['files'][member.name]:raise ValueError(member.name)
                (w/'inputs'/name).write_bytes(data)
        header=w/'inputs/prelude.c'
        if lane+'/prelude.c' in receipt['files']:
            run(SDK/'libexec/zig-c.sh','-g0','-ffunction-sections','-fdata-sections','-DCLYTH_TYPED_EXCEPTIONS','-include',header,'-c',ROOT/'runtime/seed-platform.c','-o',w/'lib/platform.o')
    elif lane.startswith('inline'):
        size=int(lane.removeprefix('inline'))
        add('row_text.clyth',(HERE/'row-text.clyth').read_text().replace('nearTextBudget=40','nearTextBudget='+str(size)))
        edit('native_spans.clyth','int32 bytes=rowInlineWidth(t,key);','int32 bytes=rowInlineWidth(t,key); if (!key) { if (nearTextField(t)>=0) { bytes=bytes+nearTextBudget; } }')
        edit('key_layout.clyth','moveStorage(t,source,dest,false);','moveStorage(t,source,dest,false);\n        if (!key) { int32 f=nearTextField(t); if (f>=0) { nearPlacement(address,t,f,rowInlineWidth(t,false)); } }')
        edit('key_layout.clyth','if (!extract) { return copyOwnedSite','if (!extract) { if (!key) { if (nearTextField(t)>=0) { return nearRead(token,t,ptr); } } return copyOwnedSite')
        edit('llvm.clyth','emitRoutineEntries(); verifyWorkers();','nearDefinitions(); emitRoutineEntries(); verifyWorkers();')
    elif lane.startswith('batch') or lane in ('band','packed','direct','partitioned'):
        add('cluster_copy.clyth',(ROOT/'experimental/probe-reuse/cluster-copy.clyth').read_text())
        edit('native_spans.clyth','int32 spanOp(int32 n) {','int32 spanOp(int32 n) {\n    if (named(n,"intrinsic_HasCopyLocality")) { return 42; } if (named(n,"intrinsic_CopyLocalityAddress")) { return 43; }')
        edit('native_spans.clyth','int32 emitSpanOp(int32 op) {','int32 emitSpanOp(int32 op) {\n    if (op==42 || op==43) { return emitCopyLocality(op==43); }')
        s=(ROOT/'stdlib/collections/buckets.clyth').read_text()
        if lane in ('packed','direct','partitioned'):
            s=replace(s,'    private uint64 queryHash', (HERE/'packed.in').read_text()+'\n    private uint64 queryHash')
            for key in (() if lane=='partitioned' else ('cast<uint64>(key)','cast<uint64>(intrinsic_SpanLoad(addr,K))')):
                original='return tableScalarMix('+key+');'
                s=replace(s,original,'uint64 word='+key+'; uint64 mixed=tableScalarMix(word); intrinsic_for_owned(V) { return this.packedHash(word,mixed); } intrinsic_for_plain(V) { return mixed; }')
            if lane in ('direct','partitioned'):
                # The capacity transition can change the hash selected for an integer.
                # Recompute a pending insertion's word only across that transition.
                s=replace(s,'this.room(hash); int32 slot=this.claim(hash);\n            uint64 dst=', '''bool recheck=false;
            intrinsic_for_integer(K) { intrinsic_for_owned(V) { recheck=this.packExtent!=0 && this.count>=this.limit; } }
            this.room(hash);
            intrinsic_for_integer(K) { intrinsic_for_owned(V) { if (recheck && this.packExtent==0) { hash=this.queryHash(key); } } }
            int32 slot=this.claim(hash);
            uint64 dst=''')
                s=replace(s,'        private uint64 packedHash','''        private int32 knownPackedSlot(Q key) {
            intrinsic_InlineBody();
            if (this.packExtent!=0) {
                uint64 ordinal=this.packOrdinal(cast<uint64>(key));
                if (ordinal<this.packExtent) {
                    int32 slot=cast<int32>(intrinsic_ShiftRight64(ordinal,3)*16+bit_and(ordinal,7));
                    if (this.fingerprintFromSlot(slot)!=0) {
                        uint64 row=this.address(this.data,this.tags,slot);
                        if (intrinsic_SpanEquals(row+this.keyOffset(),K,key)) { return slot; }
                    }
                }
            } return -1;
        }
        private uint64 packedHash''')
            if lane=='partitioned':
                from split import separate
                s=separate(s)
            if lane=='direct':
                guard='intrinsic_for_integer(K) { intrinsic_for_owned(V) { int32 s=this.knownPackedSlot(key); '
                s=replace(s,'        intrinsic_for_plain(K) { return this.groupedIndex(key,hash); }',guard+'if (s>=0) { return s; } } }\n        intrinsic_for_plain(K) { return this.groupedIndex(key,hash); }')
                s=replace(s,'intrinsic_InlineBody(); return this.groupedRow(key,hash);','intrinsic_InlineBody(); '+guard+'if (s>=0) { return this.address(this.data,this.tags,s); } } } return this.groupedRow(key,hash);')
                s=replace(s,'intrinsic_for_owned(V) { return this.removeWithHooks(key); }','''intrinsic_for_owned(V) {
                intrinsic_for_integer(K) {
                    int32 s=this.knownPackedSlot(key);
                    if (s>=0) {
                        uint8 tag=this.fingerprintFromSlot(s);
                        this.dropRow(this.address(this.data,this.tags,s),true);
                        this.eraseMatched(s,tag); this.count=this.count-1; return true;
                    }
                } return this.removeWithHooks(key); }''')
            reset='intrinsic_for_integer(K) { intrinsic_for_owned(V) { this.packExtent=0; } }'
            s=replace(s,'this.allocateLayout(capacity);','this.allocateLayout(capacity); '+reset)
            s=replace(s,'this.freeLayout(this.data,this.tags);','this.freeLayout(this.data,this.tags); '+reset)
            s=replace(s,'        this.stageLayout(out);','''        bool staged=false;
        intrinsic_for_integer(K) { intrinsic_for_owned(V) { staged=this.stageByDomain(out); } }
        if (!staged) { this.stageLayout(out); }''')
        elif lane=='band':
            s=replace(s,'    void cloneIntoEmpty(', (HERE/'affine.in').read_text()+'\n    void cloneIntoEmpty(')
            code='        intrinsic_for_integer(K) { intrinsic_for_owned(V) { if (this.cloneByKeyBand(out)) { return; } } }'
        else:
            code=(HERE/'batch.in').read_text().replace('BATCH_WIDTH',lane.removeprefix('batch'))
        if lane not in ('packed','direct','partitioned'):
            s=replace(s,'        this.stageLayout(out);',code+'\n        this.stageLayout(out);')
        old.pack_prelude(w,lambda name,data: s if name=='collections/buckets.clyth' else data)
    else:raise ValueError(lane)
    ir=w/'inputs/compiler.ll'
    run(SDK/'bin/clythc','emit-llvm',src,'-o',ir)
    run(SDK/'libexec/zig-c.sh',ir,*(w/'lib'/n for n in ('platform.o','standard.o','allocator.o')),'-g0','-s','-Wno-override-module','-Wl,--gc-sections','-o',w/'libexec/frontend')
    if recorded:
        for key,path in [('frontend',w/'libexec/frontend'),('platform',w/'lib/platform.o')]:
            if hashlib.sha256(path.read_bytes()).hexdigest()!=receipt['sdks'][lane][key]:raise ValueError((lane,key))
    return w

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('lanes',nargs='+',choices=('inline24','inline40','batch10','batch16','band','packed','direct','partitioned'))
    parser.add_argument('--recorded-inputs',action='store_true')
    args=parser.parse_args()
    for l in args.lanes:build(l,args.recorded_inputs)
