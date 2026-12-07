# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Generate an isolated variant which constructs the inverse index only for its consumers."""
def apply(src, facade, buckets, change, replace):
    # The production recipe needs a type fact only. Drop the research-only
    # intrinsic which exposed backing addresses for diagnostic ordering.
    p=src/'cluster_copy.clyth'
    text=p.read_text()
    p.write_text(text[:text.index('int32 emitCopyLocality(')]+'''int32 emitCopyLocality() {
    int32 kind=parseType(); need(41); int32 value=fresh(); result(value);
    emitText("icmp eq i1 true,");
    if (copyLocalityField(kind)<0) { emitText("false\\n"); } else { emitText("true\\n"); }
    currentType=truth; return value;
}
''')
    p=src/'native_spans.clyth'
    change(p,' if (named(n,"intrinsic_CopyLocalityAddress")) { return 43; }','')
    change(p,'if (op==42 || op==43) { return emitCopyLocality(op==43); }','if (op==42) { return emitCopyLocality(); }')
    p=src/'traversal.clyth'
    change(p,'int32 layoutReadLimit= -1;', 'int32 layoutReadLimit= -1;\nbool layoutEnumerated=false;')
    change(p,'return named(token,"intrinsic_AcceptsLocalLayout") ||','return named(token,"intrinsic_EnumeratesLocalLayout") || named(token,"intrinsic_AcceptsLocalLayout") ||')
    p=src/'copy_layout.clyth'
    change(p,'int32 token=site+2;', 'layoutEnumerated=false; int32 token=site+2;')
    change(p,'if (!localLayoutContract(bodyBegin[target]+1))','if (named(bodyBegin[target]+1,"intrinsic_EnumeratesLocalLayout")) { layoutEnumerated=true; }\n            if (!localLayoutContract(bodyBegin[target]+1))')
    change(p,'    layoutEnumerated=false;', '''    if (paramCount[alternative]!=3 || paramType[paramBase[alternative]+1]!=scalar || paramType[paramBase[alternative]+2]!=truth) { return standard; }
    layoutEnumerated=false;''')
    p=src/'ownership.clyth'
    change(p,'emitText(", i32 "); reg(demand);','emitText(", i32 "); reg(demand); if (layoutEnumerated) { emitText(", i1 true"); } else { emitText(", i1 false"); }')
    for name in ('snapshotKeys','snapshotValues'):
        pos=facade.index(name+'() {')
        facade=facade[:pos]+facade[pos:].replace('intrinsic_AcceptsLocalLayout','intrinsic_EnumeratesLocalLayout',1)
    facade=replace(facade,'intrinsic_LocalLayoutCopy(int32 reads)','intrinsic_LocalLayoutCopy(int32 reads,bool enumerate)')
    facade=replace(facade,'cloneLocal(out.buckets,reads)','cloneLocal(out.buckets,reads,enumerate)')
    buckets=replace(buckets,' out,int32 reads)',' out,int32 reads,bool enumerate)')
    buckets=replace(buckets,'this.stageDenseCopy(out)','this.stageDenseCopy(out,enumerate)')
    buckets=replace(buckets,'bool stageDenseCopy(view<intrinsic_Buckets<K,Q,V,S>> out)','bool stageDenseCopy(view<intrinsic_Buckets<K,Q,V,S>> out,bool enumerate)')
    buckets=replace(buckets,'            intrinsic_SpanZero(out.markAt(0),cast<uint64>(extent)*4);','''            intrinsic_SpanWrite(header+12,int32,cast<int32>(0));
            if (extent!=this.count) { intrinsic_SpanZero(out.markAt(0),cast<uint64>(extent)*4); }''')
    buckets=replace(buckets,'            uint64 directory=out.directory(); g=0;', '            g=0;')
    buckets=replace(buckets,'                    intrinsic_SpanWrite(directory+cast<uint64>(s)*4,int32,cast<int32>(ordinal));','')
    buckets=replace(buckets,'out.acquireDenseChildren(); out.count=this.count; return true;', '''out.acquireDenseChildren(); out.count=this.count;
            if (enumerate) { out.logicalDirectory(); }
            return true;''')
    anchor='        private uint64 ordinalOf'
    buckets=replace(buckets,anchor,'''        // Marks already associate each live ordinal with its original logical slot.
        // No owner or lifetime depends on the inverse index. Build it once in
        // the reserved bytes for an enumerating consumer. Erase clears the
        // control byte, so entries for erased slots are never observed.
        private uint64 logicalDirectory() {
            uint64 dir=this.directory(); uint64 ready=this.footer()+12;
            if (intrinsic_SpanLoad(ready,int32)==0) {
                int32 i=0; while (i<this.limit) {
                    int32 mark=intrinsic_SpanLoad(this.markAt(cast<uint64>(i)),int32);
                    if (mark>0) { intrinsic_SpanWrite(dir+cast<uint64>(mark-1)*4,int32,i); }
                    i=i+1;
                }
                intrinsic_SpanWrite(ready,int32,cast<int32>(1));
            }
            return dir;
        }
'''+anchor)
    buckets=buckets.replace('uint64 directory=this.directory();','uint64 directory=this.logicalDirectory();')
    # A copy has its own mark column and can recreate its index. No uninitialized
    # or stale inverse-directory entries are copied, even on partial failure.
    buckets=replace(buckets,'            intrinsic_SpanClone(out.markAt(0),this.markAt(0),cast<uint64>(this.limit+this.cap)*4);',
                    '''            intrinsic_SpanWrite(newHeader+12,int32,cast<int32>(0));
            intrinsic_SpanClone(out.markAt(0),this.markAt(0),cast<uint64>(this.limit)*4);''')
    return facade,buckets
