# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND BSL-1.0
# SPDX-FileCopyrightText: Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)
# Provenance (cc): Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
# SPDX-FileCopyrightText: Copyright 2022-2025 Joaquin M Lopez Munoz.
# SPDX-FileCopyrightText: Copyright 2023 Christian Mazakas.
# SPDX-FileCopyrightText: Copyright 2024 Braden Ganetsky.
# Provenance (tables-boost-unordered): Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
# See ExternalLicenses.json for revisions, original notices and license texts.
"""Build private snapshots with the existing native release driver and trusted library."""
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'clone-locality'))
import candidates
from candidates import ROOT, SDK, WORK, old, replace, run
import shutil
import hashlib
import tarfile

def baseline_text(name):
    archive=ROOT/'benchmarks/results/experiments/clone-demand/predecessor-source.tar.gz'
    if hashlib.sha256(archive.read_bytes()).hexdigest()!='95aea92fb9618c37f7887e95aac3012d150e40bacd4068d7bbbaa3ffc7ba6d15':
        raise ValueError('ordered-clone predecessor differs')
    with tarfile.open(archive) as tar:
        return tar.extractfile('stdlib/collections/'+name+'.clyth').read().decode()

def library(lane, baseline=None):
    s=baseline_text('buckets') if baseline is None else baseline
    def entry(signature,code):
        nonlocal s
        s=replace(s,signature,signature+'\n        intrinsic_for_integer(K) { intrinsic_for_owned(V) { if (this.groupShift<0) { '+code+' } } }')
    storage=(HERE/'storage.in').read_text()
    if lane.startswith('column'):
        from columns import columns
        storage=columns(storage)
    s=replace(s,'    private uint64 queryHash',storage+'\n    private uint64 queryHash')
    entry('bool contains(Q key) {\n        intrinsic_InlineBody();','return this.exactRow(key)!=0;')
    entry('V get(Q key) {','return intrinsic_ValueCopy(this.exactRow(key),V);')
    entry('V transfer(Q key) {','uint64 row=this.exactRow(key); V v=intrinsic_ValueExtract(row,V); this.eraseOrdinal(row); return v;')
    entry('bool remove(Q key) {\n        intrinsic_InlineBody();','uint64 row=this.exactRow(key); if (row==0) { return false; } intrinsic_ValueDrop(row,V); this.eraseOrdinal(row); return true;')
    entry('bool place(Q key,intrinsic_for_plain(V) { V } intrinsic_for_owned(V) { view<V> } value,bool replace) {\n            intrinsic_InlineBody();',
          'uint64 row=this.exactRow(key); if (row!=0) { if (replace) { V fresh=value; intrinsic_ValueReplace(row,fresh); } return false; } this.restoreRows();')
    entry('Vector<K> snapshotKeys() {','return this.orderedKeys();')
    entry('Vector<V> snapshotValues() {','return this.orderedValues();')
    entry('K reduceKeys(K initial,K(K,K) step) {','this.restoreRows();')
    entry('void reserve(int32 wanted) {','if (wanted<=intrinsic_SpanLoad(this.footer()+8,int32)) { return; } this.restoreRows();')
    entry('private void release() {','this.dropCompact(); return;')
    s=replace(s,'        this.stageLayout(out);','''        intrinsic_for_integer(K) { intrinsic_for_owned(V) {
            if (this.groupShift<0) { this.copyCompact(out); return; }
            if (this.stageDenseCopy(out)) { return; }
        } }
        this.stageLayout(out);''')
    if lane in ('ordered-leaf','column-leaf') or lane.startswith('column-scoped'):
        s=replace(s,'                int32 found=this.find(key,hash);','''                intrinsic_for_integer(K) {
                    uint64 hit=this.lookupRow(key,hash);
                    if (hit!=0) {
                        if (replace) { V fresh=value; intrinsic_ValueReplace(hit,fresh); }
                        return false;
                    }
                }
                intrinsic_for_noninteger(K) { int32 found=this.find(key,hash);''')
        s=replace(s,'            }\n            return this.insertMissing(key,value,hash);','                }\n            }\n            return this.insertMissing(key,value,hash);')
    if lane=='column-shared':
        # Select storage once. All found values then use the same independent-copy
        # and publication site, whichever representation supplied the address.
        a=s.index('        V get(Q key) {')
        b=s.index('            intrinsic_for_plain(V)',a)
        s=s[:a]+'''        V get(Q key) {
            bool compact=false;
            intrinsic_for_integer(K) { intrinsic_for_owned(V) { compact=this.groupShift<0; } }
            uint64 addr=0;
            if (compact) {
                intrinsic_for_integer(K) { intrinsic_for_owned(V) { addr=this.exactRow(key); } }
            } else { addr=this.lookupRow(key,this.queryHash(key)); }
'''+s[b:]
        a=s.index('            intrinsic_InlineBody();',s.index('        bool place('))+len('            intrinsic_InlineBody();')
        b=s.index('            uint64 hash=this.queryHash(key);',a)
        s=s[:a]+'''
            intrinsic_for_integer(K) { intrinsic_for_owned(V) {
                if (replace) {
                    uint64 hit=0; uint64 mixed=0; bool compact=this.groupShift<0;
                    if (compact) { hit=this.exactRow(key); }
                    else { mixed=this.queryHash(key); hit=this.lookupRow(key,mixed); }
                    if (hit!=0) { V fresh=value; intrinsic_ValueReplace(hit,fresh); return false; }
                    if (compact) { this.restoreRows(); mixed=this.queryHash(key); }
                    return this.insertMissing(key,value,mixed);
                }
                if (this.groupShift<0) {
                    if (this.exactRow(key)!=0) { return false; } this.restoreRows();
                }
            } }
'''+s[b:]
    return s

def build(lane):
    # Reuse the exact previous private frontend source inputs (including the verified fieldwise-copy predicate).
    w=WORK/(lane+'-sdk')
    for part in ('bin','libexec','lib','inputs/compiler'):
        shutil.copytree(WORK/'direct-sdk'/part,w/part,dirs_exist_ok=True)
    for name in ('ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','LICENSE','licenses','zig'):
        if not (w/name).exists():(w/name).symlink_to(SDK/name)
    compiler=w/'inputs/compiler'
    p=compiler/'native_spans.clyth';s=p.read_text()
    s=replace(s,'int32 spanOp(int32 n) {','int32 spanOp(int32 n) {\n    if (named(n,"intrinsic_RotateRight64")) { return 44; }')
    s=replace(s,'bool observesSpan(int32 op) {','bool observesSpan(int32 op) {\n    if (op==44) { return true; }')
    s=replace(s,'    if (op==36) {\n','''    if (op==44) {
        int32 word=spanWord(); need(44); int32 shift=spanWord(); need(41);
        int32 id=fresh(); result(id); emitText("call i64 @llvm.fshr.i64(i64 "); reg(word);
        emitText(",i64 "); reg(word); emitText(",i64 "); reg(shift); emitText(")\\n");
        currentType=wide; return id;
    }
    if (op==36) {
''');p.write_text(s)
    p=compiler/'llvm.clyth';s=p.read_text();p.write_text(replace(s,'declare i32 @llvm.cttz.i32','declare i64 @llvm.fshr.i64(i64,i64,i64)\\ndeclare i32 @llvm.cttz.i32'))
    source=library(lane)
    if lane.startswith('column-scoped'):
        import scoped
        scoped.frontend(compiler)
        source=scoped.library(source)
        if lane in ('column-scoped-outline','column-scoped-project','column-scoped-dispatch','column-scoped-inline','column-scoped-native','column-scoped-values'):
            source=scoped.regular_erase(source,lane.endswith('project'))
        if lane in ('column-scoped-dispatch','column-scoped-inline','column-scoped-native','column-scoped-values'):
            scoped.ordinary_frontend(compiler)
            source=scoped.dispatch_storage(source)
            if lane in ('column-scoped-inline','column-scoped-native','column-scoped-values'):scoped.allow_placement_after_contract(compiler)
            if lane in ('column-scoped-native','column-scoped-values'):scoped.transparent_contracts(compiler,lane.endswith('values'))
    def prelude(name,data):
        if name=='collections/buckets.clyth':return source
        if name=='collections/map.clyth':data=baseline_text('map')
        if lane.startswith('column-scoped') and name=='collections/map.clyth':
            facade=scoped.facade(data)
            if lane in ('column-scoped-dispatch','column-scoped-inline','column-scoped-native','column-scoped-values'):facade=scoped.dispatch_facade(facade)
            if lane in ('column-scoped-inline','column-scoped-native','column-scoped-values'):facade=replace(facade,'intrinsic_AlternateFor(remove);','intrinsic_AlternateFor(remove); intrinsic_InlineBody();')
            if lane in ('column-scoped-native','column-scoped-values'):facade=scoped.eligible_contracts(facade)
            return facade
        return data
    old.pack_prelude(w,prelude)
    ir=w/'inputs/compiler.ll';run(SDK/'bin/clythc','emit-llvm',compiler,'-o',ir)
    run(SDK/'libexec/zig-c.sh',ir,*(w/'lib'/n for n in ('platform.o','standard.o','allocator.o')),'-g0','-s','-Wno-override-module','-Wl,--gc-sections','-o',w/'libexec/frontend')

if __name__=='__main__':
    for lane in sys.argv[1:]:
        if lane not in ('ordered','ordered-leaf','column','column-leaf','column-shared','column-scoped','column-scoped-project','column-scoped-outline','column-scoped-dispatch','column-scoped-inline','column-scoped-native','column-scoped-values'):raise ValueError(lane)
        build(lane)
