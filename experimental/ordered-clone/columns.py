# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT AND BSL-1.0
# SPDX-FileCopyrightText: Jackson L. Allan, copyright (c) 2022–2025 (LICENSE); 2022–2024 (cc.h)
# Provenance (cc): Uses the CC-derived key/value row and independent publication layout. Clone ordering, domain certification and construction are original Clyth work.
# SPDX-FileCopyrightText: Copyright 2022-2025 Joaquin M Lopez Munoz.
# SPDX-FileCopyrightText: Copyright 2023 Christian Mazakas.
# SPDX-FileCopyrightText: Copyright 2024 Braden Ganetsky.
# Provenance (tables-boost-unordered): Uses the Boost-derived group15 controls, slot layout, probing and erasure. The clone-local storage policy and address proofs are original Clyth work.
# See ExternalLicenses.json for revisions, original notices and license texts.
"""Separate values from permutation marks without growing either allocation."""
from table import replace

def columns(s):
    a=s.index('        private uint64 directory()')
    b=s.index('        private void restoreRows()',a)
    old=s[a:b]
    # All restoration code after this region expects canonical stride and in-row marks.
    dense=old.replace('this.ordinalRow(','this.valueAt(').replace('out.ordinalRow(','out.valueAt(')
    dense=replace(dense,'return this.valueAt(cast<uint64>(this.limit));','return this.ordinalRow(cast<uint64>(this.limit))+cast<uint64>(this.limit)*4;')
    dense=dense.replace('row+this.keyOffset(),int32','this.markAt(ordinal),int32',1)
    dense=replace(dense,'uint64 marker=row+this.keyOffset();','uint64 marker=this.markAt((row-this.data)/this.valueWidth());')
    dense=replace(dense,'intrinsic_SpanLoad(row+this.keyOffset(),int32)>0','intrinsic_SpanLoad(this.markAt(cast<uint64>(i)),int32)>0')
    dense=replace(dense,'cast<uint64>(extent)*this.width()+cast<uint64>(this.cap)*4+16','cast<uint64>(extent)*(this.width()+4)+cast<uint64>(this.cap)*4+16')
    dense=replace(dense,'intrinsic_SpanZero(out.data,cast<uint64>(extent)*this.width());','intrinsic_SpanZero(out.markAt(0),cast<uint64>(extent)*4);')
    dense=replace(dense,'intrinsic_SpanWrite(row+this.keyOffset(),int32,-1-s);','intrinsic_SpanWrite(out.markAt(ordinal),int32,-1-s);')
    dense=dense.replace('row+this.keyOffset(),int32','this.markAt(cast<uint64>(i)),int32')
    dense=replace(dense,'intrinsic_SpanClone(out.data,this.data,cast<uint64>(this.limit)*this.width()+cast<uint64>(this.cap)*4);','''intrinsic_SpanClone(out.data,this.data,cast<uint64>(this.limit)*this.valueWidth());
            intrinsic_SpanClone(out.markAt(0),this.markAt(0),cast<uint64>(this.limit+this.cap)*4);''')
    dense=replace(dense,'uint64 marker=out.valueAt(cast<uint64>(i))+this.keyOffset();','uint64 marker=out.markAt(cast<uint64>(i));')
    s=s[:a]+'''        private uint64 valueAt(uint64 i) { return intrinsic_SpanOffset(this.data,i,this.valueWidth()); }
        private uint64 markAt(uint64 i) { return this.ordinalRow(cast<uint64>(this.limit))+i*4; }
'''+dense+s[b:]
    s=replace(s,'            int32 extent=this.limit;','''            int32 extent=this.limit;
            int32 n=extent;
            while (n>0) {
                n=n-1; uint64 dest=this.ordinalRow(cast<uint64>(n));
                int32 marker=intrinsic_SpanLoad(this.markAt(cast<uint64>(n)),int32);
                if (marker>0) { intrinsic_SpanCopy(dest,this.valueAt(cast<uint64>(n)),this.valueWidth()); }
                intrinsic_SpanWrite(dest+this.keyOffset(),int32,marker);
            }''')
    return replace(s,'intrinsic_ValueCopy(this.ordinalRow(cast<uint64>(i)),V)','intrinsic_ValueCopy(this.valueAt(cast<uint64>(i)),V)')
