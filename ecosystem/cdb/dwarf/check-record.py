#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise automatic CDB capture, replay, input divergence and rejection of stale debug artifacts."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def check(directory, cdb):
    src = directory / 'application with spaces.clyth'
    src.write_text('''int32 total(int32 scale,int32 count) {
    return scale + count;
}
int32 main() {
    ProcessControl process = new ProcessControl();
    int32 count = 40;
    int32 scale = process.argumentByte(1,0);
    while (count < 42) {
        int32 last = total(scale,count);
        count = count + 1;
    }
    return 0;
}
''')
    exe = directory / 'program with spaces'
    def run(*args, ok=True):
        p = subprocess.run(args, cwd=directory, capture_output=True, text=True, timeout=120)
        if (p.returncode == 0) != ok:
            raise ValueError(f'{args}: status {p.returncode}: {p.stdout} {p.stderr}')
        return p
    build = [sys.executable, '-B', HERE/'build.py', src, '--line', '2', '--line', '9',
             '--watch', '2:scale', '--watch', '2:count', '--watch', '9:count', '--watch', '9:scale']
    run(*build, '-o', exe)
    def capture(name, arg, options=(), ok=True):
        file = directory/name
        result = run(sys.executable, '-B', HERE/'record.py', '--cdb', cdb, *options,
                     '-o', file, exe, arg, ok=ok)
        if not ok and file.exists():
            raise ValueError('failed recording published output')
        return result
    a, b, changed = [directory/n for n in ('first','second','changed')]
    capture(a.name, 'A')
    capture(b.name, 'A')
    capture(changed.name, 'B')
    assert a.read_bytes() == b.read_bytes()
    assert 'agree' in run(cdb, 'diff', a, b).stdout
    delta = run(cdb, 'diff', a, changed, ok=False)
    assert delta.returncode == 3 and '0x41' in delta.stdout and '0x42' in delta.stdout
    rows = run(cdb,'timeline',a).stdout
    assert all(rows.count(s)==2 for s in ('count = 0x28','count = 0x29'))
    assert rows.count('scale = 0x41')==4 and rows.count('[native stack]')==4
    assert rows.count('k.result.total')>=2
    stops=[(int(m[1]),int(m[2])) for m in re.finditer(r'^step (\d+).*? line  thread 1  frame (\d+)',rows,re.M)]
    assert [f for _,f in stops]==[1,2,1,3],stops
    first,callee,again,_=[step for step,_ in stops]
    assert f'step {again} ' in run(cdb,'line-over',a,str(first)).stdout
    assert f'step {again} ' in run(cdb,'line-out',a,str(callee)).stdout
    assert f'step {callee} ' in run(cdb,'line-back',a,str(again)).stdout
    assert f'step {callee} ' in run(cdb,'line-next',a,str(first)).stdout
    callers=run(cdb,'stack',a,str(callee),'1').stdout.splitlines()
    assert len(callers)==2 and 'k.result.total' in callers[0] and 'k.result.main' in callers[1]
    assert 'count = 0x28' in run(cdb,'get',a,str(callee),'1','count').stdout
    assert run(cdb,'get',a,str(again),'2','count',ok=False).returncode==3
    limited=capture('incomplete','A',['--max-stops','1'],ok=False)
    assert 'maximum number of stops exceeded' in limited.stderr
    meta=Path(str(exe)+'.cdb.json')
    original=meta.read_bytes()
    receipt=json.loads(original)
    receipt['activationSites'].pop()
    meta.write_text(json.dumps(receipt))
    assert 'native activation symbols disagree' in capture('missing-boundary','A',ok=False).stderr
    meta.write_bytes(original)
    src.write_text(src.read_text()+'// stale source\n')
    assert 'differ from debug receipt' in capture('stale','A',ok=False).stderr
    shutil.copyfile(a, directory.parent/'automatic.cdbt')
    return dict(identicalNativeRuns=True, watchedSites=2, watchedLocalsPerSite=2, stops=4,
                changedProcessArgumentDetected=True, watchValues=['0x28','0x29','0x41'],
                traceSha256=hashlib.sha256(a.read_bytes()).hexdigest(),
                repeatedCaller=True, distinctCallees=True, callerLocals=True, verifiedSourceStepping=True,
                partialAndStaleRejected=True, missingActivationRejected=True, sdk=json.loads(Path(str(exe)+'.cdb.json').read_bytes())['sdk'])


def check_workers(directory, cdb):
    # Test per-thread behaviour without placing an order on worker scheduling.
    src=HERE/'activation.clyth'
    exe=directory/'recursive'
    def checked(*cmd):
        return subprocess.check_output(cmd,text=True,timeout=120)
    checked(sys.executable,'-B',HERE/'build.py',src,'--line','5','--watch','5:n',
            '--line','7','--watch','7:child','--line','10','--watch','10:seed',
            '--line','16','--watch','16:a','-o',exe)
    trace=directory/'recursive.cdbt'
    for index in range(3):
        target = trace if index == 0 else directory/f'worker-repeat-{index}.cdbt'
        checked(sys.executable,'-B',HERE/'record.py','--cdb',cdb,'-o',target,exe)
        repeated = checked(cdb,'timeline',target).splitlines()
        assert sum('  enter  thread ' in row for row in repeated)==10
        assert sum('  leave  thread ' in row for row in repeated)==10
        assert sum('  line  thread ' in row for row in repeated)==15
    rows=checked(cdb,'timeline',trace)
    root_re=re.compile(r'^step (\d+).*? (enter|leave)  thread (\d+)  frame (\d+)  k.result.(\w+)$',re.M)
    begin=[(thread,frame,fn) for _,kind,thread,frame,fn in root_re.findall(rows) if kind=='enter']
    end=[(thread,frame,fn) for _,kind,thread,frame,fn in root_re.findall(rows) if kind=='leave']
    assert len(begin)==10 and sorted(begin)==sorted(end)
    assert len({frame for _,frame,_ in begin})==10
    assert len({thread for thread,_,fn in begin if fn=='worker'})==2
    sites=re.findall(r'^step (\d+)  .+?:(\d+):1  line  thread (\d+)  frame (\d+)',rows,re.M)
    assert len(sites)==15
    for thread in {t for t,_,fn in begin if fn=='worker'}:
        first=next(int(index) for index,_,t,_ in sites if t==thread)
        assert f'step {first} ' in checked(cdb,'line-next',trace,'0',thread)
    worker_seeds=[]
    max_depth=0
    for index,line,thread,frame in sites:
        if line=='5':
            frames=checked(cdb,'stack',trace,index,thread).splitlines()
            max_depth=max(max_depth,len(frames))
            assert f'frame {frame}  k.result.descend' in frames[0] and 'k.result.worker' in frames[-1]
            worker_frame=frames[-1].split('  frame ')[1].split()[0]
            seed=checked(cdb,'get',trace,index,worker_frame,'seed')
            assert 'seed = 0x2' in seed or 'seed = 0x3' in seed
            worker_seeds.append(seed.split('seed = ')[-1].strip())
            out=checked(cdb,'get',trace,index,frame,'n')
            if 'n = 0x0' in out:
                stepout=checked(cdb,'line-out',trace,index)
                assert ':7:1  line' in stepout and f' thread {thread} ' in stepout
    assert max_depth==5 and set(worker_seeds)=={'0x2','0x3'}
    shutil.copyfile(trace,directory.parent/'recursive.cdbt')
    return dict(threads=3,recursiveInvocations=7,actualActivations=10,stops=15,repeatedCaptures=3,
                maximumObservedDepth=max_depth,workerSeeds=sorted(set(worker_seeds)),
                traceSha256=hashlib.sha256(trace.read_bytes()).hexdigest())


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cdb',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    params=parser.parse_args()
    out=params.out.resolve();out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=out) as temporary:
        cdb=params.cdb.resolve(strict=True)
        evidence=check(Path(temporary),cdb)
        evidence['workers']=check_workers(Path(temporary),cdb)
    (out/'capture-qualification.json').write_text(json.dumps(evidence,indent=2)+'\n')
