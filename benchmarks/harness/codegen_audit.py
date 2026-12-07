# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Reproduce bounded fixed-needle and present-key Map codegen evidence, using the measured release flags."""
import argparse, gzip, hashlib, json, os, re, struct, subprocess
from pathlib import Path
from common import ROOT,BENCH,RESULTS,digest,environment
def sections(path):
    data=path.read_bytes()
    if data[:6]!=b'\x7fELF\x02\x01':raise ValueError('expected little-endian ELF64')
    offset=struct.unpack_from('<Q',data,40)[0]
    width,n,names=struct.unpack_from('<HHH',data,58)
    entries=[struct.unpack_from('<IIQQQQIIQQ',data,offset+i*width) for i in range(n)]
    strings=entries[names];table=data[strings[4]:strings[4]+strings[5]]
    result={}
    for name,kind,flags,addr,off,size,_,_,align,_ in entries:
        key=table[name:table.index(b'\x00',name)].decode()
        if key:result[key]=[kind,flags,addr,size,align,hashlib.sha256(data[off:off+size]).hexdigest() if kind!=8 else None]
    return result

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    selection=json.loads((BENCH/'configs/v1.0.0-baseline.json').read_text());raw=selection['sources']['idiomatic']
    pilot=json.load(gzip.open(RESULTS/'raw'/(raw+'.json.gz')));cli=(ROOT/'dist/clythc').resolve();sdk=cli.parents[1]
    env=environment();env.update(TMPDIR=str(out),ZIG_GLOBAL_CACHE_DIR=str(out/'.build/clythc/zig-global'),ZIG_LOCAL_CACHE_DIR=str(out/'.build/clythc/zig-local'))
    cc=sdk/'libexec/zig-c.sh';apps={'c':'c/collections.c','clyth':'clyth/collections.clyth'}
    cmds=[]
    def run(cmd):
        cmd=list(map(str,cmd));cmds.append(cmd);subprocess.run(cmd,cwd=out,env=env,check=True)
    run([cli,'build',BENCH/apps['clyth'],'-o',out/'application','--emit-llvm',out/'app.ll'])
    flags=['-O2','-g0','-I'+str(ROOT/'third-party/cc'),'-I'+str(ROOT/'third-party/rapidhash')]
    run([cc,*flags,BENCH/apps['c'],'-o',out/'c-app'])
    differences={}
    for exe,lane in [('c-app','c'),('application','clyth')]:
        recorded=ROOT/'.build/bench-platform/apps'/lane/'app'
        if digest(recorded)!=pilot['lanes'][lane]['executable_sha256']:raise ValueError('original executable differs')
        left,right=sections(recorded),sections(out/exe)
        differences[lane]={k:[left.get(k),right.get(k)] for k in left.keys()|right.keys() if left.get(k)!=right.get(k)}
        if any(v and v[1]&2 for vals in differences[lane].values() for v in vals):raise ValueError('loaded ELF sections differ: '+lane)
        with (out/(lane+'.dis')).open('w') as f:subprocess.run(['llvm-objdump','-d',recorded],env=env,stdout=f,check=True)
    for source,ir,asm,opts in [(BENCH/apps['c'],'c.ll','c.s',flags),(out/'app.ll','optimized.ll','clyth.s',['-O2','-g0','-Wno-override-module'])]:
        run([cc,*opts,'-S','-emit-llvm',source,'-o',out/ir]);run([cc,*opts,'-S',source,'-o',out/asm])
    sites=[('c.s',r'cmpw\s+\$30720',3,6),('c.dis','cmpw.*0x7800',3,5),('c.ll','call i32 @bcmp.*i64 2',2,4),
           ('optimized.ll','call fastcc i64 @k.result.core_string_find_tail\\(ptr nonnull %r793',2,16),
           ('clyth.s','callq\\s+k.result.core_string_find_tail',2,8),
           ('optimized.ll','%r642 = call fastcc i1 .*4_bool.E.place',4,2),
           ('clyth.s','callq\\s+.*Buckets.G.5_int32.*4_bool.E.place',4,3),
           ('c.ll','^1217:',0,28)]
    snippets=[]
    for name,exp,before,after in sites:
        lines=(out/name).read_text().splitlines();indices=[i for i,line in enumerate(lines) if re.search(exp,line)]
        if not indices:raise ValueError((name,exp))
        i=indices[-1] if name=='clyth.s' else indices[0];lo=max(0,i-before)
        snippets.append(dict(file=name,line=lo+1,excerpt=lines[lo:i+after+1]))
    (out/'evidence.json').write_text(json.dumps(dict(run=raw,release=sdk.name,commands=cmds,nonloaded_section_differences=differences,original_binaries={k:pilot['lanes'][k]['executable_sha256'] for k in apps},
        sha256={n:digest(out/n) for n in ('application','c-app','app.ll','optimized.ll','c.ll','c.s','clyth.s','c.dis','clyth.dis')},sites=snippets),indent=2)+'\n')
if __name__=='__main__':main()
