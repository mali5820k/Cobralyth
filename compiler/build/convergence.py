# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare static ELF64 results conservatively, with explicit metadata attribution."""
import hashlib
from pathlib import Path
import struct

def fingerprint(path):
    data=Path(path).read_bytes()
    if len(data)<64 or data[:7]!=b'\x7fELF\x02\x01\x01':
        raise ValueError('expected little-endian ELF64')
    header=struct.unpack_from('<16sHHIQQQIHHHHHH',data)
    ident,kind,machine,version,entry,phoff,shoff,flags,ehsize,phsize,phnum,shsize,shnum,strindex=header
    if (kind,machine) not in ((2,62),(2,183)) or ehsize!=64 or phsize!=56 or shsize!=64 or not 0<strindex<shnum:
        raise ValueError('unsupported executable or ELF layout')
    def span(start,size):
        if start+size>len(data):
            raise ValueError('ELF range exceeds file')
        return data[start:start+size]
    def digest(blob):
        return hashlib.sha256(blob).hexdigest()
    sections=list(struct.iter_unpack('<IIQQQQIIQQ',span(shoff,shsize*shnum)))
    names=span(sections[strindex][4],sections[strindex][5])
    def section_name(index):
        start=sections[index][0]
        return names[start:names.index(b'\0',start)].decode('ascii')
    regions=[]
    metadata={}
    normalized=bytearray(data)
    # Section directory placement/count/name-table index describe non-loaded
    # metadata. Read and compare their actual referents separately below.
    normalized[40:48]=bytes(8)
    normalized[60:64]=bytes(4)
    programs=list(struct.iter_unpack('<IIQQQQQQ',span(phoff,phsize*phnum)))
    for i,s in enumerate(sections):
        name=section_name(i)
        _,typ,attrs,addr,offset,size,link,info,align,entsize=s
        contents=span(offset,size) if typ!=8 else b''  # SHT_NOBITS
        if name=='.note.gnu.build-id':
            if typ!=7 or len(contents)<16:raise ValueError('malformed build ID')
            n,d,t=struct.unpack_from('<III',contents)
            if n!=4 or t!=3 or contents[12:16]!=b'GNU\0' or d<1 or len(contents)!=16+((d+3)//4)*4:
                raise ValueError('unknown build ID format')
            metadata[name]=digest(contents)
            normalized[offset+16:offset+16+d]=bytes(d)
            contents=bytes(normalized[offset:offset+size])
        if i==strindex or name=='.comment' or name.startswith(('.debug_','.zdebug_')):
            # A misleading section name must never exempt loaded bytes.
            if attrs&2 or any(p[0]==1 and offset<p[2]+p[5] and p[2]<offset+size for p in programs):
                raise ValueError('metadata overlaps a loaded segment')
            metadata[name]=digest(contents)
            continue
        regions.append((name,typ,attrs,addr,size,section_name(link),info,align,entsize,digest(contents)))
    # Some objcopy versions move the notional file offset of BSS-only TLS
    # when adding a debug section. There is no TLS file image at that offset.
    canonical_programs=[]
    for i,p in enumerate(programs):
        if p[0]==7 and p[5]==0:
            metadata['empty TLS file offset']=p[2]
            normalized[phoff+i*phsize+8:phoff+i*phsize+16]=bytes(8)
            p=(*p[:2],0,*p[3:])
        canonical_programs.append(p)
    segments=[(p,digest(bytes(normalized[p[2]:p[2]+p[5]]))) for p in canonical_programs]
    return ((ident,kind,machine,version,entry,phoff,flags,ehsize,phsize,phnum,shsize),
            regions,segments),metadata

def compare(first,second):
    a=Path(first).read_bytes();b=Path(second).read_bytes()
    if a==b:return {'raw_identical':True,'metadata_differences':{}}
    left,lmeta=fingerprint(first);right,rmeta=fingerprint(second)
    if left!=right:
        raise ValueError('executable code, data, ABI, segment layout or non-debug sections differ')
    changes={k:[lmeta.get(k),rmeta.get(k)] for k in sorted(lmeta.keys()|rmeta.keys()) if lmeta.get(k)!=rmeta.get(k)}
    if not changes:
        raise ValueError('raw ELF mismatch without an identified metadata difference')
    return {'raw_identical':False,'metadata_differences':changes}
