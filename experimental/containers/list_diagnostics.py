# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count allocations inside each list timing boundary; measure whole-process peak RSS separately."""
import argparse
import json
from pathlib import Path
import subprocess
import diagnostics
from build import QUALIFIED
from measure import toolchain


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('area',type=Path)
    a=ap.parse_args().area.resolve()
    receipt=json.loads((a/'receipt.json').read_text())
    if receipt['release']!=QUALIFIED.name:raise ValueError('selected release differs from timing run')
    result={};env=toolchain();out=a/'diagnostics';out.mkdir(exist_ok=True)
    diagnostics.OUT=out
    for lane,cmd in receipt['commands'].items():
        obj=out/(lane+'.o')
        if lane=='clyth':
            compile_cmd=[QUALIFIED/'libexec/zig-c.sh','-O2','-g0','-Wno-override-module','-c',a/'list.ll','-o',obj]
            objects=[obj,QUALIFIED/'lib/platform.o',QUALIFIED/'lib/standard.o']
        else:
            compile_cmd=cmd[:-2]+['-c','-o',obj]
            objects=[obj]
        subprocess.run(compile_cmd,cwd=out,env=env,check=True)
        diag=diagnostics.diag_exe('list',lane,objects,False)
        for idx,size in enumerate((1024,65536)):
            for op in range(1,6):
                (a/'list.bin').write_bytes(bytes([op,idx]))
                args=[] if lane=='clyth' else [str(op),str(size)]
                base=['taskset','-c',str(receipt['cpu'])]
                audit=subprocess.run([*base,diag,*args],cwd=a,capture_output=True,check=True,text=True)
                _,n=map(int,audit.stdout.split())
                rows=[list(map(int,s.split()[1:])) for s in audit.stderr.splitlines() if s.startswith('ALLOC ')]
                if n!=size or len(rows)!=1:raise ValueError((lane,op,audit.stderr))
                rss=[]
                for _ in range(3):
                    clean=subprocess.run(['/usr/bin/time','-f','%M',*base,a/lane,*args],cwd=a,capture_output=True,check=True,text=True)
                    rss.append(int(clean.stderr))
                result[f'{lane}.{size}.{op}']=dict(operations=size,timed_counts=rows[0][1:],columns=['malloc','calloc','realloc','free','bytes_requested'],process_peak_rss_kib=rss)
    (out/'list-memory.json').write_text(json.dumps(result,indent=2)+'\n')

if __name__=='__main__':main()
