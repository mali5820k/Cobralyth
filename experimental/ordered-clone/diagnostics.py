# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Diagnostic relinks of the exact timed object. Keep counters and instrumentation out of timings."""
import argparse
import gzip
import json
import os
import re
import subprocess
from measure import HERE, ROOT, SDK, WORK, OUT, run, sha

PHASES=('insert','copy','sequence','permutation','replace','erase')
LANES=('production','partitioned','column-leaf','column-shared')
def diagnostics(dest,lanes=LANES):
    os.sched_setaffinity(0,{2})
    dest.mkdir(parents=True,exist_ok=True)
    result={}
    for lane in lanes:
        sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
        cc=sdk/'libexec/zig-c.sh'
        objs=[sdk/'lib'/name for name in ('platform.o','standard.o','allocator.o')]
        for case,program in [('upper32','fixed'),('mixed-growth','mixed'),('original','legacy')]:
            name=f'{lane}-{program}'
            ir=WORK/(name+'.ll'); app=WORK/name; folder=WORK/case if program!='legacy' else WORK
            prefix=WORK/(name+'-ordering')
            obj=prefix.with_suffix('.o'); run(cc,'-g0','-c',ir,'-o',obj,stderr=subprocess.DEVNULL)
            row=dict(source=sha(ir),elf=sha(app),peakKiB=[])
            result[lane+'/'+case]=row
            for _ in range(5):
                rss=WORK/'ordering-rss'
                run('/usr/bin/time','-f','%M','-o',rss,app,cwd=folder,stdout=subprocess.DEVNULL)
                row['peakKiB'].append(int(rss.read_text()))
            renamed=[]
            for original in [obj,*objs[:2]]:
                local=WORK/('ordered-audit-'+original.name)
                run('objcopy',*[arg for n in ('malloc','calloc','realloc','free') for arg in ('--redefine-sym',n+'=provider_'+n)],original,local)
                renamed.append(local)
            binary=WORK/'ordered-memory'
            run(cc,*renamed,ROOT/'experimental/containers/controls/allocation-audit.c',objs[-1],'-g0','-Wl,--gc-sections','-o',binary)
            proc=run(binary,cwd=folder,capture_output=True,text=True)
            m=re.search(r'PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)',proc.stderr)
            assert m and m.groups()[2:]==('0','0')
            row.update(dict(zip(['attempts','peakRequestedBytes','liveAllocations','liveBytes'],map(int,m.groups()))))
            if program=='legacy':continue
            pmu=WORK/(name+'-ordered-pmu')
            timed=WORK/(name+'-counter.o')
            run('objcopy','--redefine-sym','clyth_nativeMonotonicNanos=observe_timer',obj,timed)
            run(cc,timed,ROOT/'experimental/probe-reuse/phase-counters.c',*objs,'-g0','-Wl,--gc-sections','-o',pmu)
            row['counterSamples']=[]
            for _ in range(5):
                p=subprocess.run([pmu],cwd=folder,capture_output=True,text=True)
                if p.returncode==77:
                    row['unavailable']=p.stderr.strip();break
                p.check_returncode()
                marks=[list(map(int,line.split()[1:])) for line in p.stderr.splitlines() if line.startswith('PMU ')]
                assert len(marks)==12
                samples={}
                for index,phase in enumerate(PHASES):
                    delta=[y-x for x,y in zip(marks[index*2],marks[index*2+1])]
                    n=65536-(phase=='erase')
                    samples[phase]=dict(zip(('enabled','running','instructions','cycles','branches','branchMisses','cacheMisses'),delta))
                    samples[phase]['operations']=n
                row['counterSamples'].append(samples)
            if lane.startswith('column'):
                # Count successful admissions in the actual binary independently of timing.
                # acquireDenseChildren is reached only after verifying every stored key.
                code=ir.read_text()
                pattern=r'(^define internal i1 @k\.status\.intrinsic_Buckets[^\n]*?\.acquireDenseChildren\([^\n]*\) [^\n{]*\{\n(?:entry:\n)?)'
                code,count=re.subn(pattern,r'\1  call void @observed_copy()\n',code,flags=re.M)
                assert count==1
                marker=prefix.with_suffix('.c')
                marker.write_text('#include <stdio.h>\nstatic unsigned copies; void observed_copy(void){++copies;}\n__attribute__((destructor)) static void report(void){fprintf(stderr,"%u\\n",copies);}\n')
                src=prefix.with_suffix('.ll')
                src.write_text(code+'\ndeclare void @observed_copy()\n')
                run(cc,src,marker,*objs,'-g0','-Wl,--gc-sections','-o',prefix,stderr=subprocess.DEVNULL)
                row['certifiedCopies']=int(run(prefix,cwd=folder,capture_output=True,text=True).stderr)
            # Store the exact optimized code covering the get/put loops and library callees.
            for suffix,args in [('opt.ll',['-S','-emit-llvm']),('s',['-S'])]:
                path=WORK/(name+'-qualified.'+suffix)
                run(cc,*args,'-g0',ir,'-o',path,stderr=subprocess.DEVNULL)
                pattern=(r'^define [^\n]*?(?:intrinsic_Buckets[^\n]*?\.(?:get|place|exactRow|lookupRow|removeWithHooks|removeOrdinary|remove)|[\w.$]*intrinsic_RegularRemove|f\.main)\([^\n]*\).*?^}' if suffix=='opt.ll' else
                         r'^((?:[\w.$]*intrinsic_Buckets[\w.$]*\.(?:get|place|exactRow|lookupRow|removeWithHooks|removeOrdinary|remove)|[\w.$]*intrinsic_RegularRemove|f\.main)):[^\n]*\n.*?^\s*\.size\s+\1,[^\n]*')
                chunks=[m[0] for m in re.finditer(pattern,path.read_text(),re.M|re.S)]
                assert chunks
                (dest/(name+'.'+suffix+'.gz')).write_bytes(gzip.compress('\n'.join(chunks).encode(),mtime=0))
    with (dest/'diagnostics.json').open('x') as f:json.dump(result,f,indent=2)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=type(OUT),default=OUT);p.add_argument('--lanes',nargs='+',default=LANES);a=p.parse_args();diagnostics(a.out,a.lanes)
