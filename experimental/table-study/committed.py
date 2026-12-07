# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Specialize the existing Boost first-candidate walk for in-place consumers."""
from pathlib import Path

HERE=Path(__file__).resolve().parent
KINDS=("linear","compact","spread","balanced")


def sequence_hash(template,once):
    # Never materialize an earlier string operand merely to compute the hash
    # passed as a later operand. Record queries remain views and hash once.
    for call in ['return this.lookupRow(key,hash_value(key))!=0;',
                 'uint64 addr=this.lookupRow(key,hash_value(key));']:
        declare='uint64 hash=hash_value(key); '
        template=once(template,call,declare+call.replace('hash_value(key)','hash'))

    return template


def install(template, topology, kind, once):
    # The single-block candidates start here. Balanced supplies its own record
    # storage below. Forward rows preserve clone order.
    # Narrow rows can alternatively be indexed backwards from the control base.
    forward=kind=="linear"
    origin=('return data;' if forward else 'if (this.width()<=8) { return tags; } return data;')
    body=('' if forward else 'if (this.width()<=8) { return base-(group+1)*15*this.width(); } ')+ 'return intrinsic_SpanOffset(base,group*15,this.width());'
    topology=once(topology,'private uint64 payloadGroup(uint64 tags,uint64 group) { return tags-(group+1)*15*this.width(); }',
                  'private uint64 origin(uint64 data,uint64 tags) { '+origin+' }\n    private uint64 payloadGroup(uint64 base,uint64 group) { '+body+' }')
    if kind=="balanced":
        start=topology.index("    private uint64 controls(")
        end=topology.index("    private uint64 address(", start)
        topology=topology[:start]+(HERE/"owned-storage.clyth").read_text()+topology[end:]
    topology=topology.replace('this.payloadGroup(this.tags,','this.payloadGroup(this.origin(this.data,this.tags),')
    topology=once(topology,'this.payloadGroup(tags,group),','this.payloadGroup(this.origin(data,tags),group),')

    template=sequence_hash(template,once)

    # Keep the comparison and the consumer in one basic-block region. Only
    # the slow continuation returns a nullable address or slot. Use the same
    # probe body for all consumers so their matching and overflow rules agree.
    start=topology.index('    private uint64 firstCandidate(')
    stop=topology.index('    private uint64 groupedRow(',start)
    walk=topology[start:stop]
    before='if (slotResult) { return group*16+cast<uint64>(lane)+1; }\n                return row;'
    def consumer(signature, action, slow):
        method=once(walk,'private uint64 firstCandidate(Q key,uint64 hash,bool slotResult)',signature)
        method=once(method,before,action)
        method=once(method,'return 0;', 'return false;')
        return once(method,'return this.furtherRows(key,hash,cast<int32>(group),this.cap/16,matched,ctrl,slotResult);',slow)
    action='this.eraseAt(row,ctrl,lane,hash); return true;'
    slow='''uint64 encoded=this.furtherRows(key,hash,cast<int32>(group),this.cap/16,matched,ctrl,true);
        if (encoded==0) { return false; }
        int32 slot=cast<int32>(encoded-1);
        this.eraseAt(this.address(this.data,this.tags,slot),this.controls(this.tags,cast<uint64>(cast<uint32>(slot)/16)),bit_and(slot,15),hash);
        return true;'''
    erase=consumer('private bool eraseDirect(Q key)',action,slow)
    erase=once(erase,'intrinsic_InlineBody();','intrinsic_InlineBody(); uint64 hash=hash_value(key);')
    erase+="""    bool remove(Q key) {
        intrinsic_InlineBody();
        intrinsic_for_owned(K) { return this.removeWithHooks(key); }
        intrinsic_for_plain(K) {
            intrinsic_for_owned(V) { return this.removeWithHooks(key); }
            intrinsic_for_plain(V) { return this.eraseDirect(key); }
        }
    }
"""
    if kind=="balanced":
        # A certified projected key has native equality, fieldwise copies and
        # no user destructor. Only then can its first matched row stay live
        # through erase. Unknown key or value hooks keep slot-based cleanup.
        erase=once(erase,"intrinsic_for_owned(K) { return this.removeWithHooks(key); }", """intrinsic_for_owned(K) {
            if (intrinsic_KeyNeedsHash(K)) { return this.removeWithHooks(key); }
            intrinsic_for_owned(V) { if (!intrinsic_FieldwiseCopy(V)) { return this.removeWithHooks(key); } }
            return this.eraseDirect(key);
        }""")
    a=template.index('    bool remove(Q key)')
    b=template.index('    private void release()',a)
    previous=template[a:b].replace('bool remove(Q key)','private bool removeWithHooks(Q key)')
    template=template[:a]+previous+erase+'''    private void eraseAt(uint64 row,uint64 ctrl,int32 lane,uint64 hash) {
        this.dropRow(row,true);
        if (bit_and(intrinsic_SpanLoad(ctrl+15,uint8),this.overflowMask(hash))!=0) { this.limit=this.limit-1; }
        intrinsic_SpanWrite(ctrl+cast<uint64>(lane),uint8,cast<uint8>(0)); this.count=this.count-1;
    }
'''+template[b:]
    a=template.index('                uint64 row=this.lookupRow(key,hash);')
    b=template.index('            intrinsic_for_owned(V)',a)
    previous=template[a:b].rsplit("            }",1)[0]
    # Insertion may allocate; on a hit construct the independent replacement
    # before dropping the old value, including for dynamic strings.
    commit='if (replace) { V fresh=value; intrinsic_SpanDrop(row,V); intrinsic_SpanPlace(row,fresh); } return true;'
    slow='''uint64 row=this.furtherRows(key,hash,cast<int32>(group),this.cap/16,matched,ctrl,false);
        if (row==0) { return false; } '''+commit
    place=consumer('private bool applyHit(Q key,uint64 hash,V value,bool replace)',commit,slow)
    template=template[:a]+"                intrinsic_for_owned(K) {\n"+previous+"                }\n                intrinsic_for_plain(K) { if (this.applyHit(key,hash,value,replace)) { return false; } }\n            }\n"+template[b:]
    template=once(template,'        V get(Q key)', '        intrinsic_for_plain(V) {\n'+place+'        }\n        V get(Q key)')
    # Match the public reduction contract. Only checked scalar callbacks can
    # visit these rows; preserve traversal order and propagate a callback failure.
    for item,target,offset in (("K","reduceKeys","+this.keyOffset()"),("V","reduceValues","")):
        start=template.index("int32 i=0; while (i<this.cap)",template.index(" "+target+"("))
        stop=template.index("return initial;",start)
        loop="""int32 base=0;
            while (base<this.cap) {
                uint64 ctrl=this.controls(this.tags,cast<uint64>(cast<uint32>(base)/16));
                uint32 lanes=bit_and(bit_xor(intrinsic_MatchAlignedPattern16(ctrl,cast<uint32>(0)),32767),32767);
                while (lanes!=0) {
                    int32 i=base+intrinsic_LowestLane(lanes);
                    initial=step(initial,intrinsic_SpanLoad(this.address(this.data,this.tags,i)OFFSET,ITEM));
                    lanes=bit_and(lanes,lanes-1);
                }
                base=base+16;
            } """
        template=template[:start]+loop.replace("OFFSET",offset).replace("ITEM",item)+template[stop:]
    return template,topology
