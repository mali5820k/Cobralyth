#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check source-level Map compatibility independently from the optimizer's private row ABI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sdk',type=Path,required=True)
    p.add_argument('--package',type=Path,required=True,help='reviewed standard library source')
    p.add_argument('--work',type=Path,required=True,help='new working directory')
    args=p.parse_args()
    work=args.work.resolve()
    work.mkdir(parents=True)
    sdk=args.sdk.resolve(strict=True)
    pkg=args.package.resolve(strict=True)
    cli=sdk/'bin/clythc'
    env=os.environ|{'TMPDIR':str(work),'XDG_DATA_HOME':str(work/'installed target store')}
    records={}
    def run(label,*args,expected=0):
        command=list(map(str,args))
        result=subprocess.run(command,cwd=work,env=env,text=True,capture_output=True)
        (work/(label+'.log')).write_text(json.dumps(command)+'\n'+result.stdout+result.stderr)
        if result.returncode!=expected:
            raise ValueError((label,result.returncode,result.stdout,result.stderr))
        records[label]={'command':command,'exit':result.returncode}
        return result
    alt=work/'changed private representation'
    shutil.copytree(pkg,alt,ignore=shutil.ignore_patterns('build','artifacts','.git'))
    source=alt/'src/collections/buckets.clyth'
    old='''    private uint64 lookupRow(Q key,uint64 hash) {
        intrinsic_InlineBody(); return this.groupedRow(key,hash);
    }'''
    revised='''    private uint64 lookupRow(Q key,uint64 hash) {
        uint64 row=this.groupedRow(key,hash);
        if (row==0) { return 0; } return row+4;
    }
    private uint64 decodedRow(Q key,uint64 hash) {
        uint64 token=this.lookupRow(key,hash);
        if (token==0) { return 0; } return token-4;
    }'''
    content=source.read_text()
    assert content.count(old)==1 and content.count('this.lookupRow(')>=3
    # The alternate keeps every old method name/signature. Existing methods
    # consume the decoded private token. A raw read of the biased handle in
    # this int32/int32 fixture lands on its key field, making the failure visible.
    source.write_text(content.replace('this.lookupRow(','this.decodedRow(').replace(old,revised))
    reference=work/'alternate target'
    run('build-provider',sys.executable,'-B',alt/'build-target.py','--sdk',sdk,'--out',reference)
    forged=work/'copied optimization metadata'
    shutil.copytree(reference,forged)
    manifest='manifest.json'
    claimed=json.loads((forged/manifest).read_bytes())
    claimed['compilerSelectedOptimizations']=['grouped-row-v1']
    (forged/manifest).write_text(json.dumps(claimed,sort_keys=True,indent=2)+'\n')
    for name,target in [('alternate',reference),('claimed',forged)]:
        run('approve-'+name,cli,'install-stdlib',target/manifest,sha(target/manifest))

    # Appending a public API must work without requiring anyone to certify
    # implementation equivalence. It loses only the private representation shortcut.
    changed=work/'added public constant'
    stock=(sdk/'target-library.json').resolve()
    shutil.copytree(stock.parent,changed)
    with (changed/'prelude').open('ab') as f:
        f.write(b'\nint32 extraApiVersion() { return 891; }\n')
    derived=json.loads(stock.read_bytes())
    derived['prelude']=sha(changed/'prelude')
    (changed/manifest).write_text(json.dumps(derived,sort_keys=True,indent=2)+'\n')
    run('approve-extension',cli,'install-stdlib',changed/manifest,sha(changed/manifest))
    # Substituting an ABI claim for the actual source digest must be rejected at installation.
    forgedSource=work/'incorrect digest'
    shutil.copytree(forged,forgedSource)
    claimed['prelude']=json.loads(stock.read_bytes())['prelude']
    (forgedSource/manifest).write_text(json.dumps(claimed,sort_keys=True,indent=2)+'\n')
    bad=run('reject-wrong-payload',cli,'install-stdlib',forgedSource/manifest,sha(forgedSource/manifest),expected=1)
    assert 'stale target payload: prelude' in bad.stderr
    project=work/'reader project'
    run('new-project',cli,'new',project)
    (project/'main.clyth').write_text('''int32 conditionalRead(view<Map<int32,int32>> table,int32 key) {
    if (table.contains_key(key)) { return table.get(key); }
    else { table.put(key,91); }
    return -1;
}
int32 main() {
    Map<int32,int32> table=new Map<int32,int32>();
    table.put(7,131);
    int32 direct=table.get(7);
    int32 hit=conditionalRead(table,7);
    int32 miss=conditionalRead(table,8);
    int32 newHit=conditionalRead(table,8);
    emitNumber(direct);emitByte(32);emitNumber(hit);emitByte(32);emitNumber(miss);emitByte(32);emitNumber(newHit);emitByte(10);
    if (direct!=131 || hit!=131 || miss!= -1 || newHit!=91 || table.size()!=2) { return 6; }
    table.put(7,211);
    if (conditionalRead(table,7)!=211 || table.get(8)!=91 || table.size()!=2) { return 7; }
    return 0;
}
''')
    choices={}
    for name,target in [('official',stock.parent),('alternate',reference),('claimed',forged),('extension',changed)]:
        config=project/'project.json'
        data=json.loads(config.read_bytes())
        if name!='official':
            data['Build']['StandardLibrary']=sha(target/manifest)
        config.write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
        ir=work/(name+'.ll')
        out=work/(name+'.bin')
        run(name+'-build',cli,'build',project,'-o',out,'--emit-llvm',ir)
        assert run(name+'-run',out).stdout=='131 131 -1 91\n',name
        compiled=json.loads(Path(str(out)+'.target.json').read_bytes())
        assert compiled['compilerSelectedOptimizations']==(['grouped-row-v1'] if name=='official' else []),name
        body=re.findall(r'^define[^\n]* @(?:k.result|f)\.conditionalRead\([^\n]*\n.*?^}',ir.read_text(),re.M|re.S)
        assert body
        symbols=re.findall(r'\bcall\b[^\n@]*@([\w.]+)\(','\n'.join(body))
        fused=any(s.endswith('.lookupRow') for s in symbols)
        assert fused==(name=='official'),(name,symbols)
        if not fused:
            assert any(s.endswith('.get') for s in symbols) and any(s.endswith(('.contains','.contains_key')) for s in symbols)
        choices[name]={'prelude':compiled['prelude'],'target':compiled['manifestSha256'],'frontend':compiled['compiler'],
                       'rowFusion':fused,'callerCalls':symbols,'stdout':'131 131 -1 91'}
    # A compiled conditional read must also change behavior after a rebuild.
    # Mixing implementation-specific code across incompatible preludes is rejected.
    entry=project/'main.clyth'
    current=entry.read_text()
    helper=work/'reader.clyth'
    helper.write_text(current.split('int32 main()',1)[0])
    entry.write_text('import reader\nint32 main()'+current.split('int32 main()',1)[1])
    module=work/'reader.cmod'
    app=work/'from-module'
    run('compile-reader-on-stock',cli,'build-module',helper,'--name','reader','-o',module)
    args=['--module','reader='+str(module)]
    run('use-stock-reader',cli,'build',project,'--target-library',stock,'-o',app,*args)
    assert run('read-stock',app).stdout=='131 131 -1 91\n'
    stale=run('reject-stock-reader-on-alternate',cli,'build',project,'--target-library',reference/manifest,
              '-o',app,*args,expected=1)
    assert 'Incompatible Clyth module: reader' in stale.stderr
    run('compile-reader-on-alternate',cli,'build-module',helper,'--name','reader','--target-library',
        reference/manifest,'-o',module)
    run('use-rebuilt-reader',cli,'build',project,'--target-library',reference/manifest,'-o',app,*args)
    assert run('read-rebuilt',app).stdout=='131 131 -1 91\n'
    if len({t['frontend'] for t in choices.values()})!=1:
        raise ValueError('compiler changed across target selection')
    (work/'qualification.json').write_text(json.dumps({'commands':records,'results':choices},indent=2)+'\n')
    print(f'{len(records)} checks passed; independent row handles work on hits, misses and replacements.')
if __name__=='__main__':
    main()
