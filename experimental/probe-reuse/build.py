# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build isolated SDKs from the qualified public package, one transformation per lane."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
WORK=ROOT/'.build/probe-reuse'
BASE=ROOT/'dist/releases/clyth-v1.0.0-1264d091d9c56ba119366993fa2e3732d0e0f977562e82434cc1459842c784f6'
OLD=ROOT/'experimental/storage-preservation'
sys.path.insert(0,str(OLD))
import table
INPUTS=ROOT/'benchmarks/results/experiments/probe-reuse-2026-11-28/inputs'
def pinned(name):
    data=gzip.decompress((INPUTS/(name+'.gz')).read_bytes())
    if hashlib.sha256(data).hexdigest()!=json.loads((INPUTS/'sha256.json').read_bytes())[name]:
        raise ValueError('invalid pinned source: '+name)
    return data

def run(*args):
    subprocess.run(args,check=True,env=os.environ|dict(TMPDIR=str(WORK/'tmp'),ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local')))

def pack_prelude(sdk,transform):
    lib=ROOT/'stdlib'
    data='\n'.join(transform(name,pinned('buckets.clyth').decode() if name=='collections/buckets.clyth' else (lib/name).read_text()) for name in (lib/'sources.txt').read_text().splitlines()).encode()
    abi=[line.split() for line in (ROOT/'compiler/seed-go/foreign.tsv').read_text().splitlines() if line and not line.startswith('#')]
    header=sdk/'inputs/prelude.c'
    header.write_text('static const unsigned char prelude[]={'+','.join(map(str,data))+'};\n'
        'int clyth_trustedLength(void){return sizeof prelude;}\nint clyth_trustedByte(int i){return (unsigned)i<sizeof prelude?prelude[i]:-1;}\n'
        'static const char *const names[][2]={'+','.join('{'+','.join(map(json.dumps,p))+'}' for p in abi)+'};\n'
        'int clyth_contractCount(void){return sizeof names/sizeof names[0];}\nint clyth_contractByte(int p,int r,int i){if(p<0||p>=clyth_contractCount()||r<0||r>1||i<0)return -1;const char*s=names[p][r];return (unsigned)i<__builtin_strlen(s)?(unsigned char)s[i]:-1;}\n')
    run(BASE/'libexec/zig-c.sh','-g0','-ffunction-sections','-fdata-sections','-DCLYTH_TYPED_EXCEPTIONS','-include',header,'-c',ROOT/'runtime/seed-platform.c','-o',sdk/'lib/platform.o')

def build(lane):
    w=WORK/(lane+'-sdk')
    (WORK/'tmp').mkdir(parents=True,exist_ok=True)
    for d in ['bin','libexec','lib']:shutil.copytree(BASE/d,w/d,dirs_exist_ok=True)
    for p in ['ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','LICENSE','licenses','zig']:
        if not (w/p).exists():(w/p).symlink_to(BASE/p)
    src=w/'inputs/compiler';shutil.copytree(ROOT/'compiler/selfhost',src,dirs_exist_ok=True)
    for name in ('parser.clyth','sources.txt','native_spans.clyth','placement.clyth','delegates.clyth','frame_fields.clyth','llvm.clyth','key_layout.clyth'):
        (src/name).write_bytes(pinned(name))
    def add(name,content):
        (src/name).write_text(content)
        with (src/'sources.txt').open('a') as out:out.write(name+'\n')
    def change(name,old,new):
        path=src/name;path.write_text(table.replace(path.read_text(),old,new))
    if lane in ('fusion','selected','bit','steady','sparse','portfolio','qualified','packed'):
        add('probe.clyth',(HERE/'probe.clyth').read_text())
        change('parser.clyth','    if (scratch) { int32 slot=', '''    if (method) { if (io==0) { if (indexMode==0) { if (liveLocals==localsBeforeArgs) {
        int32 fused=reuseProbe(name,fn,receiver,base); if (fused>=0) { return fused; }
    } } } }
    if (scratch) { int32 slot=''')
    if lane in ('frame','erase','write','selected','bit','sparse','portfolio'):
        add('frame_projections.clyth',(OLD/'frame_projections.clyth').read_text())
        change('placement.clyth','planPut(frameCandidate,i,0);','planPut(frameProjectionProof,i,0); planPut(frameCandidate,i,0);')
        change('delegates.clyth','return viewAddress(symbolicSite(),id);','return viewAddress(symbolicSite(),resolvedChild(site,methodOwner[fn],delegateField[fn],id));')
        change('frame_fields.clyth','bool local=usesFrame(i);','bool local=usesFrame(i); emitProjectionDecision(i,site,local);')
    if lane in ('tag','erase','write','selected','bit','steady','sparse','portfolio'):
        f=src/'native_spans.clyth';f.write_text(table.compiler(f.name,f.read_text()))
    if lane in ('tag','erase','write','selected','bit','steady','sparse','portfolio','qualified','packed','tile4','tile8','tile16','spread','stream','commit','pages','member','equal','leaf','dense','journal','order','indirect'):
        from layouts import transform
        pack_prelude(w,lambda name,text:transform(lane,name,text))
    if lane in ('write','selected','bit','sparse','portfolio'):
        add('write_path.clyth',(HERE/'write-path.clyth').read_text())
        change('delegates.clyth','int32 prepareDelegates() {','int32 prepareDelegates() { prepareWritePaths();')
        change('delegates.clyth','return viewAddress(symbolicSite(),resolvedChild(','''if (paramCount[fn]<2 || tagWriteReach[delegateTarget[fn]]==0 || integerBits(paramType[paramBase[fn]+1])==0) { return viewAddress(symbolicSite(),id); }
    return viewAddress(symbolicSite(),resolvedChild(''')
    if lane=='pages':
        add('cluster_copy.clyth',(HERE/'cluster-copy.clyth').read_text())
        change('native_spans.clyth','int32 spanOp(int32 n) {','''int32 spanOp(int32 n) {
    if (named(n,"intrinsic_HasCopyLocality")) { return 42; }
    if (named(n,"intrinsic_CopyLocalityAddress")) { return 43; }''')
        change('native_spans.clyth','int32 emitSpanOp(int32 op) {','''int32 emitSpanOp(int32 op) {
    if (op==42 || op==43) { return emitCopyLocality(op==43); }''')
    if lane=='equal':
        change('llvm.clyth','    if (activeRecordField>=0) { if (delegateTarget[f]>=0)', """    int32 owner=methodOwner[f];
    if (ordinary(owner)) {
        int32 r=(owner-100)/4;
        if (equalMethod[r]==f && storedHashField[r]>=0 && bodyEnd[f]-bodyBegin[f]<=22) { inlineBody=true; }
    }
    if (activeRecordField>=0) { if (delegateTarget[f]>=0)""")
    if lane=='indirect':
        change('key_layout.clyth','    return privateRowWidth[index];','    if (!key) { return 0; } return privateRowWidth[index];')
    ir=w/'inputs/compiler.ll'
    run(BASE/'bin/clythc','emit-llvm',src,'-o',ir)
    run(BASE/'libexec/zig-c.sh',ir,w/'lib/platform.o',w/'lib/standard.o',w/'lib/allocator.o','-g0','-s','-Wno-override-module','-Wl,--gc-sections','-o',w/'libexec/frontend')
    return w
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('lane',choices=('fusion','selected','bit','steady','sparse','portfolio','qualified','packed','tile4','tile8','tile16','spread','stream','commit','pages','frame','tag','erase','member','equal','leaf','dense','journal','order','write','indirect'));build(p.parse_args().lane)
