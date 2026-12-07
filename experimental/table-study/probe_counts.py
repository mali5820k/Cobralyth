# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count metadata reads and candidate comparisons in a separate diagnostic executable."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('sdk',type=Path);ap.add_argument('ir',type=Path)
    ap.add_argument('out',type=Path);ap.add_argument('datasets',nargs='+',type=Path)
    ap.add_argument('--managed',action='store_true')
    ap.add_argument('--clone',action='store_true',help='count hash, slot claim and child-owner copy calls in the two managed clone phases')
    args=ap.parse_args()
    if args.clone and not args.managed:ap.error('--clone requires --managed')
    original=args.ir.read_bytes();sdk=args.sdk.resolve();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    ir=original.decode().replace('@clyth_nativeMonotonicNanos(', '@probe_clock(')
    fields=['cc_tag_loads','group_mask_loads','payload_equality_candidates']
    if args.clone:fields=['hashAddress','claim','acquireChildOwners']
    lines=[];entry=None;table=False;sites=[0,0,0]
    for line in ir.splitlines():
        if line.startswith('define '):
            table='@k.result.intrinsic_Buckets.' in line or '@k.status.intrinsic_Buckets.' in line
            entry=None
            if table:
                if args.clone:
                    entry=next((i for i,field in enumerate(fields) if '.'+field+'(' in line),None)
                elif '.matches(' in line:entry=2
        elif line=='}':table=False;entry=None
        counter=None
        if table and not args.clone:
            if ' = load i16, ptr ' in line and '!tbaa !6' in line:counter=0
            if ' = load <16 x i8>,ptr ' in line:counter=1
        if entry is not None and line=='entry:':
            lines.append(line);line='';counter=entry
        if counter is not None:
            sites[counter]+=1;lines.append(f'  call void @probe_visit(i32 {counter})')
        lines.append(line)
    if not any(sites[:2]) or (not args.clone and not sites[2]):raise ValueError(('instrumentation sites',sites))
    (out/'probe.ll').write_text('\n'.join(lines)+'\ndeclare void @probe_visit(i32)\n')
    (out/'observe.c').write_text('''#include <stdint.h>
#include <stdio.h>
static uint64_t visits[3];
extern uint64_t clyth_nativeMonotonicNanos(void);
void probe_visit(int i){visits[i]++;}
uint64_t probe_clock(void){
 fprintf(stderr,"PROBE %llu %llu %llu\\n",(unsigned long long)visits[0],
   (unsigned long long)visits[1],(unsigned long long)visits[2]);
 visits[0]=visits[1]=visits[2]=0;return clyth_nativeMonotonicNanos();
}
''')
    subprocess.run([sdk/'libexec/zig-c.sh','-g0','-Wl,--gc-sections',out/'probe.ll',out/'observe.c',
                    sdk/'lib/platform.o',sdk/'lib/standard.o',sdk/'lib/allocator.o','-o',out/'probe'],check=True)
    runs={}
    for directory in args.datasets:
        result=subprocess.run([out/'probe'],cwd=directory,capture_output=True,text=True,check=True)
        events=[list(map(int,m.groups())) for m in re.finditer(r'^PROBE (\d+) (\d+) (\d+)$',result.stderr,re.M)]
        if args.managed:
            assert len(events)==14 and len(result.stdout.splitlines())==7
            phases={'set.mixed':events[5]};size=524288
            if args.clone:phases={'set.copy':events[3],'map.copy':events[11]};size=262144
        else:
            assert len(events)==11 and len(result.stdout.splitlines())==9
            phases={'map.replace':events[2],'map.hit':events[3],'map.miss':events[4]};size=int(result.stdout.splitlines()[0].split()[1])
        runs[directory.name]=dict(operations=size,phases=phases)
    (out/'counts.json').write_text(json.dumps(dict(source_llvm=hashlib.sha256(original).hexdigest(),
        fields=fields,sites=sites,runs=runs),indent=2)+'\n')

if __name__=='__main__':main()
