# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build private preservation candidates from an explicitly pinned production SDK."""
import argparse
import table
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
WORK=ROOT/'.build/storage-proof'
BASE=ROOT/'dist/releases/clyth-v1.0.0-287e07359bf09c12a4ac153c5e5c8599e7389fc6259de5e2104de685072e1d4f'

def replace(text,old,new):
    if text.count(old)!=1: raise ValueError(old)
    return text.replace(old,new)

def build(lane):
    out=WORK/(lane+'-sdk')
    source=out/'inputs/compiler'
    source.mkdir(parents=True,exist_ok=True)
    env=os.environ|dict(TMPDIR=str(WORK/'tmp'),ZIG_LOCAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-local'),ZIG_GLOBAL_CACHE_DIR=str(ROOT/'.build/clythc/zig-global'))
    Path(env['TMPDIR']).mkdir(exist_ok=True)
    for d in ['bin','libexec','lib']:
        shutil.copytree(BASE/d,out/d,dirs_exist_ok=True)
    for p in ['ExternalLicenses.json','THIRD_PARTY_PROVENANCE.md','LICENSE','licenses','zig']:
        if not (out/p).exists():(out/p).symlink_to(BASE/p)
    compiler=ROOT/'compiler/selfhost'
    names=(compiler/'sources.txt').read_text().splitlines()
    frame=lane in ("frame","frame-set","frame-tags","stable")
    for name in names:
        s=(compiler/name).read_text()
        if name=='compiler.clyth':s=replace(s,'    return module();','    prepareStorageEffects(); return module();')
        if name=='llvm.clyth':
            s=replace(s,'            managedAddress(paramName[base + j]);','            if (storageEffect[f]!=effectUnknown) { emitText("captures(none) "); }\n            managedAddress(paramName[base + j]);')
            s=replace(s,'    if (outlineBody) { emitText(" noinline"); }','    storageAttributes(f);\n    if (outlineBody) { emitText(" noinline"); }')
            s=replace(s,'emitTextArgumentPolicies(); finishResultEffects();','emitTextArgumentPolicies(); finishResultEffects(); verifyStorageEffects();')
        if name=='placement.clyth':
            s=replace(s,'planPut(stableStorage,i,0);','planPut(fixedData,i,0); planPut(fixedLength,i,0); planPut(stableStorage,i,0);')
        if name=='ownership.clyth':
            s=replace(s,'constructionResult(ready,site); return site;','constructionResult(ready,site); rememberFixedArray(site,kind,size); return site;')
        if name=='packed.clyth':
            s=replace(s,'int32 checkedDenseSlot(int32 site,int32 kind,int32 ix) {','int32 checkedDenseSlot(int32 site,int32 kind,int32 ix) {\n    int32 known=stableFixedSlot(site,kind,ix); if (known!=0) { return known; }')
        if name=='places.clyth':
            s=replace(s,'    if (isBorrow(fieldType[field]))','    selectedPlace=token; selectedProjection=field;\n    if (isBorrow(fieldType[field]))')
            s=replace(s,'bool observingOperandCall(int32 token) {','bool observingOperandCall(int32 token) { return preservingOperandCall(token,-1); }\nbool preservingOperandCall(int32 token,int32 field) {')
            s=replace(s,'    bool exclusive=form==placeBinding;', '    int32 field= -1; if (form==placeField && root==selectedPlace) { field=selectedProjection; }\n    bool exclusive=form==placeBinding;')
            s=replace(s,'    return observingCall(token);' ,'''    int32 target=top(token);
    if (target>=0) { if (preservesPlace(target,field)) { return true; } }
    return observingCall(token);''')
            s=replace(s,'if (!observingOperandCall(at)) { simple=false; }','if (kinds[at-1]==46) { if (!preservingOperandMethod(at,field)) { simple=false; } } else { if (!preservingOperandCall(at,field)) { simple=false; } }')
            s=replace(s,'if (kinds[at+2]!=40) { safe=true; }','if (kinds[at+2]!=40) { safe=true; } else { safe=preservingOperandMethod(at+1,field); }')
        if frame and name=='placement.clyth':
            s=replace(s,'planPut(frameCandidate,i,0);','planPut(frameProjectionProof,i,0); planPut(frameCandidate,i,0);')
        if frame and name=='delegates.clyth':
            s=replace(s,'return viewAddress(symbolicSite(),id);','return viewAddress(symbolicSite(),resolvedChild(site,methodOwner[fn],delegateField[fn],id));')
        if frame and name=='frame_fields.clyth':
            s=replace(s,'bool local=usesFrame(i);','bool local=usesFrame(i); emitProjectionDecision(i,site,local);')
        if lane in ("table","rows"): s=table.compiler(name,s)
        if lane in ('frame-tags','stable') and name=='native_spans.clyth': s=table.compiler(name,s)
        if lane=='set-only': s=(compiler/name).read_text()
        (source/name).write_text(s)
    shutil.copyfile(HERE/'storage_effects.clyth',source/'storage_effects.clyth')
    if frame:
        shutil.copyfile(HERE/'frame_projections.clyth',source/'frame_projections.clyth')
        names+=['frame_projections.clyth']
    (source/'sources.txt').write_text('\n'.join(names+([] if lane=='set-only' else ['storage_effects.clyth']))+'\n')
    ir=out/'inputs/compiler.ll'
    def run(*cmd):subprocess.run(cmd,check=True,env=env)
    if lane in ("table","rows"):
        table.prelude(ROOT,out,lambda *args:run(BASE/'libexec/zig-c.sh',*args),lane=='rows')
    if lane=='stable':table.prelude(ROOT,out,lambda *args:run(BASE/'libexec/zig-c.sh',*args),scalar_erase=True)
    if lane in ('frame-set','frame-tags','set-only'):
        table.prelude(ROOT,out,lambda *args:run(BASE/'libexec/zig-c.sh',*args),membership_only=True,typed_tags=lane=='frame-tags')
    run(BASE/'bin/clythc' ,'emit-llvm',source,'-o',ir)
    run(BASE/'libexec/zig-c.sh',ir,out/'lib/platform.o',out/'lib/standard.o',out/'lib/allocator.o','-g0','-s','-Wno-override-module','-Wl,--gc-sections','-o',out/'libexec/frontend')
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('lane',choices=['proof','table','rows','frame','frame-set','frame-tags','set-only','stable']);build(p.parse_args().lane)
