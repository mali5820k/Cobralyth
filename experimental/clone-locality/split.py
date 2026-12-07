# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND BSL-1.0
# SPDX-FileCopyrightText: Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)
# Provenance (cc): Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
# SPDX-FileCopyrightText: Copyright 2022-2025 Joaquin M Lopez Munoz.
# SPDX-FileCopyrightText: Copyright 2023 Christian Mazakas.
# SPDX-FileCopyrightText: Copyright 2024 Braden Ganetsky.
# Provenance (tables-boost-unordered): Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
# See ExternalLicenses.json for revisions, original notices and license texts.
"""Separate verified compact-table operations at the API boundary."""
from table import replace

def separate(s):
    guard='intrinsic_for_integer(K) { intrinsic_for_owned(V) { if (this.packExtent!=0) { '
    def entry(marker,body):
        nonlocal s
        s=replace(s,marker,marker+'\n            '+guard+body+' } } }')
    entry('V get(Q key) {','return this.domainGet(key);')
    entry('V transfer(Q key) {','return this.domainExtract(key);')
    entry('bool contains(Q key) {\n        intrinsic_InlineBody();','return this.domainSlot(key)>=0;')
    entry('bool place(Q key,intrinsic_for_plain(V) { V } intrinsic_for_owned(V) { view<V> } value,bool replace) {\n            intrinsic_InlineBody();','return this.domainPlace(key,value,replace);')
    entry('bool remove(Q key) {\n        intrinsic_InlineBody();','return this.domainRemove(key);')
    methods='''
        private int32 domainSlot(Q key) {
            intrinsic_InlineBody();
            int32 s=this.knownPackedSlot(key); if (s>=0) { return s; }
            uint64 word=cast<uint64>(key);
            return this.find(key,this.packedHash(word,tableScalarMix(word)));
        }
        private V domainGet(Q key) {
            int32 s=this.domainSlot(key); uint64 row=0;
            if (s>=0) { row=this.address(this.data,this.tags,s); }
            return intrinsic_ValueCopy(row,V);
        }
        private V domainExtract(Q key) {
            int32 s=this.domainSlot(key); uint64 row=0;
            if (s>=0) { row=this.address(this.data,this.tags,s); }
            V result=intrinsic_ValueExtract(row,V); this.dropRow(row,false);
            this.erase(s); this.count=this.count-1; return result;
        }
        private bool domainPlace(Q key,view<V> value,bool replace) {
            intrinsic_OutlineBody(); int32 s=this.domainSlot(key);
            if (s>=0) {
                if (replace) {
                    V fresh=value;
                    intrinsic_ValueReplace(this.address(this.data,this.tags,s),fresh);
                } return false;
            }
            uint64 word=cast<uint64>(key);
            return this.insertMissing(key,value,this.packedHash(word,tableScalarMix(word)));
        }
        private bool domainRemove(Q key) {
            int32 s=this.domainSlot(key); if (s<0) { return false; }
            uint8 tag=this.fingerprintFromSlot(s);
            this.dropRow(this.address(this.data,this.tags,s),true);
            this.eraseMatched(s,tag); this.count=this.count-1; return true;
        }
        // Reordering a clone built in an unrelated order can scatter its reads.
        // Test a few adjacent logical keys before committing to the layout.
        // This only selects layout. stageByDomain still verifies every key.
        private bool neighborsNear(uint64 stride) {
            int32 g=0; int32 seen=0; int32 near=0;
            while (g<this.cap/16 && seen<12) {
                uint32 live=bit_and(bit_xor(intrinsic_MatchBytes16(this.tags+cast<uint64>(g)*16,cast<uint8>(0)),32767),32767);
                while (live!=0 && seen<12) {
                    int32 slot=g*16+intrinsic_LowestLane(live);
                    uint64 row=this.address(this.data,this.tags,slot);
                    uint64 first=cast<uint64>(intrinsic_SpanLoad(row+this.keyOffset(),K));
                    K next=cast<K>(first+stride);
                    uint64 other=this.lookupRow(next,this.queryHash(next));
                    if (other!=0) {
                        uint64 a=intrinsic_CopyLocalityAddress(row,V); uint64 b=intrinsic_CopyLocalityAddress(other,V);
                        if (a>b) { uint64 swap=a; a=b; b=swap; }
                        if (b-a<4096) { near=near+1; }
                    }
                    seen=seen+1; live=bit_and(live,live-1);
                } g=g+1;
            } return near>=8;
        }
'''
    s=replace(s,'        private uint64 packedHash',methods+'        private uint64 packedHash')
    return replace(s,'if (bits>=slots) { return false; }','if (bits>=slots) { return false; } if (!this.neighborsNear(stride)) { return false; }')
