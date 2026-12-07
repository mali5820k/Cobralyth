# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare generated hot paths and interleave the extra algorithm-matched C control."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from verified_inputs import recorded_digest
import re
import statistics
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('before', type=Path, help='previous public compiler')
parser.add_argument('after', type=Path, help='candidate public compiler')
parser.add_argument('matrix', type=Path, help='candidate native_matrix.py output')
parser.add_argument('out', type=Path)
parser.add_argument('--previous-matrix', type=Path, help='also extract the original collection equality and lookup bodies')
args = parser.parse_args()
root = Path(__file__).resolve().parents[3]
src = root/'benchmarks/c/matched'
out = args.out.resolve()
out.mkdir(parents=True, exist_ok=True)
matrix = args.matrix.resolve()
receipt = json.loads((matrix/'results.json').read_text())
old, new = [p.resolve(strict=True) for p in (args.before, args.after)]
prefix = new.parents[1]
env = os.environ | dict(TMPDIR=str(out), ZIG_GLOBAL_CACHE_DIR=str(matrix/'zig-global'),
    ZIG_LOCAL_CACHE_DIR=str(matrix/'zig-local'), CLYTH_ZIG=str(next(prefix.glob('zig/*/*/zig'))),
    CLYTH_ZIG_TARGET=os.uname().machine+'-linux-musl', CLYTH_PRODUCTION_LTO='off', CLYTH_ZIG_STATIC='1')
cc = prefix/'libexec/zig-c.sh'
commands = []
def run(*argv, **kw):
    commands.append(list(map(str,argv)))
    return subprocess.run(argv, cwd=out, env=env, check=True, **kw)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

if any(digest(p)!=recorded_digest(receipt['hashes'],p) for p in [prefix/'libexec/frontend',matrix/'clyth']):
    raise ValueError('candidate artifacts differ from the timed build')

# Keep emitted Core operands/CFG (streamed as LLVM), optimized LLVM, and final
# object disassembly for the same externally callable source functions.
probe = root/'tests/conformance/access-effects.clyth'
paths = ['f.sumBytes','f.dynamicByte','f.wideElement','f.searchBytes','k.result.searchBytes','k.result.core_string_find_from','f.core_string_find_from','f.core_string_remove_last']
def evidence(tag, source, functions, *flags):
    opt = out/(tag+'.opt.ll')
    obj = out/(tag+'.o')
    run(cc, '-g0','-Wno-override-module',*flags,'-S','-emit-llvm',source,'-o',opt)
    run(cc, '-g0','-Wno-override-module',*flags,'-c',source,'-o',obj)
    for form, file in [('opt',opt), ('input',source)]:
        if file.suffix!='.ll': continue
        text = file.read_text()
        for name in functions:
            match = re.search(r'^define [^\n]*@'+re.escape(name)+r'\([^\n]*[\s\S]*?^}',text,re.M)
            if match:
                (out/f'{tag}-{name}.{form}.ll').write_text(match[0]+'\n')
    for name in functions:
        data = run('objdump','-drw','--disassemble='+name,obj,capture_output=True).stdout
        if ('<'+name+'>:').encode() in data:
            (out/f'{tag}-{name}.asm').write_bytes(data)
for tag,compiler in [('before',old),('after',new)]:
    raw=out/(tag+'.ll')
    run(compiler,'build',probe,'--emit-llvm',raw,'-o',out/(tag+'-probe'))
    run(out/(tag+'-probe'))
    evidence(tag,raw,paths)
def reachable_code(ir, entry):
    bodies = {m[1]: m[0] for m in re.finditer(r'^define [^\n]*?@([^ (]+)\([^\n]*[\s\S]*?^}', ir, re.M)}
    pending = [entry]
    reached = set()
    while pending:
        name = pending.pop()
        if name in reached:
            continue
        reached.add(name)
        calls = re.findall(r'\b(?:call|invoke)\s+[^@\n]*@([^ (]+)\(', bodies[name])
        pending.extend(callee for callee in calls if callee in bodies)
    return "\n".join(bodies[name] for name in sorted(reached)), sorted(reached)

ir = (out/'after.opt.ll').read_text()
closures = {}
for name in ['f.sumBytes', 'f.searchBytes', 'f.dynamicByte', 'f.wideElement']:
    hot, closures[name] = reachable_code(ir, name)
    if name in ('f.sumBytes','f.searchBytes'):
        if any(op in hot for op in ['@clyth_failed(', '@clyth_io_failed(', '@malloc(']):
            raise ValueError(f'redundant runtime operation reachable from {name}')
        if name=='f.searchBytes' and 'load <16 x i8>' not in hot:
            raise ValueError('optimized search did not reach a native lane group')
    elif '@clyth_io_failed(' not in hot or '@clyth_failed(' in hot:
        raise ValueError(f'incorrect exceptional edge in {name}')
(out/'optimized-callees.json').write_text(json.dumps(closures,indent=2)+'\n')
include='-I'+str(root/'third-party/cc')
native=src/'access-reference.c'
evidence('native',native,['find_from','remove_last','sum_bytes'],include)
evidence('cc',src/'reference.c',['main'],include,'-I'+str(root/'third-party/rapidhash'))
methods=['f.BenchRow.equals','f.ccFindKey.G.6_string.E','f.Set.G.8_BenchRow.E.remove']
evidence('matrix',matrix/'workload.ll',['f.benchStrings','k.result.benchStrings','k.result.core_string_find_from','f.benchRecords','f.main',*methods])
if args.previous_matrix:
    previous=args.previous_matrix.resolve()
    first=json.loads((previous/'results.json').read_text())
    if recorded_digest(first['hashes'],root/'benchmarks/clyth/matched/workload.clyth')!=recorded_digest(receipt['hashes'],root/'benchmarks/clyth/matched/workload.clyth'):
        raise ValueError('collection workloads differ')
    if digest(previous/'workload.ll')!=first['hashes'][str(previous/'workload.ll')]:
        raise ValueError('previous workload IR differs from its receipt')
    evidence('old-matrix',previous/'workload.ll',methods)
if '@malloc(' in (out/'matrix-f.BenchRow.equals.opt.ll').read_text():
    raise ValueError('record equality materialized a temporary string')
control=out/'native-control'
run(cc,'-g0','-s','-Wl,--gc-sections','-ffunction-sections','-fdata-sections',include,native,'-o',control)

expected = {r['phase']:(r['operations'],r['checksum']) for r in receipt['measurements'] if r['phase'] in ('string.find','string.remove_last')}
os.sched_setaffinity(0,{receipt['cpu']})
samples = {p:{k:[] for k in expected} for p in ['clyth','native']}
for trial in range(-1,18):
    for label in (['clyth','native'] if trial%2==0 else ['native','clyth']):
        exe=matrix/'clyth' if label=='clyth' else control
        seen={}
        for row in run(exe,capture_output=True,text=True).stdout.splitlines():
            phase,ns,n,total=row.split()
            if phase in expected:
                seen[phase]=(int(n),int(total))
                if trial>=0: samples[label][phase].append(int(ns)/int(n))
        if seen!=expected: raise ValueError(f'{label} checksum differs: {seen}')
medians={p:{k:statistics.median(v) for k,v in phases.items()} for p,phases in samples.items()}
(out/'control.json').write_text(json.dumps(dict(medians=medians,samples_ns_op=samples,
    checks=expected,cpu=receipt['cpu'],commands=commands,hashes={str(p):digest(p) for p in [probe,native,old.parents[1]/'libexec/frontend',prefix/'libexec/frontend',control,matrix/'clyth']}),indent=2)+'\n')
print(json.dumps(medians,indent=2))
