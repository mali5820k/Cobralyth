#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build one project with two independently packaged Map/Set control-byte readers."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

ARCH = Path(__file__).resolve().parents[1]
ROOT = ARCH.parents[2]
SCALAR = """
    // Independent scalar Clyth reference for the 16-byte control group.
    // Each lane becomes one bit. A word pattern repeats every four lanes.
    private uint32 referencePattern(uint64 controls, uint32 pattern) {
        uint32 mask=0; uint32 lane=1; uint32 remaining=pattern; int32 i=0;
        while (i<16) {
            uint8 byte=intrinsic_SpanLoad(controls+cast<uint64>(i),uint8);
            if (byte==cast<uint8>(bit_and(remaining,255))) { mask=bit_or(mask,lane); }
            if (bit_and(i,3)==3) { remaining=pattern; } else { remaining=remaining/256; }
            lane=lane*2; i=i+1;
        }
        return mask;
    }
    private uint32 referenceByte(uint64 controls,uint8 value) {
        return this.referencePattern(controls,cast<uint32>(value)*16843009);
    }
"""

LINEAR = """
    // Independent reference search for built-in integer keys with plain
    // values. It performs no allocation or user-defined equality calls.
    private uint64 referenceLinearRow(Q key,uint64 hash,bool wantSlot) {
        int32 i=0;
        while (i<this.cap) {
            if (this.live(this.tags,i)) {
                uint64 row=this.address(this.data,this.tags,i);
                if (this.matches(row,key,hash)) {
                    if (wantSlot) { return cast<uint64>(i)+1; }
                    return row;
                }
            }
            i=i+1;
        }
        return 0;
    }
"""

ALIAS_FLOW = """
struct Value : Protocols(Copyable<Value>) {
    int32 number; string label;
    Value deepCopy() {
        Value clone=new Value();clone.number=this.number;clone.label=this.label;return clone;
    }
}
int32 main() {
    Map<int32,Value> table=new Map<int32,Value>();
    Value original=new Value();original.number=17;original.label="first";table.putCopy(4,original);
    Map<int32,Value> alias=table;
    original.number=29;original.label="second";alias.putCopy(7,original);
    if (table.contains_key(7)!=EXPECT_SHARED) { return 1; }
    Value got=table.get(4);got.number=89;
    Value second=table.get(4);if(second.number!=17 || second.label!="first") { return 2; }
    Map<int32,Value> copy=table.deepCopy();table.clear();Value kept=copy.transfer(4);
    if(kept.number!=17 || copy.contains_key(4) || !table.empty()) { return 3; }
    Set<int32> tags=new Set<int32>();tags.add(5);
    Set<int32> other=tags;other.add(8);if(tags.contains(8)!=EXPECT_SHARED){return 4;}
    Set<int32> snapshot=tags.deepCopy();tags.clear();if(!snapshot.contains(5)){return 5;}
    emitText("ok\\n");return 0;
}
"""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,default=ROOT,help='Cobralyth source checkout with frozen conformance fixtures')
    parser.add_argument('--sdk',required=True,type=Path)
    parser.add_argument('--package',required=True,type=Path,help='independently exported stdlib source')
    parser.add_argument('--work',required=True,type=Path,help='new output directory')
    args=parser.parse_args()
    root=args.source_root.resolve(strict=True)
    sdk=args.sdk.resolve(strict=True)
    canonical=args.package.resolve(strict=True)
    work=args.work.resolve()
    work.mkdir(parents=True)
    compiler=sdk/'bin/clythc'
    identity={str(path.relative_to(sdk)):digest(path) for path in [compiler,sdk/'libexec/frontend',sdk/'libexec/clythc-core']}
    env=os.environ|{'TMPDIR':str(work),'XDG_DATA_HOME':str(work/'user targets'),
                    'ZIG_GLOBAL_CACHE_DIR':str(root/'.build/architecture/zig-global'),
                    'ZIG_LOCAL_CACHE_DIR':str(root/'.build/architecture/zig-local')}
    results={}
    def run(label,*arguments,expected=0,diagnostic=None,extra=None):
        cmd=list(map(str,arguments))
        reply=subprocess.run(cmd,cwd=work,env=env|(extra or {}),text=True,capture_output=True)
        log=work/(label+'.log')
        log.write_text(json.dumps(cmd)+'\n'+reply.stdout+reply.stderr)
        if reply.returncode!=expected or diagnostic and diagnostic not in reply.stderr+reply.stdout:
            raise ValueError(label+': '+str(reply.returncode)+'\n'+(reply.stderr+reply.stdout)[-2000:])
        results[label]={'command':cmd,'exit':reply.returncode,'extraEnvironment':extra or {}}
        return reply

    alt=work/'reference stdlib source'
    shutil.copytree(canonical,alt,ignore=shutil.ignore_patterns('artifacts','.git','build'))
    buckets=alt/'src/collections/buckets.clyth'
    src=buckets.read_text()
    assert src.count('private bool live(')==1 and src.count('intrinsic_MatchAlignedPattern16(')>1
    assert src.count('intrinsic_MatchBytes16(')>1
    buckets.write_text(src.replace('intrinsic_MatchAlignedPattern16(','this.referencePattern(')
                       .replace('intrinsic_MatchBytes16(','this.referenceByte(')
                       .replace('    private bool live(',SCALAR+'\n    private bool live('))
    for name in ['buckets','map','set']:
        path=alt/'src/collections'/(name+'.clyth')
        text=path.read_text()
        assert 'intrinsic_Buckets' in text
        path.write_text(text.replace('intrinsic_Buckets','ReferenceGroupedStore'))
    bucketText=buckets.read_text()
    candidate='    private uint64 firstCandidate(Q key,uint64 hash,bool slotResult) {'
    assert bucketText.count(candidate)==1
    selector = """
        intrinsic_for_integer(K) {
            intrinsic_for_plain(V) { return this.referenceLinearRow(key,hash,slotResult); }
            intrinsic_for_owned(V) { return this.controlGroupCandidate(key,hash,slotResult); }
        }
        intrinsic_for_noninteger(K) { return this.controlGroupCandidate(key,hash,slotResult); }
    }
"""
    buckets.write_text(bucketText.replace(candidate,LINEAR+candidate+selector+
                       candidate.replace('firstCandidate','controlGroupCandidate')))

    # This identity is private to the test. It can never replace a published package.
    pkg=alt/'package.json'
    value=json.loads(pkg.read_bytes()); value['name']='stdlib-scalar-control-reference'
    pkg.write_text(json.dumps(value,sort_keys=True,indent=2)+'\n')
    run('build-alternate',sys.executable,'-B',alt/'build-target.py','--sdk',sdk,'--out',work/'reference')
    stock=(sdk/'target-library.json').resolve()
    reference=work/'reference/manifest.json'
    base=json.loads(stock.read_bytes()); other=json.loads(reference.read_bytes())
    for key in ['native','abi','semantics','target','runtimeFeatures','notices']:
        assert base[key]==other[key],key
    assert base['prelude']!=other['prelude'] and base['implementation']!=other['implementation']
    run('approve-reference',compiler,'install-stdlib',reference,digest(reference))
    project=work/'application with spaces'
    run('new-project',compiler,'new',project)
    cfg=project/'project.json'
    settings=json.loads(cfg.read_bytes())
    settings['Build']['ModuleSemantics']='copy-by-default'
    mainfile=project/'main.clyth'
    fixtureDir=root/'tests/conformance'
    programs=['associative','record-map','record-keys','bucket-group-copy','table-relocation','bucket-copy-unwind','record-map-resource']
    emitted={}
    for name,manifest in [('stock',stock),('reference',reference)]:
        if name=='reference':settings['Build']['StandardLibrary']=digest(manifest)
        cfg.write_text(json.dumps(settings,sort_keys=True,indent=2)+'\n')
        for fixture in programs:
            shutil.copyfile(fixtureDir/(fixture+'.clyth'),mainfile)
            out=work/(name+'-'+fixture)
            ir=out.with_suffix('.ll')
            run(name+'-build-'+fixture,compiler,'build',project,'-o',out,'--emit-llvm',ir)
            run(name+'-run-'+fixture,out)
            receipt=json.loads(Path(str(out)+'.target.json').read_bytes())
            assert receipt['manifestSha256']==digest(manifest)
            if fixture=='associative':
                text=ir.read_text()
                assert ('referencePattern' in text)==(name=='reference'),name
                assert ('referenceLinearRow' in text)==(name=='reference'),name
                emitted[name]={'llvm':digest(ir),'native':digest(out),'manifest':digest(manifest),
                        'sourceControlWordReaders':text.count('referencePattern')}
        # Reuse the release conformance fault-injection boundary. Calls from
        # application and platform objects pass through the standard audit;
        # the allocator itself and the selected target source stay untouched.
        ir=work/(name+'-bucket-copy-unwind.ll')
        cc=sdk/'libexec/zig-c.sh'
        run(name+'-compile-audit',cc,'-g0','-Wno-override-module','-c',ir,'-o',name+'-workload.o')
        objects=[]
        for which,src in [('callers',work/(name+'-workload.o')),('runtime',sdk/'lib/platform.o')]:
            flags=[]
            symbols=['malloc','calloc','realloc','free']
            if which=='callers':
                symbols+=['clyth_acquire_cell','clyth_release_cell']
            for symbol in symbols:
                prefix='__wrap_descriptor_' if which=='callers' and symbol in ['malloc','calloc'] else '__wrap_'
                flags.extend(['--redefine-sym',symbol+'='+prefix+symbol])
            dst=work/(name+'-'+which+'.o')
            run(name+'-redirect-'+which,'objcopy',*flags,src,dst)
            objects.append(dst)
        audit=work/(name+'-audit')
        run(name+'-link-audit',cc,'-g0',*objects,sdk/'lib/standard.o',sdk/'lib/allocator.o',
            root/'tests/conformance/audit.c','-o',audit)
        outcome=run(name+'-audit-success',audit,extra={'CLYTH_AUDIT_REPORT_DESCRIPTORS':'1'})
        assert 'CLEANUP live=0 ' in outcome.stderr
        count=int(re.search(r'descriptor-attempts (\d+)',outcome.stderr)[1])
        assert count>2
        for ordinal in range(1,count+1):
            failure=run(name+'-allocation-failure-'+str(ordinal),audit,expected=1,
                        extra={'CLYTH_AUDIT_FAIL_DESCRIPTOR_AT':str(ordinal)})
            assert 'CLEANUP live=0 ' in failure.stderr
        assert 'acquired=16 released=16 attempts=16' in outcome.stderr
        for ordinal in range(1,17):
            failure=run(name+'-resource-failure-'+str(ordinal),audit,expected=1,
                        extra={'CLYTH_AUDIT_FAIL_AT':str(ordinal)})
            assert f'CLEANUP live=0 acquired={ordinal-1} released={ordinal-1} attempts={ordinal}' in failure.stderr
        emitted[name]['injectedDescriptorFailures']=count
        emitted[name]['injectedResourceFailures']=16
        for mode,shares in [('copy-by-default','false'),('share-by-default','true')]:
            settings['Build']['ModuleSemantics']=mode
            cfg.write_text(json.dumps(settings,sort_keys=True,indent=2)+'\n')
            mainfile.write_text(ALIAS_FLOW.replace('EXPECT_SHARED',shares))
            output=work/(name+'-'+mode)
            run(name+'-build-'+mode,compiler,'build',project,'-o',output)
            observation=run(name+'-run-'+mode,output)
            assert observation.stdout=='ok\n',(name,mode,observation.stdout)
        settings['Build']['ModuleSemantics']='copy-by-default'
    assert emitted['stock']['native']!=emitted['reference']['native']
    assert emitted['stock']['llvm']!=emitted['reference']['llvm']
    for rel,checksum in identity.items():
        assert digest(sdk/rel)==checksum,rel
    (work/'qualification.json').write_text(json.dumps({'commands':results,'compiler':identity,'implementationEvidence':emitted,
                        'frozenProgramHashes':{n:digest(fixtureDir/(n+'.clyth')) for n in programs}},indent=2)+'\n')
    print(f'{len(programs)} frozen Map and Set programs passed with each target; {len(results)} commands.')

if __name__=='__main__':
    main()
