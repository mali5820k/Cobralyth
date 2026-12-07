# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Assemble private group15 layout variants from the existing provider methods."""
from pathlib import Path
import committed

HERE=Path(__file__).resolve().parent

def once(text,old,new):
    if text.count(old)!=1:
        raise ValueError("expected one layout insertion point: "+old)
    return text.replace(old,new)

def compiler_source(name, text):
    if name=="llvm.clyth":
        return once(text,'    emitText("@span.empty.tag =', '    emitText("@span.zeros32 = private constant [32 x i8] zeroinitializer, align 16\\n");\n    emitText("@span.empty.tag =')
    if name!="native_spans.clyth":
        return text
    text=once(text,'if (named(n,"intrinsic_SpanWidth"))','''if (named(n,"intrinsic_ZeroSpan32")) { return 39; }
    if (named(n,"intrinsic_MatchAlignedPattern16")) { return 40; }
    if (named(n,"intrinsic_MemberAddress")) { return 41; }
    if (named(n,"intrinsic_SpanWidth"))''')
    text=once(text,'bool observesSpan(int32 op) {','bool observesSpan(int32 op) {\n    if (op>=39 && op<=41) { return true; }')
    text=once(text,'if (op==14) {','''if (op==39) {
        need(41); int32 id=fresh(); result(id); emitText("ptrtoint ptr @span.zeros32 to i64\\n");
        currentType=wide; return id;
    }
    if (op==14) {''')
    text=once(text,'if (op==34 || op==37)', 'if (op==34 || op==37 || op==40)')
    text=once(text,'if (op==37) {','if (op==37 || op==40) {')
    text=once(text,'reg(p); emitText(",align 1\\n");\n        int32 first=', 'reg(p); if (op==40) { emitText(",align 16\\n"); } else { emitText(",align 1\\n"); }\n        int32 first=')
    return once(text,'if (op==13) {','''if (op==41) {
        int32 offset=spanWord(); need(41);
        // Member projection takes a live record base. Occupied lanes obtain
        // it from a committed native backing, including for interior rows.
        int32 live=fresh(); result(live); emitText("icmp ne ptr "); reg(p); emitText(",null\\n");
        emitText("  call void @llvm.assume(i1 "); reg(live); emitText(")\\n");
        int32 address=fresh(); result(address);
        emitText("getelementptr inbounds i8,ptr "); reg(p); emitText(",i64 "); reg(offset); emitText("\\n");
        int32 id=fresh(); result(id); emitText("ptrtoint ptr "); reg(address); emitText(" to i64\\n");
        currentType=wide; return id;
    }
    if (op==13) {''')

def table_source(template, topology, layout):
    # Empty descriptors point to two read-only control groups. Both possible
    # high-bit positions exist; clearing and replacing skip the sentinel free.
    topology=once(topology,'private int32 limit;', '''private int32 limit;
    constructor() { this.tags=intrinsic_ZeroSpan32(); this.groupShift=63; }''')
    first=topology.index('    private uint64 groupedRow(')
    last=topology.index('    private int32 claim(',first)
    topology=topology[:first]+(HERE/'layout-probe.clyth').read_text()+'''
    private uint64 groupedRow(Q key,uint64 hash) {
        intrinsic_InlineBody();
        intrinsic_for_plain(K) { return this.firstCandidate(key,hash,false); }
        intrinsic_for_owned(K) {
            int32 i=this.find(key,hash); if (i<0) { return 0; }
            return this.address(this.data,this.tags,i);
        }
    }
    private int32 groupedIndex(Q key,uint64 hash) {
        intrinsic_InlineBody();
        return cast<int32>(this.firstCandidate(key,hash,true))-1;
    }
'''+topology[last:]
    topology=topology.replace('this.tags+cast<uint64>(base);','this.controls(this.tags,cast<uint64>(group));')
    topology=topology.replace('this.tags+cast<uint64>(group*16);','this.controls(this.tags,cast<uint64>(group));')
    topology=topology.replace('intrinsic_SpanOffset(this.data,cast<uint64>(group)*15,this.width())','this.payloadGroup(this.data,cast<uint64>(group))')
    topology=once(topology,'intrinsic_SpanOffset(this.data,cast<uint64>(group*15+lane),this.width())','intrinsic_SpanOffset(this.payloadGroup(this.data,cast<uint64>(group)),cast<uint64>(lane),this.width())')
    topology=topology.replace('intrinsic_MatchPattern16(ctrl,','intrinsic_MatchAlignedPattern16(ctrl,')
    topology=once(topology,'private void erase(int32 i) {','private void erase(int32 i) {\n        this.eraseMatched(i,this.fingerprintFromSlot(i));\n    }\n    private void eraseMatched(int32 i,uint8 tag) {')
    topology=once(topology,'uint64 slot=this.tags+cast<uint64>(i);\n        uint8 tag=intrinsic_SpanLoad(slot,uint8);','uint64 ctrl=this.controls(this.tags,cast<uint64>(cast<uint32>(i)/16));\n        uint64 slot=ctrl+cast<uint64>(bit_and(i,15));')
    topology=once(topology,'this.tags+cast<uint64>(bit_or(i,15))','ctrl+15')
    start=topology.index('    private uint64 address('); end=topology.index('    private uint64 residentHash',start)
    storage="split" if layout=="sequenced" else "reverse" if layout in committed.KINDS else layout
    helpers=(HERE/(storage+'-storage.clyth')).read_text()
    topology=topology[:start]+helpers+'''
    private uint64 address(uint64 data,uint64 tags,int32 i) {
        uint64 group=cast<uint64>(cast<uint32>(i)/16);
        return intrinsic_SpanOffset(this.payloadGroup(data,group),cast<uint64>(bit_and(i,15)),this.width());
    }
    private bool live(uint64 tags,int32 i) {
        if (bit_and(i,15)==15) { return false; }
        return intrinsic_SpanLoad(this.controls(tags,cast<uint64>(cast<uint32>(i)/16))+cast<uint64>(bit_and(i,15)),uint8)!=0;
    }
    private uint8 fingerprintFromSlot(int32 i) {
        return intrinsic_SpanLoad(this.controls(this.tags,cast<uint64>(cast<uint32>(i)/16))+cast<uint64>(bit_and(i,15)),uint8);
    }
'''+topology[end:]
    start=template.index('        intrinsic_Block rows=');end=template.index('        this.cap=capacity;',start)
    template=template[:start]+'''        int32 oldCap=this.cap;
        uint64 oldData=this.data; uint64 oldTags=this.tags;
        this.allocateLayout(capacity);
'''+template[end:]
    template=once(template,'        return result;', '        this.freeLayout(oldData,oldTags);\n        return result;')
    template=once(template,'intrinsic_SpanFree(this.data); intrinsic_SpanFree(this.tags);','this.freeLayout(this.data,this.tags);')
    template=once(template,'this.data=0; this.tags=0;','this.data=0; this.tags=intrinsic_ZeroSpan32();')
    template=once(template,'uint64 addr=row+this.keyOffset();\n        intrinsic_for_plain(K) { return intrinsic_SpanEquals','uint64 addr=intrinsic_MemberAddress(row,this.keyOffset());\n        intrinsic_for_plain(K) { return intrinsic_SpanEquals')
    template=once(template,'int32 slot=this.find(key,hash_value(key)); if (slot<0) { return false; }','intrinsic_InlineBody(); uint64 hash=hash_value(key);\n        int32 slot=this.find(key,hash); if (slot<0) { return false; }')
    template=once(template,'this.erase(slot); this.count=this.count-1; return true;','this.eraseMatched(slot,this.fingerprint(hash)); this.count=this.count-1; return true;')
    template=once(template,'void cloneIntoEmpty(view<intrinsic_Buckets<K,Q,V,S>> out) {',(HERE/'layout-clone.clyth').read_text()+'\n    private void copyWithHooks(view<intrinsic_Buckets<K,Q,V,S>> out) {')
    if storage in ("cluster","reverse"):
        # These layouts can address a payload from the control directory.
        # A nonempty fingerprint match excludes the immutable empty controls.
        topology=topology.replace("this.payloadGroup(this.data,", "this.payloadGroup(this.tags,")
        topology=once(topology,"this.payloadGroup(data,group),","this.payloadGroup(tags,group),")
    if layout=="sequenced":
        return committed.sequence_hash(template,once),topology
    if layout in committed.KINDS:
        return committed.install(template,topology,layout,once)
    return template,topology
