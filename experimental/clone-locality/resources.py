# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Separate address, allocation and RSS diagnostics from all timed samples."""
import gzip
import json
import os
import re
import subprocess
from compare import OUT, ROOT, SDK, WORK, run, sha

def main():
    os.sched_setaffinity(0,{2})
    out={}
    cases=('legacy','fixed','mixed')
    for lane in ('production','direct','partitioned','std','boost-flat','boost-node','segmented','ankerl','absl','emilib2','emhash8','emilib2-mix','emhash8-mix'):
        for case in cases:
            prefix=WORK/(lane+'-'+case)
            cwd=WORK/('mixed-growth' if case=='mixed' else 'sequential')
            row={'elf':sha(prefix)}
            out[prefix.name]=row
            stats=WORK/'rss-kib'
            row['peakKiB']=[]
            for _ in range(3):
                run('/usr/bin/time','-f','%M','-o',stats,prefix,cwd=cwd,stdout=subprocess.DEVNULL)
                row['peakKiB'].append(int(stats.read_text()))
            if lane not in ('production','direct','partitioned'):continue
            sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
            cc=sdk/'libexec/zig-c.sh'
            obj=WORK/'memory-audit.o'
            run(cc,'-g0','-c',prefix.with_suffix('.ll'),'-o',obj,stderr=subprocess.DEVNULL)
            objs=[]
            for source in (obj,sdk/'lib/platform.o',sdk/'lib/standard.o'):
                dest=WORK/('rss-'+source.name)
                run('objcopy',*[a for n in ('malloc','realloc','calloc','free') for a in ('--redefine-sym',n+'=provider_'+n)],source,dest)
                objs.append(dest)
            exe=WORK/'audit-resource'
            run(cc,*objs,ROOT/'experimental/containers/controls/allocation-audit.c',sdk/'lib/allocator.o','-g0','-Wl,--gc-sections','-o',exe)
            p=run(exe,cwd=cwd,capture_output=True,text=True)
            match=re.search(r'PROVIDER_ALLOC attempts=(\d+) peak=(\d+) live=(\d+) bytes=(\d+)',p.stderr)
            assert match and match.groups()[2:]==('0','0')
            row.update(dict(zip(('allocationAttempts','peakRequestedBytes','liveAllocations','liveBytes'),map(int,match.groups()))))
            if case!='legacy':continue
            # Save only the code for the successful get, its compact-domain helper,
            # and native exceptional edge. Full emitted sources remain reproducible.
            opt=prefix.with_suffix('.opt.ll');asm=prefix.with_suffix('.s')
            run(cc,'-S','-emit-llvm','-g0',prefix.with_suffix('.ll'),'-o',opt,stderr=subprocess.DEVNULL)
            run(cc,'-S','-g0',prefix.with_suffix('.ll'),'-o',asm,stderr=subprocess.DEVNULL)
            functions=re.findall(r'^define [^\n]*?@(?:k.value|f)\.intrinsic_Buckets[^\n]*?\.(?:get|domainGet|domainSlot|knownPackedSlot|stageByDomain|cloneIntoEmpty)\([^\n]*\).*?^}',opt.read_text(),re.M|re.S)
            assert functions
            (OUT/(lane+'-get.ll.gz')).write_bytes(gzip.compress('\n'.join(functions).encode(),mtime=0))
            body=asm.read_text()
            chunks=[f.group(0) for f in re.finditer(r'^([\w.$]+):[^\n]*\n.*?^\s*\.size\s+\1,[^\n]*',body,re.M|re.S)
                    if re.search(r'\.(get|domainGet|domainSlot|knownPackedSlot|stageByDomain|cloneIntoEmpty)$',f[1]) and 'intrinsic_Buckets.' in f[1]]
            assert chunks
            (OUT/(lane+'-get.s.gz')).write_bytes(gzip.compress('\n'.join(chunks).encode(),mtime=0))
    (OUT/'resources.json').write_text(json.dumps(out,indent=2)+'\n')

if __name__=='__main__':main()
