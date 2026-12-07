# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Rebuild construction alternatives from the verified ordered-clone checkpoint."""
from pathlib import Path
import json
import hashlib
import shutil
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'ordered-clone'))
import candidate
import scoped
from candidate import SDK, WORK, ROOT, old, replace, run

BASE='column-scoped-values'
GATE='demand-staged'
GATHER='demand-gather'
INVERSE='demand-inverse'

def change(path, before, after):
    path.write_text(replace(path.read_text(),before,after))

def prepare(lane):
    parent=WORK/(BASE+'-sdk')
    sdk=WORK/(lane+'-sdk')
    record=json.loads((ROOT/'benchmarks/results/experiments/ordered-clone-2026-11-29/values/source.json').read_bytes())['sdk'][BASE]
    for name,sha in record['files'].items():
        if hashlib.sha256((parent/'inputs'/name).read_bytes()).hexdigest()!=sha: raise ValueError(name)
    for part in ('bin','lib','libexec','inputs/compiler'):
        shutil.copytree(parent/part,sdk/part,dirs_exist_ok=True)
    for name in ('ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','LICENSE','licenses','zig'):
        if not (sdk/name).exists(): (sdk/name).symlink_to(SDK/name)
    src=sdk/'inputs/compiler'
    p=src/'copy_layout.clyth'
    change(p,'    int32 token=site+2; bool used=false;', '    int32 token=site+2;')
    change(p,'!named(bodyBegin[target]+1,"intrinsic_AcceptsLocalLayout")','!localLayoutContract(bodyBegin[target]+1)')
    change(p,'            used=true;', '')
    change(p,'    if (used) { return alternative; } return standard;', '''    layoutReadLimit=traversalBound(site,kind);
    if (layoutReadLimit>=0) { return alternative; } return standard;''')
    (src/'traversal.clyth').write_bytes((HERE/'traversal.clyth').read_bytes())
    with (src/'sources.txt').open('a') as f:f.write('traversal.clyth\n')
    change(src/'ordinary_layout.clyth','!named(p,"intrinsic_AcceptsLocalLayout")','!localLayoutContract(p)')
    change(src/'delegates.clyth','named(p,"intrinsic_AcceptsLocalLayout")','localLayoutContract(p)')
    change(src/'native_spans.clyth','if (named(n,"intrinsic_AcceptsLocalLayout"))','if (localLayoutContract(n))')
    change(src/'ownership.clyth','        if (!explicit) {\n            int32 ordinaryCopy', '        int32 demand= -1;\n        if (!explicit) {\n            int32 ordinaryCopy')
    change(src/'ownership.clyth','{ proveOrdinaryLayout(kind,site); }','{ proveOrdinaryLayout(kind,site); } else { demand=batchScalar(layoutReadLimit); }')
    change(src/'ownership.clyth','        managedAddress(src);\n        emitText(")\\n");\n        if (noFailureExit[fn]', '        managedAddress(src);\n        if (demand>=0) { emitText(", i32 "); reg(demand); }\n        emitText(")\\n");\n        if (noFailureExit[fn]')
    buckets=scoped.dispatch_storage(scoped.regular_erase(scoped.library(candidate.library(BASE)),False))
    facade=scoped.eligible_contracts(scoped.dispatch_facade(scoped.facade(candidate.baseline_text("map"))).replace('intrinsic_AlternateFor(remove);','intrinsic_AlternateFor(remove); intrinsic_InlineBody();'))
    facade=replace(facade,'V get(K key) { intrinsic_for_integer(K) { intrinsic_for_owned(V) { intrinsic_AcceptsLocalLayout();','V get(K key) { intrinsic_for_integer(K) { intrinsic_for_owned(V) { intrinsic_IndexedLayoutRead();')
    facade=replace(facade,'intrinsic_LocalLayoutCopy()','intrinsic_LocalLayoutCopy(int32 reads)')
    facade=replace(facade,'this.buckets.cloneLocal(out.buckets);','this.buckets.cloneLocal(out.buckets,reads);')
    buckets=replace(buckets,'cloneLocal(view<intrinsic_Buckets<K,Q,V,S>> out)','cloneLocal(view<intrinsic_Buckets<K,Q,V,S>> out,int32 reads)')
    buckets=replace(buckets,'if (this.groupShift>=0 && intrinsic_FieldwiseCopy(V))','if (reads>=this.count && this.groupShift>=0 && intrinsic_FieldwiseCopy(V))')
    if lane==GATHER:
        buckets=replace(buckets,'            intrinsic_SpanZero(out.markAt(0),cast<uint64>(extent)*4);','            if (extent!=this.count) { intrinsic_SpanZero(out.markAt(0),cast<uint64>(extent)*4); }')
        buckets=replace(buckets,'                    uint64 row=out.valueAt(ordinal);\n                    intrinsic_SpanClone(row,src,this.valueWidth());','                    // Certification writes only the two inverse slot maps.')
        buckets=replace(buckets,'out.acquireDenseChildren(); out.count=this.count; return true;', '''out.acquireFrom(this); out.count=this.count; return true;''')
        pos='        private void acquireDenseChildren() {'
        buckets=replace(buckets,pos,'''        private void acquireFrom(view<intrinsic_Buckets<K,Q,V,S>> source) {
            int32 i=0;
            while (i<this.limit) {
                uint64 mark=this.markAt(cast<uint64>(i)); int32 marker=intrinsic_SpanLoad(mark,int32);
                if (marker<0) {
                    uint64 src=source.address(source.data,source.tags,-1-marker);
                    V fresh=intrinsic_ValueCopy(src,V);
                    intrinsic_ValuePlace(this.valueAt(cast<uint64>(i)),fresh);
                    intrinsic_SpanWrite(mark,int32,0-marker);
                }
                i=i+1;
            }
        }
'''+pos)
    if lane==INVERSE:
        from inverse import apply
        facade,buckets=apply(src,facade,buckets,change,replace)
    for name,data in [('buckets',buckets),('map',facade)]: (sdk/'inputs'/(name+'.clyth')).write_text(data)
    old.pack_prelude(sdk,lambda name,text: {'collections/buckets.clyth':buckets,'collections/map.clyth':facade}.get(name,text))
    ir=sdk/'inputs/compiler.ll'
    run(SDK/'bin/clythc','emit-llvm',src,'-o',ir)
    run(SDK/'libexec/zig-c.sh',ir,*(sdk/'lib'/n for n in ('platform.o','standard.o','allocator.o')),'-g0','-s','-Wno-override-module','-Wl,--gc-sections','-o',sdk/'libexec/frontend')

if __name__=='__main__':
    for lane in sys.argv[1:]:
        if lane not in (GATE,GATHER,INVERSE): raise ValueError(lane)
        prepare(lane)
