# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build matched musl programs and time alternating pairs on one available CPU."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("compiler", type=Path)
parser.add_argument("out", type=Path)
parser.add_argument("--cpu", type=int)
parser.add_argument("--pairs", type=int, default=9)
args = parser.parse_args()
root = Path(__file__).resolve().parents[3]
c_source = root/'benchmarks/c/matched'
clyth_source = root/'benchmarks/clyth/matched'
cli = args.compiler.resolve(strict=True)
out = args.out.resolve()
out.mkdir(parents=True, exist_ok=True)
allowed = os.sched_getaffinity(0)
cpu = min(allowed) if args.cpu is None else args.cpu
if cpu not in allowed or args.pairs < 3:
    parser.error("select an allowed CPU and at least three trial pairs")
env = os.environ.copy()
for key, folder in [('TMPDIR','tmp'), ('ZIG_GLOBAL_CACHE_DIR','zig-global'), ('ZIG_LOCAL_CACHE_DIR','zig-local')]:
    (out/folder).mkdir(exist_ok=True)
    env[key] = str(out/folder)
sdk = next(cli.parents[1].glob('zig/*/*/zig'))
env.update(CLYTH_ZIG=str(sdk), CLYTH_ZIG_TARGET=platform.machine()+'-linux-musl',
           CLYTH_ZIG_STATIC='1', CLYTH_PRODUCTION_LTO='off')
commands = []
def build(*args):
    command = list(map(str,args))
    commands.append(command)
    subprocess.run(command, cwd=out, env=env, check=True)
build(cli, 'build', clyth_source/'workload.clyth', '--emit-llvm', out/'workload.ll', '-o', out/'clyth')
build(root/'scripts/zig-c.sh','-g0','-s','-Wl,--gc-sections','-ffunction-sections','-fdata-sections',
      '-I'+str(root/'third-party/cc'), '-I'+str(root/'third-party/rapidhash'), c_source/'reference.c','-o',out/'cc')
def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
n = 16384
key = lambda i: (i * 40503) & (n-1)
fullsum = n*(n-1)//2
cases = {}
for family, operations in [('vector','growth lookup iterate erase insert'), ('list','insert lookup iterate snapshot_iterate erase'),
                           ('textmap','insert rehash lookup erase'), ('textset','insert rehash lookup erase'), ('map','growth lookup iterate snapshot_iterate erase insert'), ('set','growth lookup iterate snapshot_iterate erase insert')]:
    for op in operations.split():
        count, answer = n, n
        if op in ('iterate','snapshot_iterate') or family=='vector' and op in ('erase','lookup') or (family in ('map','textmap') and op=='lookup'):
            answer = fullsum
        if (family,op)==('list','lookup'):
            count, answer = 256, sum(key(key(i)) for i in range(256))
        cases[family+'.'+op] = (count, answer)
for family in ['vector','list','map','set']:
    cases[family+'.copy']=(n,n)
binary=bytes(range(16))*1024
cases.update({
    'string.growth':(1024,len(binary)), 'string.index':(n,sum(binary)), 'string.iterate':(n,sum(binary)),
    'string.copy':(256,256), 'string.slice':(256,256),
    'string.find':(n,sum(binary.find(bytes([13,14,15]),i) for i in range(n))),
    'string.remove_last':(256,sum(binary[:256]))
})
count=2048
for family,ops in [('record_vector','growth copy iterate'),('record_list','insert copy transfer'),
                   ('record_map','insert copy get_copy'),('record_set','insert copy erase')]:
    for op in ops.split():
        cases[family+'.'+op]=(count,count*(count-1)//2 if op in ['iterate','transfer','get_copy'] else count)
for phase, repetitions in [('record_vector.field_index',count), ('array.string_index',n), ('vector.string_index',n)]:
    cases[phase]=(repetitions, repetitions//32 * 31 * ord('r'))
records=[]
os.sched_setaffinity(0,{cpu})
for index in range(-1,args.pairs):
    for program in (('cc','clyth') if index%2==0 else ('clyth','cc')):
        text = subprocess.check_output([out/program],cwd=out,env=env,text=True)
        checks = {}
        for row in text.splitlines():
            name, elapsed, count, total = row.split()
            if name in checks or int(elapsed)<=0:
                raise RuntimeError(row)
            checks[name] = (int(count),int(total))
            if index>=0:
                records.append(dict(pair=index,program=program,phase=name,ns=int(elapsed),operations=int(count),checksum=int(total)))
        if checks != cases:
            raise RuntimeError(f'{program} emitted unexpected results: {checks}')
summary={}
for name in cases:
    values={}
    for program in ('cc','clyth'):
        samples=[r['ns']/r['operations'] for r in records if r['phase']==name and r['program']==program]
        median=statistics.median(samples)
        values[program]=dict(median_ns_op=median,median_ops_s=1e9/median,min_ns_op=min(samples),max_ns_op=max(samples))
    values['ratio']=values['clyth']['median_ns_op']/values['cc']['median_ns_op']
    summary[name]=values
inputs=[cli,cli.parents[1]/'libexec/frontend',cli.parents[1]/'lib/platform.o',cli.parents[1]/'lib/standard.o',*(cli.parents[1]/"lib").glob("allocator.o"),
        clyth_source/'workload.clyth',c_source/'reference.c',root/'third-party/cc/cc.h',root/'third-party/rapidhash/rapidhash.h',
        out/'workload.ll',out/'cc',out/'clyth']
(out/'results.json').write_text(json.dumps(dict(cpu=cpu,cpu_model=next((line.partition(":")[2].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")),platform.machine()),host=platform.platform(),pairs=args.pairs,warmup_pairs=1,
    timer='CLOCK_MONOTONIC (within process)',zig=subprocess.check_output([sdk,'version'],text=True).strip(),
    flags=['-O2','-g0','-static','musl','no LTO'],commands=commands,hashes={str(p):digest(p) for p in inputs},
    measurements=records,summary=summary),indent=2)+'\n')
for name,v in summary.items():
    print(f"{name:22} CC {v['cc']['median_ns_op']:8.2f}  Clyth {v['clyth']['median_ns_op']:8.2f} ns/op  {v['ratio']:.2f}x")
