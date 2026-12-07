# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND BSL-1.0
# SPDX-FileCopyrightText: Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)
# Provenance (cc): The existing CC-derived key/value row layout and independent payload acquisition are the starting point for the copy candidates. The slot journal, packed-row directory and rollback cursor are original Clyth implementations.
# SPDX-FileCopyrightText: Copyright 2022-2025 Joaquin M Lopez Munoz.
# SPDX-FileCopyrightText: Copyright 2023 Christian Mazakas.
# SPDX-FileCopyrightText: Copyright 2024 Braden Ganetsky.
# Provenance (tables-boost-unordered): Adaptations of group15 first-candidate probing, cached controls, slot erasure, copy of the grouped control array, and recover_slot anti-drift subtraction. Clyth implements the owned-key membership leaf, native row rollback, and clone ordering.
# See ExternalLicenses.json for revisions, original notices and license texts.
# The group/lane probe, row publication and release sites extend the Clyth port
# of boostorg/unordered 11e05a3c4c449a46819f0030e7d105fbc154d476, foa/core.hpp.
# Original Clyth dense relative directory, per-row rollback and compiler work use MIT.
# Full terms in stdlib/collections/licenses/BOOST-LICENSE.txt and ExternalLicenses.json.
from pathlib import Path
from table import replace

def transform(lane,name,s):
    if name!='collections/buckets.clyth':return s
    if lane=='packed':return packed_counts(transform('qualified',name,s))
    if lane=='spread':
        s=transform('tile8',name,s)
        old='intrinsic_ShiftRight64(hash,cast<uint64>(this.groupShift))'
        if s.count(old)!=4:raise ValueError('unexpected number of group projections')
        s=s.replace(old,'this.homeGroup(hash)')
        at='    private int32 groupShift;'
        return replace(s,at,at+"""
    private uint64 homeGroup(uint64 hash) {
        uint64 shift=cast<uint64>(this.groupShift);
        uint64 group=intrinsic_ShiftRight64(hash,shift);
        intrinsic_for_integer(K) { intrinsic_for_owned(V) { if (intrinsic_FieldwiseCopy(V)) {
            uint64 extent=intrinsic_ShiftRight64(cast<uint64>(0)-1,shift);
            group=bit_xor(group,bit_and(bit_and(hash,3),extent));
        } } }
        return group;
    }""")
    if lane in ('tile4','tile8','tile16'):
        width=int(lane[4:]);bits=width.bit_length()-1
        # Multiplication by an odd number and the two xor-shifts are
        # permutations of the block identifier. Salt the low lane bits with
        # the block; the full 64-bit internal mapping stays bijective.
        helper=f'''    private uint64 positionWord(uint64 word) {{
        intrinsic_for_owned(V) {{ if (intrinsic_FieldwiseCopy(V)) {{
            uint64 block=intrinsic_ShiftRight64(word,{bits});
            block=bit_xor(block,intrinsic_ShiftRight64(block,32));
            uint64 p=block*cast<uint64>(11400714819323198485);
            uint64 masked=bit_and(p,intrinsic_ShiftRight64(cast<uint64>(0)-1,{bits}));
            uint64 mixed=bit_xor(masked,intrinsic_ShiftRight64(masked,29));
            return bit_or(mixed*{width},bit_and(bit_xor(word,intrinsic_ShiftRight64(mixed,31)),{width-1}));
        }} }}
        return tableScalarMix(word);
    }}
'''
        s=replace(s,'    private uint64 queryHash',helper+'    private uint64 queryHash')
        s=replace(s,'tableScalarMix(cast<uint64>(key))','this.positionWord(cast<uint64>(key))')
        return replace(s,'tableScalarMix(cast<uint64>(intrinsic_SpanLoad(addr,K)))','this.positionWord(cast<uint64>(intrinsic_SpanLoad(addr,K)))')
    if lane in ('tag','erase','write','selected','bit','steady','sparse','portfolio'):
        # The side effect touches one occupancy byte. Arbitrary SpanWrite remains untyped.
        s=replace(s,'intrinsic_SpanWrite(ctrl+cast<uint64>(lane),uint8,cast<uint8>(0)); this.count',
            'intrinsic_TagWrite(ctrl,cast<uint64>(lane),cast<uint8>(0),uint8); this.count')
    if lane in ('member','equal','leaf','commit','selected','bit','steady','sparse','portfolio','qualified'):
        # Keep one non-inlined membership leaf in the refined candidate. Other
        # hot phases of the caller then have an independent register allocation.
        marker='intrinsic_OutlineBody();' if lane in ('leaf','commit','selected','bit','steady','sparse','portfolio','qualified') else 'intrinsic_InlineBody();'
        s=replace(s,'    bool contains(Q key) {',f'''    private bool projectedContains(Q key,uint64 h) {{
        {marker} return this.firstCandidate(key,h,false)!=0;
    }}
    bool contains(Q key) {{''')
        s=replace(s,'intrinsic_for_owned(K) { return this.find(key,this.queryHash(key))>=0; }','''intrinsic_for_owned(K) {
            uint64 h=this.queryHash(key);
            if (!intrinsic_KeyNeedsHash(K)) { return this.projectedContains(key,h); }
            return this.find(key,h)>=0;
        }''')
    if lane in ('commit','selected','bit','steady','sparse','portfolio','qualified'):
        s=replace(s,'private void eraseAt(uint64 row,uint64 ctrl,int32 lane,uint64 hash) {',
            'private void eraseAt(uint64 row,uint64 ctrl,int32 lane,uint64 hash) {\n        intrinsic_for_owned(K) { intrinsic_InlineBody(); }')
    if lane=='portfolio':s=streamed_clone(s)
    if lane in ('sparse','portfolio'):
        s=replace(s,'if (bit_and(intrinsic_SpanLoad(ctrl+15,uint8),this.overflowMask(hash))!=0) { this.limit=this.limit-1; }','uint64 flags=cast<uint64>(intrinsic_SpanLoad(ctrl+15,uint8)); if (flags!=0) { this.limit=this.limit-cast<int32>(bit_and(intrinsic_ShiftRight64(flags,bit_and(hash,7)),1)); }')
    if lane=='stream':return streamed_clone(s)
    if lane in ('bit','steady'):
        # Boost FOA recover_slot subtracts the overflow bit directly. Its
        # reduced fingerprint preserves modulo eight, including remapped 0/1.
        s=replace(s,'if (bit_and(intrinsic_SpanLoad(ctrl+15,uint8),this.overflowMask(hash))!=0) { this.limit=this.limit-1; }',
            'uint64 flags=cast<uint64>(intrinsic_SpanLoad(ctrl+15,uint8)); this.limit=this.limit-cast<int32>(bit_and(intrinsic_ShiftRight64(flags,bit_and(hash,7)),1));')
    if lane=='pages':return replace(s,'        this.stageLayout(out);',Path(__file__).with_name('local-copy.in').read_text()+'        this.stageLayout(out);')
    if lane in ('order','journal'):return ordered_clone(s,journal=lane=='journal')
    if lane!='dense':return s
    # Per-specialization descriptor fields. Each occupied slot contains a
    # relative offset to its sequenced row. Copying the block rebases every
    # offset without pointer fixups and permits rollback in any visit order.
    s=replace(s,'    private uint64 rowBytes', '''    intrinsic_for_owned(V) { intrinsic_for_integer(K) {
        private int32 rowTop;
        private int32 freeHead;
    } }
    private bool sequenced() {
        bool dense=false; intrinsic_for_owned(V) { intrinsic_for_integer(K) { dense=intrinsic_FieldwiseCopy(V); } }
        return dense;
    }
    private uint64 stride() { return tableAlign(this.width()+8,8); }
    private uint64 entry(uint64 directory,int32 cap,int32 ordinal) {
        return directory+cast<uint64>(cap)*8+cast<uint64>(ordinal)*this.stride();
    }
    private uint64 rowInGroup(uint64 base,int32 lane) {
        if (this.sequenced()) {
            uint64 cell=base+cast<uint64>(lane)*8;
            return cell+intrinsic_SpanLoad(cell,uint64);
        }
        return intrinsic_SpanOffset(base,cast<uint64>(lane),this.width());
    }
    private void bindRow(int32 slot) {
        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.sequenced()) {
            int32 ord=this.rowTop; uint64 e=0;
            if (this.freeHead==0) { this.rowTop=ord+1; e=this.entry(this.data,this.cap,ord); }
            else { ord=this.freeHead-1; e=this.entry(this.data,this.cap,ord); this.freeHead=intrinsic_SpanLoad(e+4,int32); }
            uint64 cell=this.data+cast<uint64>(slot)*8;
            intrinsic_SpanWrite(e,int32,slot);
            intrinsic_SpanWrite(e+4,int32,ord);
            intrinsic_SpanWrite(cell,uint64,(e+8)-cell);
        } } }
    }
    private void retireRow(uint64 row) {
        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.sequenced()) {
            uint64 e=row-8; int32 ordinal=intrinsic_SpanLoad(e+4,int32);
            intrinsic_SpanWrite(e,int32,-1); intrinsic_SpanWrite(e+4,int32,this.freeHead);
            this.freeHead=ordinal+1;
        } } }
    }
    private uint64 rowBytes''')
    s=replace(s,'return intrinsic_SpanOffset(base,group*15,this.width());','if (this.sequenced()) { return base+group*128; } return intrinsic_SpanOffset(base,group*15,this.width());')
    s=replace(s,'return tableAlign(this.rowBytes(capacity),16);','''if (this.sequenced()) { return cast<uint64>(capacity)*8+cast<uint64>(capacity-capacity/16)*this.stride(); }
        return tableAlign(this.rowBytes(capacity),16);''')
    s=replace(s,'this.tags=tags; this.data=block.data; block.data=0;','''this.tags=tags; this.data=block.data; block.data=0;
        intrinsic_for_owned(V) { intrinsic_for_integer(K) { this.rowTop=0; this.freeHead=0; } }''')
    s=replace(s,'return intrinsic_SpanOffset(this.payloadGroup(this.origin(data,tags),group),cast<uint64>(bit_and(i,15)),this.width());','return this.rowInGroup(this.payloadGroup(this.origin(data,tags),group),bit_and(i,15));')
    s=replace(s,'intrinsic_SpanOffset(this.payloadGroup(this.origin(this.data,this.tags),cast<uint64>(group)),cast<uint64>(lane),this.width())','this.rowInGroup(this.payloadGroup(this.origin(this.data,this.tags),cast<uint64>(group)),lane)')
    s=s.replace('uint64 row=intrinsic_SpanOffset(base,cast<uint64>(lane),this.width());','uint64 row=this.rowInGroup(base,lane);')
    s=replace(s,'                return base+lane;','                this.bindRow(base+lane); return base+lane;')
    s=replace(s,'        this.eraseMatched(i,this.fingerprintFromSlot(i));','        this.retireRow(this.address(this.data,this.tags,i)); this.eraseMatched(i,this.fingerprintFromSlot(i));')
    s=replace(s,'        this.eraseMatched(slot,this.fingerprint(hash));','        this.retireRow(this.address(this.data,this.tags,slot)); this.eraseMatched(slot,this.fingerprint(hash));')
    s=replace(s,'        this.dropRow(row,true);\n        if (bit_and','        this.dropRow(row,true); this.retireRow(row);\n        if (bit_and')
    s=replace(s,'        this.stageLayout(out);','''        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.sequenced()) {
            out.allocateBlocks(this.cap,true);
            out.cap=this.cap;
            uint64 used=cast<uint64>(this.cap)*8+cast<uint64>(this.rowTop)*this.stride();
            intrinsic_SpanClone(out.data,this.data,used);
            int32 ord=0;
            while (ord<this.rowTop) {
                uint64 e=out.entry(out.data,out.cap,ord);
                int32 slot=intrinsic_SpanLoad(e,int32);
                if (slot>=0) {
                    V fresh=intrinsic_ValueCopy(e+8,V);
                    intrinsic_ValuePlace(e+8,fresh);
                    intrinsic_SpanWrite(out.tags+cast<uint64>(slot),uint8,this.fingerprintFromSlot(slot));
                }
                ord=ord+1;
            }
            intrinsic_SpanClone(out.tags,this.tags,cast<uint64>(this.cap));
            out.rowTop=this.rowTop; out.freeHead=this.freeHead;
            out.groupShift=this.groupShift; out.count=this.count; out.limit=this.limit;
            return;
        } } }
        this.stageLayout(out);''')
    return s

def ordered_clone(s, *, journal):
    # Two int32 arrays in the existing payload allocation. Hot lookups still
    # read the key/value at the original address without a directory traversal.
    s=replace(s,'    private uint64 rowBytes','''    intrinsic_for_owned(V) { intrinsic_for_integer(K) {
        private int32 orderTop; private int32 orderFree;
    } }
    private bool orderedCopy() {
        bool ok=false; intrinsic_for_owned(V) { intrinsic_for_integer(K) { ok=intrinsic_FieldwiseCopy(V); } } return ok;
    }
    private uint64 orderData() { return this.data+tableAlign(this.rowBytes(this.cap),16); }
    private void rememberSlot(int32 i) {
        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.orderedCopy()) {
            uint64 base=this.orderData(); int32 o=this.orderTop;
            if (this.orderFree==0) { this.orderTop=o+1; }
            else { o=this.orderFree-1; this.orderFree= -1-intrinsic_SpanLoad(base+cast<uint64>(o)*4,int32); }
            intrinsic_SpanWrite(base+cast<uint64>(o)*4,int32,i);
            intrinsic_SpanWrite(base+cast<uint64>(this.cap+i)*4,int32,o);
        } } }
    }
    private void forgetSlot(int32 i) {
        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.orderedCopy()) {
            uint64 base=this.orderData();
            int32 o=intrinsic_SpanLoad(base+cast<uint64>(this.cap+i)*4,int32);
            intrinsic_SpanWrite(base+cast<uint64>(o)*4,int32,-1-this.orderFree); this.orderFree=o+1;
        } } }
    }
    private uint64 rowBytes''')
    s=replace(s,'return tableAlign(this.rowBytes(capacity),16);','uint64 bytes=tableAlign(this.rowBytes(capacity),16); if (this.orderedCopy()) { bytes=bytes+cast<uint64>(capacity)*8; } return bytes;')
    s=replace(s,'this.tags=tags; this.data=block.data; block.data=0;','this.tags=tags; this.data=block.data; block.data=0; intrinsic_for_owned(V) { intrinsic_for_integer(K) { this.orderTop=0; this.orderFree=0; } }')
    s=replace(s,'                return base+lane;','                this.rememberSlot(base+lane); return base+lane;')
    s=replace(s,'        this.eraseMatched(i,this.fingerprintFromSlot(i));','        this.forgetSlot(i); this.eraseMatched(i,this.fingerprintFromSlot(i));')
    s=replace(s,'        this.eraseMatched(slot,this.fingerprint(hash));','        this.forgetSlot(slot); this.eraseMatched(slot,this.fingerprint(hash));')
    # For an owned V the public remove takes removeWithHooks. eraseDirect is
    # still defined, so keep the side index correct there as well.
    s=replace(s,'        this.dropRow(row,true);\n        if (bit_and','        if (this.orderedCopy()) { this.forgetSlot(cast<int32>(ctrl-this.tags)+lane); } this.dropRow(row,true);\n        if (bit_and')
    s=replace(s,'        this.stageLayout(out);','''        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.orderedCopy()) {
            out.allocateBlocks(this.cap,true); out.cap=this.cap;
            intrinsic_SpanClone(out.data,this.data,this.payloadBytes(this.cap));
            int32 o=0; uint64 order=this.orderData();
            while (o<this.orderTop) {
                int32 i=intrinsic_SpanLoad(order+cast<uint64>(o)*4,int32);
                if (i>=0) {
                    uint64 row=out.address(out.data,out.tags,i);
                    V v=intrinsic_ValueCopy(row,V); intrinsic_ValuePlace(row,v);
                    intrinsic_SpanWrite(out.tags+cast<uint64>(i),uint8,this.fingerprintFromSlot(i));
                }
                o=o+1;
            }
            intrinsic_SpanClone(out.tags,this.tags,cast<uint64>(this.cap));
            out.orderTop=this.orderTop; out.orderFree=this.orderFree;
            out.count=this.count; out.groupShift=this.groupShift; out.limit=this.limit; return;
        } } }
        this.stageLayout(out);''')
    if journal:
        s=replace(s,'private int32 orderTop; private int32 orderFree;', 'private int32 orderTop;')
        s=replace(s,"this.orderTop=0; this.orderFree=0;", "this.orderTop=0;")
        s=replace(s,"bytes=bytes+cast<uint64>(capacity)*8;", "bytes=bytes+cast<uint64>(capacity-capacity/16)*4;")
        a=s.index('            uint64 base=this.orderData(); int32 o=this.orderTop;')
        b=s.index('        } } }',a)
        s=s[:a]+"""            int32 o=this.orderTop;
            if (o>=0) {
                intrinsic_SpanWrite(this.orderData()+cast<uint64>(o)*4,int32,i);
                this.orderTop=o+1;
            }
"""+s[b:]
        a=s.index('            uint64 base=this.orderData();',s.index('private void forgetSlot'))
        b=s.index('        } } }',a)
        s=s[:a]+"            this.orderTop= -1;\n"+s[b:]
        s=replace(s,'if (this.orderedCopy()) {\n            out.allocateBlocks', 'if (this.orderedCopy() && this.orderTop>=0) {\n            out.allocateBlocks')
        s=replace(s,'intrinsic_SpanClone(out.data,this.data,this.payloadBytes(this.cap));','intrinsic_SpanClone(out.data,this.data,tableAlign(this.rowBytes(this.cap),16)+cast<uint64>(this.orderTop)*4);')
        s=replace(s,'out.orderTop=this.orderTop; out.orderFree=this.orderFree;', 'out.orderTop=this.orderTop;')
        s=replace(s,'this.stageLayout(out);','this.stageLayout(out); intrinsic_for_owned(V) { intrinsic_for_integer(K) { out.orderTop= -1; } }')
    return s

def streamed_clone(s):
    """Use the committed count as the append ordinal. Only a partial clone needs a rollback cursor."""
    s=ordered_clone(s,journal=True)
    # Define the pure address helper after its size dependency so cleanup
    # sees its established non-throwing contract.
    order='    private uint64 orderData() { return this.data+tableAlign(this.rowBytes(this.cap),16); }'
    s=replace(s,order,'')
    s=replace(s,'    private uint64 metaBytes',order+'\n    private uint64 metaBytes')
    a=s.index('private void rememberSlot')
    b=s.index('    private void forgetSlot',a)
    s=s[:a]+'''private void rememberSlot(int32 slot,int32 ordinal) {
        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.orderedCopy()) {
            intrinsic_SpanWrite(this.orderData()+cast<uint64>(ordinal)*4,int32,slot);
        } } }
    }
'''+s[b:]
    s=replace(s,'this.rememberSlot(base+lane); return base+lane;', 'return base+lane;')
    s=replace(s,'            this.count=this.count+1; return true;\n        }\n        intrinsic_for_plain(V) {',
        '            this.rememberSlot(slot,this.count); this.count=this.count+1; return true;\n        }\n        intrinsic_for_plain(V) {')
    s=replace(s,'int32 i=0; while (i<oldCap)', 'int32 ordinal=0; int32 i=0; while (i<oldCap)')
    s=replace(s,'int32 slot=this.claim(hash); if (tracked==i)', '''int32 slot=this.claim(hash);
                this.rememberSlot(slot,ordinal); ordinal=ordinal+1; if (tracked==i)''')
    s=replace(s,'                out.count=out.count+1;', '                out.rememberSlot(slot,out.count); out.count=out.count+1;')
    a=s.index('            out.allocateBlocks(this.cap,true); out.cap=this.cap;',s.index('if (this.orderedCopy() && this.orderTop>=0)'))
    b=s.index('            out.count=this.count;',a)
    s=s[:a]+'''            out.allocateBlocks(this.cap,false); out.cap=this.cap; out.orderTop= -2;
            intrinsic_SpanClone(out.tags,this.tags,cast<uint64>(this.cap));
            intrinsic_SpanClone(out.data,this.data,tableAlign(this.rowBytes(this.cap),16)+cast<uint64>(this.count)*4);
            int32 o=0; uint64 order=out.orderData();
            while (o<this.count) {
                int32 slot=intrinsic_SpanLoad(order+cast<uint64>(o)*4,int32);
                uint64 row=out.address(out.data,out.tags,slot);
                V value=intrinsic_ValueCopy(row,V); intrinsic_ValuePlace(row,value);
                o=o+1; out.count=o;
            }
            out.orderTop=0;
'''+s[b:]
    s=replace(s,'    private void release() {','''    private void release() {
        intrinsic_for_owned(V) { intrinsic_for_integer(K) { if (this.orderedCopy() && this.orderTop== -2) {
            int32 o=0; uint64 order=this.orderData();
            while (o<this.count) {
                int32 slot=intrinsic_SpanLoad(order+cast<uint64>(o)*4,int32);
                this.dropRow(this.address(this.data,this.tags,slot),true); o=o+1;
            }
            this.cap=0; this.orderTop=0;
        } } }''')
    return s

def packed_counts(s):
    """Combine two committed counters in an unsigned word. Both halves stay below 2^31."""
    s=replace(s,'    private int32 count;', '    private uint64 tally;')
    s=replace(s,'    private int32 limit;', '')
    s=replace(s,'int32 size() { return this.count; }','''int32 size() { return cast<int32>(cast<uint32>(this.tally)); }
    private int32 maxLoad() { return cast<int32>(intrinsic_ShiftRight64(this.tally,32)); }
    private void debit(uint8 flags,uint64 hash) {
        uint64 drift=bit_and(intrinsic_ShiftRight64(cast<uint64>(flags),bit_and(hash,7)),1);
        this.tally=this.tally-(1+drift*4294967296);
    }''')
    s=replace(s,'this.limit=this.occupancyLimit(this.cap);','this.tally=bit_or(bit_and(this.tally,4294967295),cast<uint64>(this.occupancyLimit(this.cap))*4294967296);')
    s=replace(s,'if(bit_and(flags,this.overflowMask(cast<uint64>(tag)))!=0) { this.limit=this.limit-1; }','this.debit(flags,cast<uint64>(tag));')
    s=replace(s,'if (bit_and(intrinsic_SpanLoad(ctrl+15,uint8),this.overflowMask(hash))!=0) { this.limit=this.limit-1; }','this.debit(intrinsic_SpanLoad(ctrl+15,uint8),hash);')
    s=s.replace(' this.count=this.count-1;','')
    s=s.replace('this.count=this.count+1;','this.tally=this.tally+1;')
    s=s.replace('out.count=out.count+1;','out.tally=out.tally+1;')
    s=replace(s,'this.count=0; this.limit=0;', 'this.tally=0;')
    s=replace(s,'out.limit=this.limit; out.groupShift=this.groupShift; out.count=this.count;', 'out.tally=this.tally; out.groupShift=this.groupShift;')
    return s.replace('this.count','this.size()').replace('this.limit','this.maxLoad()')
