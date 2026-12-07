# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Trace actual addresses separately from performance measurements."""
import json
import re
import subprocess
from build import ROOT, BASE, WORK, HERE, run
from table import replace

def locations(lanes):
    receipt=WORK/'locations.json'
    result=json.loads(receipt.read_bytes()) if receipt.exists() else {}
    for lane in lanes:
        for workload in ('records','permuted'):
            prefix=WORK/(lane+'-'+workload+'-locations')
            if lane in ('std','boost'):
                original=WORK/'permuted.cpp' if workload=='permuted' else ROOT/'experimental/table-study/application.cpp'
                key='idx' if workload=='permuted' else 'i'
                source=prefix.with_suffix('.cpp')
                source.write_text('extern "C" void observe_location(__UINTPTR_TYPE__,__UINTPTR_TYPE__);\n'+replace(original.read_text(),
                    'Key value=clone.at('+key+');','auto& row=clone.at('+key+');observe_location((uintptr_t)&row,(uintptr_t)row.bytes.data());Key value=row;'))
                obj=prefix.with_suffix('.o');run('gcc','-O2','-c',HERE/'locations.c','-o',obj)
                run('g++','-O2','-std=c++20','-DNDEBUG','-I',ROOT/'.build/http-portfolio/deps/usr/include','-DPROVIDER='+str(int(lane=='boost')),source,obj,'-o',prefix)
                cmd=[prefix,'records']
            else:
                sdk=BASE if lane=='public' else WORK/(lane+'-sdk')
                ir=(WORK/(lane+'-'+workload+'.opt.ll')).read_text()
                body=re.search(r'^define [^\n]*@k.value.intrinsic_Buckets[^\n]*?\.get\([^\n]*\).*?^}',ir,re.M|re.S)[0]
                m=re.search(r'load i64, ptr (%[\w.]+), align 4[^\n]*\n[^\n]*getelementptr i8[^\n]*\n[^\n]*load ptr[^\n]*\n  (%[\w.]+) = ptrtoint ptr [^\n]+',body)
                assert m,(lane,workload)
                trace=m[0]+'\n  %trace.row = ptrtoint ptr '+m[1]+' to i64\n  call void @observe_location(i64 %trace.row,i64 '+m[2]+')'
                src=prefix.with_suffix('.ll')
                src.write_text(ir.replace(body,replace(body,m[0],trace))+'\ndeclare void @observe_location(i64,i64)\n')
                run(sdk/'libexec/zig-c.sh',src,HERE/'locations.c',*(sdk/'lib'/n for n in ('platform.o','standard.o','allocator.o')),'-g0','-Wl,--gc-sections','-o',prefix)
                cmd=[prefix]
            p=subprocess.run(cmd,capture_output=True,check=True)
            values=list(map(int,p.stderr.split()));assert len(values)==4 and values[0]==262144
            result[lane+'/'+workload]=dict(zip(('visits','recordPageTransitions','stringPageTransitions','recordLineTransitions'),values))
    (WORK/'locations.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':
    import sys
    locations(sys.argv[1:] or ('public','order','journal','dense','indirect','std','boost'))
