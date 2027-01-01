#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the same applications with frozen V1, rev2 and an alternate collection provider."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[4]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,default=ROOT,help='Cobralyth source checkout with original workloads')
    parser.add_argument('--baseline', required=True, type=Path, help='frozen V1 SDK')
    parser.add_argument('--sdk', required=True, type=Path, help='candidate SDK')
    parser.add_argument('--selection', required=True, type=Path, help='completed collections-check.py directory')
    parser.add_argument('--work', required=True, type=Path, help='new output directory')
    args = parser.parse_args()
    root=args.source_root.resolve(strict=True)
    baseline=args.baseline.resolve(strict=True)
    sdk=args.sdk.resolve(strict=True)
    selection=args.selection.resolve(strict=True)
    reference=selection/'reference/manifest.json'
    assert (selection/'qualification.json').is_file()
    work=args.work.resolve()
    work.mkdir(parents=True)
    env=os.environ|{'TMPDIR':str(work),'XDG_DATA_HOME':str(selection/'user targets'),
                    'ZIG_GLOBAL_CACHE_DIR':str(root/'.build/architecture/zig-global'),
                    'ZIG_LOCAL_CACHE_DIR':str(root/'.build/architecture/zig-local'),
                    'CLYTH_PRODUCTION_LTO':'off'}
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    def run(label,*args,expected=0):
        cmd=list(map(str,args))
        out=subprocess.run(cmd,cwd=work,env=env,text=True,capture_output=True)
        (work/(label+'.log')).write_text(json.dumps(cmd)+'\n'+out.stdout+out.stderr)
        if out.returncode!=expected:
            raise RuntimeError((label,out.returncode,out.stderr))
        return out.stdout
    variants={'v1':(baseline,[]),'rev2':(sdk,[]),'reference':(sdk,['--target-library',reference])}
    workloads={'fusion':(root/'experimental/probe-reuse/fusion-contract.clyth','safe'),
               'observable':(root/'experimental/probe-reuse/observable-key.clyth','custom'),
               'index':(root/'experimental/containers/tests/source-index.clyth','recordWord'),
               'delegate':(root/'tests/conformance/projected-delegate.clyth','main'),
               'delegate-throw':(root/'tests/conformance/projected-delegate-failure.clyth','main')}
    (work/'source-index.input').write_bytes(b'fn add(x,y) X + Y; FN ADD2(x) x+1;')
    observations={}
    for name,(installed,flags) in variants.items():
        for case,(src,entry) in workloads.items():
            label=name+'-'+case
            exe=work/label
            ir=exe.with_suffix('.ll')
            run(label+'-build',installed/'bin/clythc','build',src,'-o',exe,'--emit-llvm',ir,*flags)
            stdout=run(label+'-run',exe,expected=int(case=='delegate-throw'))
            if case=='index':
                assert stdout=='fn 2\nadd 1\nx 4\ny 2\nADD2 1\n',(case,stdout)
            else:
                assert not stdout
            run(label+'-abi',installed/'libexec/audit_no_gnu_abi.sh',exe)
            textSection=work/(label+'.text')
            run(label+'-text','objcopy','--dump-section','.text='+str(textSection),exe)
            raw=ir.read_text()
            pat=r'^define[^\n]* @(?:k.result|k.status|f)\.'+entry+r'\([^\n]*\n.*?^}'
            bodies=re.findall(pat,raw,re.MULTILINE|re.DOTALL)
            assert bodies,entry
            body='\n'.join(bodies)
            (work/(label+'.function.ll')).write_text(body+'\n')
            methodCalls=re.findall(r'\bcall\b[^\n@]*@([\w.]+)\(',body)
            counts={n:sum(c.endswith('.'+n) for c in methodCalls) for n in
                    ['contains_key','contains','get','put','place','queryHash','lookupRow','insertMissing']}
            if case in ('fusion','index'):
                if name=='reference':
                    assert counts['contains_key']+counts['contains']==1 and counts['get']==1 and counts['lookupRow']==0,(name,case,counts)
                else:
                    assert counts['lookupRow']==1 and counts['contains_key']==0 and counts['get']==0,(name,case,counts)
            if case=='observable':
                assert counts['lookupRow']==0 and counts['contains_key']+counts['contains']==1 and counts['get']==1,(name,case,counts)
            if case=='delegate':
                expected=['k.result.mutate','k.result.Reader.value','k.result.Reader.value',
                          'k.result.Reader.adjust','k.result.Outer.checked']
                relevant=[s for s in methodCalls if s=='k.result.mutate' or '.Reader.' in s or '.Outer.' in s]
                assert relevant==expected,(name,case,relevant)
            if case=='delegate-throw':
                assert any(s.endswith('.Calculator.divide') for s in methodCalls)
                assert not any(s.endswith('.Operation.discard') for s in methodCalls)
                assert 'division by zero' in (work/(label+'-run.log')).read_text()
            observations[label]={'compiler':sha(installed/'libexec/frontend'),'input':sha(src),'llvm':sha(ir),
                                 'native':sha(exe),'textSha256':sha(textSection),'textBytes':textSection.stat().st_size,
                                 'entry':entry,'sourceCallCounts':counts,'stdout':stdout,'exit':int(case=='delegate-throw')}
    (work/'comparison.json').write_text(json.dumps(observations,indent=2)+'\n')
    print(f'{len(observations)} native executions with expected results, ELF ABI checks and caller-level LLVM checks.')
    for case in workloads:
        a=observations['v1-'+case]
        b=observations['rev2-'+case]
        print(case, 'V1/rev2 .text identical:',a['textSha256']==b['textSha256'],'bytes:',a['textBytes'],b['textBytes'])
if __name__=='__main__':
    main()
