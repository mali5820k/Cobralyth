# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count transitions between successive source addresses on the exact record workload."""
import json
import re
import subprocess
import sys
from compare import HERE, OUT, REF, ROOT, SDK, WORK, run, sha

def trace(lanes):
    results = {}
    for lane in lanes:
        for workload in ('legacy', 'legacyperm'):
            name = lane + '-' + workload
            program = WORK / name
            instrumented = WORK / (name + '-locations')
            sdk = SDK if lane == 'production' else WORK / (lane + '-sdk')
            suffix = '.ll' if sdk.exists() else '.cpp'
            source = program.with_suffix(suffix)
            code = source.read_text()
            if suffix == '.ll':
                pattern=r'^define internal %T.Key @k.value.intrinsic_Buckets[^\n]*?\.(?:domainGet|get)\([^\n]*\).*?^}'
                def instrument(m):
                    method=m[0]
                    hit=re.search(r'^  %[\w.]+ = call ptr @f.Key.deepCopy\(ptr %[\w.]+, ptr (%[\w.]+)\)',method,re.M)
                    if not hit:raise ValueError(name)
                    row=hit[1]
                    observe=(f'  %trace.row = ptrtoint ptr {row} to i64\n'
                             f'  %trace.slot = getelementptr %T.Key,ptr {row},i32 0,i32 1\n'
                             '  %trace.owner = load ptr,ptr %trace.slot,align 4\n'
                             '  %trace.text = ptrtoint ptr %trace.owner to i64\n'
                             '  call void @observe_location(i64 %trace.row,i64 %trace.text)\n')
                    return method[:hit.start()]+observe+method[hit.start():]
                code,n=re.subn(pattern,instrument,code,flags=re.M|re.S)
                assert n>0,name
                src=instrumented.with_suffix(suffix)
                src.write_text(code+'\ndeclare void @observe_location(i64,i64)\n')
                run(sdk/'libexec/zig-c.sh',src,REF/'locations.c',*(sdk/'lib'/n for n in ('platform.o','standard.o','allocator.o')),
                    '-g0','-Wl,--gc-sections','-o',instrumented)
            else:
                from compare import PROVIDERS
                if lane=='absl':raise ValueError('trace only header-only native controls')
                key = 'idx' if workload=='legacyperm' else 'i'
                hit = 'Key value=clone.at('+key+');'
                assert code.count(hit)==1
                src = instrumented.with_suffix(suffix)
                src.write_text('extern "C" void observe_location(__UINTPTR_TYPE__,__UINTPTR_TYPE__);\n'+code.replace(hit,
                    'auto& row=clone.at('+key+');observe_location((__UINTPTR_TYPE__)&row,(__UINTPTR_TYPE__)row.bytes.data());Key value=row;'))
                obj=WORK/'locations.o';run('gcc','-O2','-c',REF/'locations.c','-o',obj)
                run('g++','-O2','-DNDEBUG','-std=c++20','-DPROVIDER='+str(PROVIDERS.index(lane)),'-I',HERE,
                    '-I',ROOT/'.build/table-study/upstream','-I',ROOT/'.build/http-portfolio/deps/usr/include',
                    '-I',WORK/'emhash-e7c21567a8b28130c9ba290829f4220a50337877/include',src,obj,'-o',instrumented)
            proc = subprocess.run([instrumented],check=True,capture_output=True)
            values = list(map(int,proc.stderr.split()))
            assert len(values)==4 and values[0]==262144, name
            results[name] = dict(zip(('visits','rowPageChanges','ownerPageChanges','rowLineChanges'),values))
            results[name].update(input=sha(source),traceSource=sha(src))
    (OUT/'address-transitions.json').write_text(json.dumps(results,indent=2)+'\n')

if __name__=='__main__':trace(sys.argv[1:])
