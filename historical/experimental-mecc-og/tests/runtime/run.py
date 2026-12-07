#!/usr/bin/env python3
"""Standalone OG runtime checks. Build products stay outside source checkpoint."""
import json, os, pathlib, subprocess, tempfile, time
root=pathlib.Path(__file__).resolve().parents[2]
build=pathlib.Path(tempfile.mkdtemp(prefix='clyth-og-runtime-'))
results=[]
for threads in [False,True]:
    exe=build/('threaded' if threads else 'single')
    command=['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-parentheses','-fsanitize=address,undefined','-g']
    if threads: command+=['-DCLYTH_OG_THREADS=1','-pthread']
    command+=[str(root/'runtime/og_runtime.c'),str(root/'tests/runtime/runtime_test.c'),'-o',str(exe)]
    subprocess.run(command,check=True,capture_output=True,text=True)
    # LeakSanitizer requires /proc process metadata unavailable on this host.
    # Every case additionally asserts empty runtime indexes after completion.
    env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0',CLYTH_OG_AUDIT='1')
    run=subprocess.run([str(exe)],env=env,capture_output=True,text=True,timeout=30)
    results.append({'threads':threads,'exitCode':run.returncode,'stdout':run.stdout.strip(),'stderr':run.stderr.strip(),'flags':command[1:-4]})
    if run.returncode: raise RuntimeError(results[-1])
    for case in ['ended-guard','owner-cycle','legacy-acquire']:
        neg=subprocess.run([str(exe),case],env=env,capture_output=True,text=True,timeout=30)
        if neg.returncode!=-6 or 'MECC_OG_ASSERT' not in neg.stderr: raise RuntimeError({'case':case,'exit':neg.returncode,'stderr':neg.stderr})
        results.append({'threads':threads,'expectedAssertion':case,'exitCode':neg.returncode,'status':'PASS'})
output=root/'tests/runtime/results.json'
output.write_text(json.dumps({'status':'PASS','sanitizers':['address','undefined'],'leakSanitizer':'unavailable: host /proc ptrace restriction; explicit live-index zero checks used','results':results},indent=2)+'\n')
print(output)
