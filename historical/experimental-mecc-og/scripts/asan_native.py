#!/usr/bin/env python3
"""Validate actual emitted native OG LLVM and exception cleanup under ASAN.

No compiler mutation and no benchmark. Source suite must already have built the
fixtures. Compiler-generated runtime is compiled with independent GNU sanitizers.
Leak accounting is a separate validate_native_allocations.py oracle: LSAN is not
available in this environment, and this test never claims to replace it.
"""
import argparse, hashlib, json, os, re, subprocess, time
from pathlib import Path

DEFAULT_CASES=['static_scalar','static_indexed','static_short_circuit',
 'unique_direct','unique_discard','unique_null','unique_two',
 'unique_pending_exception','unique_local_exception']

def run(cmd, *, log, env=None):
    p=subprocess.run([str(x) for x in cmd],capture_output=True,text=True,env=env)
    log.write('$ '+' '.join(map(str,cmd))+'\n'+p.stdout+p.stderr)
    log.flush()
    if p.returncode:raise RuntimeError(f'command failed ({p.returncode}): {cmd[0]}')
    return p

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--suite',type=Path,required=True)
    ap.add_argument('--work',type=Path,required=True)
    ap.add_argument('--zig',type=Path,required=True)
    ap.add_argument('--iterations',type=int,default=10000)
    ap.add_argument('--cases',nargs='+',default=DEFAULT_CASES)
    a=ap.parse_args()
    if a.iterations<1:ap.error('--iterations must be positive')
    suite=a.suite.resolve();work=a.work.resolve();work.mkdir(parents=True,exist_ok=True)
    root=Path(__file__).resolve().parents[2]
    result={'schemaVersion':1,'status':'RUNNING','iterationsPerCase':a.iterations,
      'generatedLLVM':'ASAN/O0, same emitted code; target GNU for sanitizer availability',
      'nativeRuntime':'ASAN+UBSan/O0','leakSanitizer':False,
      'productionSettingsChanged':False,'cases':[]}
    (work/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    for name in a.cases:
        began=time.monotonic();entry={'case':name,'status':'FAIL'};result['cases'].append(entry)
        case=work/name;case.mkdir(exist_ok=True)
        try:
            buildlog=suite/(name+'-og-build.log')
            matches=re.findall(r'temporary build directory: (.+)',buildlog.read_text())
            if not matches:raise RuntimeError('missing generated build directory in fixture log')
            build=Path(matches[-1].strip())
            inputs=sorted(p for p in build.glob('unit-*.ll') if re.fullmatch(r'unit-\d+\.ll',p.name))
            if not inputs:raise RuntimeError('no generated LLVM units')
            entry['llvmSha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
            objects=[]
            with (case/'sanitizer.log').open('w') as log:
                for original in inputs:
                    text=original.read_text().replace('@main(', '@clyth_fixture_main(')
                    text=re.sub(r'^(define [^\n]*?)\s*\{$',r'\1 sanitize_address {',text,flags=re.M)
                    ir=case/original.name;ir.write_text(text);obj=ir.with_suffix('.o')
                    run([a.zig.resolve(),'cc','-target','x86_64-linux-gnu','-O0','-fsanitize=address','-c',ir,'-o',obj],log=log);objects.append(obj)
                symbols=run(['nm',*objects],log=log).stdout
                if '__asan_report_' not in symbols:raise RuntimeError('LLVM memory accesses were not ASAN instrumented')
                entry['llvmInstrumentationVerified']=True
                entry['runtimeSha256']={}
                for filename in ['clyth_mecc_runtime.c','clyth_exception_runtime.c']:
                    source=build/filename;obj=case/(source.stem+'.o')
                    entry['runtimeSha256'][filename]=hashlib.sha256(source.read_bytes()).hexdigest()
                    run(['cc','-g','-O0','-fsanitize=address,undefined','-fno-omit-frame-pointer','-c',source,'-o',obj],log=log);objects.append(obj)
                # Imported native providers are part of the ordinary fixture
                # link. Their unchanged objects are controls, not claimed ASAN
                # coverage; generated LLVM and ownership runtime are instrumented.
                providers=sorted(build.glob('native-*/*.o'))
                objects.extend(providers)
                entry['nativeProviders']={str(f.relative_to(build)):hashlib.sha256(f.read_bytes()).hexdigest() for f in providers}
                entry['nativeProvidersInstrumented']=False
                harness=case/'repeat.o'
                run(['cc','-g','-O0','-fsanitize=address,undefined','-fno-omit-frame-pointer','-c',root/'og/tests/sanitizer/repeat.c','-o',harness],log=log);objects.append(harness)
                executable=case/'fixture'
                run(['cc','-no-pie','-fsanitize=address,undefined','-pthread','-o',executable,*objects],log=log)
                env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0:abort_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
                run([executable,a.iterations],log=log,env=env)
            entry['status']='PASS';entry['iterations']=a.iterations
        except Exception as e:
            entry['error']=str(e)
        entry['elapsedSeconds']=round(time.monotonic()-began,3)
        print(f"{name}: {entry['status']}",flush=True)
        (work/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    result['status']='PASS' if all(c['status']=='PASS' for c in result['cases']) else 'FAIL'
    (work/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    return 0 if result['status']=='PASS' else 1
if __name__=='__main__':raise SystemExit(main())
