# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Independent HTTP/1.1 inline-response comparison. A single persistent client validates every response."""
import argparse
from datetime import datetime, timezone
import http.client
import json
import re
import statistics
import math
import os
import random
import shutil
import socket
import subprocess
import time
from pathlib import Path
from common import BENCH, ROOT, WORK, digest, environment, host, save_raw, atomic_json

LANES = {'cpp-posix':('cpp','cpp/http/server.cpp','g++'),'rust-tcp':('rust','rust/http/server.rs','rustc'),
         'go-net-http':('go','go/http/server.go','go'),'node-http':('javascript','javascript/http/server.mjs','node'),
         'kestrel':('csharp','csharp/http/Program.cs','dotnet'),
         'kestrel-native-aot':('csharp','csharp/http/Program.cs','dotnet'),'java-netty':('java','java/netty','mvn'),
         'java-spring':('java','java/spring','mvn')}


def build(name,env,maven=None):
    lang,source,tool=LANES[name]
    if lang=='java' and maven:tool=maven
    path=BENCH/source;out=WORK/'http'/name;out.mkdir(parents=True,exist_ok=True)
    files=list(path.rglob('*')) if path.is_dir() else [path]
    if lang=='csharp':files+=[path.with_name('HttpBench.csproj')]
    rec=dict(language=lang,source_sha256={str(p.relative_to(ROOT)):digest(p) for p in files if p.is_file()})
    if not shutil.which(tool): return rec|dict(status='unavailable',reason=tool+' missing from PATH')
    exe=out/'server';cmds=[];entry=[exe]
    if lang=='cpp':cmds=[[tool,'-std=c++20','-O2','-DNDEBUG',path,'-o',exe]]
    if lang=='rust':cmds=[[tool,'--edition','2021','-C','opt-level=2',path,'-o',exe]]
    if lang=='go':cmds=[[tool,'build','-trimpath','-buildvcs=false','-o',exe,path]]
    if lang=='javascript':cmds=[[tool,'--check',path]];exe=path;entry=[tool,path]
    if lang=='csharp':
        cfg=out/'NuGet.Config';cfg.write_text('<configuration><packageSources><clear/></packageSources></configuration>')
        cmds=[[tool,'build',path.with_name('HttpBench.csproj'),'-c','Release','-o',out,'--artifacts-path',
              out/'intermediate','--configfile',cfg,'--disable-build-servers','-p:UseSharedCompilation=false','-p:NuGetAudit=false']]
        details=subprocess.check_output([tool,'--info'],env=env,text=True)
        match=re.search(r'^\s*Microsoft.AspNetCore.App (11\.\S+) \[',details,re.M)
        if not match:return rec|dict(status='unavailable',reason='ASP.NET Core 11 runtime missing')
        rec['runtime_version']=match[1]
        exe=out/'HttpBench.dll';entry=[tool,exe]
        if name=='kestrel-native-aot':
            rid=re.search(r'^\s*RID:\s*(\S+)',details,re.M)[1]
            cmds[0][1]='publish'
            cmds[0]+=['-r',rid,'-p:PublishAot=true','--self-contained','true']
            feed=Path(shutil.which(tool)).resolve().parent/'library-packs'
            if feed.is_dir():cmds[0]+=['--source',feed]
            exe=out/'HttpBench';entry=[exe]
    if lang=='java':
        checkout=out/'project';shutil.copytree(path,checkout,dirs_exist_ok=True)
        cp=out/'classpath.txt';cmds=[[tool,'-o','-Dmaven.repo.local='+str(WORK/'maven'),'-f',checkout/'pom.xml','package',
            'org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath','-Dmdep.outputFile='+str(cp)]]
        exe=checkout/'target/classes/bench/Server.class'
    rec['commands']=[list(map(str,c)) for c in cmds]
    for cmd in cmds:
        p=subprocess.run(cmd,cwd=out,env=env,capture_output=True,text=True)
        if p.returncode:
            diagnostic=p.stdout+p.stderr
            missing=any(word in diagnostic.lower() for word in ('could not resolve','cannot access central','has not been downloaded','no plugin found','unable to find package','networksourc','nu1101','nu1301','net sdk does not support'))
            return rec|dict(status='unavailable' if missing else 'failed',reason=diagnostic[-1400:])
    if lang=='java':entry=['java','-cp',str(checkout/'target/classes')+os.pathsep+cp.read_text().strip(),'bench.Server']
    ver=subprocess.run([tool,'version' if lang=='go' else '--version'],capture_output=True,text=True,env=env,check=True)
    version=(ver.stdout or ver.stderr).splitlines()[0]
    if lang=='java':
        rec['runtime_version']=subprocess.check_output(['java','-version'],env=env,stderr=subprocess.STDOUT,text=True).splitlines()[0]
        rec['dependency_sha256']={Path(jar).name:digest(jar) for jar in cp.read_text().strip().split(os.pathsep)}
    if rec.get('runtime_version'):version+=' / '+rec['runtime_version']
    return rec|dict(status='built',run=list(map(str,entry)),version=version,
                    executable_sha256=digest(exe),tool_sha256=digest(shutil.which(tool)))


def trial(name,rec,args,env):
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',0)); port=probe.getsockname()[1]
    with (WORK/'http'/name/'server.log').open('a') as log:
        launched=time.perf_counter_ns()
        proc=subprocess.Popen(['taskset','-c',str(args.server_cpu),*rec['run'],str(port)],env=env,stdout=log,stderr=log)
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
        def get():
            conn.request('GET','/');resp=conn.getresponse()
            if resp.status!=200 or resp.version!=11 or resp.read()!=b'Hello, World!' or resp.will_close:
                raise ValueError('wrong status, HTTP version, payload or keep-alive behavior')
        def ticks():
            fields=Path(f'/proc/{proc.pid}/stat').read_text().rsplit(')',1)[1].split()
            return int(fields[11])+int(fields[12])
        try:
            deadline=time.monotonic()+20
            while True:
                try: get();break
                except ConnectionRefusedError:
                    conn.close()
                    if proc.poll() is not None or time.monotonic()>deadline: raise RuntimeError('server did not start')
                    time.sleep(.025)
            startup_ns=time.perf_counter_ns()-launched
            sock=conn.sock
            warmup_blocks=[]
            for i in range(args.warmup):
                if i%64==0: batch_start=time.perf_counter_ns()
                get()
                if (i+1)%64==0 or i+1==args.warmup:
                    warmup_blocks.append(dict(count=i%64+1,ns=time.perf_counter_ns()-batch_start))
            durations=[];cpu=ticks();t=time.perf_counter_ns()
            for _ in range(args.requests):
                one=time.perf_counter_ns();get();durations.append(time.perf_counter_ns()-one)
            elapsed=time.perf_counter_ns()-t;end=ticks()
            if conn.sock is not sock: raise ValueError('persistent connection was replaced')
            rss=int(Path(f'/proc/{proc.pid}/status').read_text().split('VmHWM:')[1].split()[0])
            w=len(durations)//4
            windows=[statistics.median(durations[i*w:(i+1)*w]) for i in range(4)] if w else []
            plateau=w>=8 and elapsed>=50_000_000 and max(windows)<=min(windows)*1.05
            return dict(startup_ns=startup_ns,warmup_blocks=warmup_blocks,steady_windows_ns=windows,verified_latency_plateau=plateau,
                        requests_per_second=args.requests*1e9/elapsed,p99_us=sorted(durations)[math.ceil(.99*len(durations))-1]/1000,
                        server_cpu_ns_per_request=(end-cpu)*1e9/os.sysconf('SC_CLK_TCK')/args.requests,peak_rss_kib=rss)
        finally:
            conn.close();proc.terminate()
            try:proc.wait(5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()


def main():
    ap=argparse.ArgumentParser(description=__doc__);cpus=sorted(os.sched_getaffinity(0))
    ap.add_argument('--lanes',default=','.join(LANES));ap.add_argument('--requests',type=int,default=4096);ap.add_argument('--warmup',type=int,default=512)
    ap.add_argument('--samples',type=int,default=7);ap.add_argument('--seed',type=int,default=173)
    ap.add_argument('--server-cpu',type=int,default=cpus[0]);ap.add_argument('--client-cpu',type=int,default=cpus[-1])
    ap.add_argument('--maven',type=Path,help='Maven installation for the offline Java build')
    ap.add_argument('--checkpoint-dir',type=Path)
    ap.add_argument('--prepared',type=Path,help='use prebuilt concurrent adapter inventory')
    args=ap.parse_args();names=args.lanes.split(',')
    if len(set(names))!=len(names) or set(names)-LANES.keys() or args.server_cpu==args.client_cpu or {args.client_cpu,args.server_cpu}-set(cpus) or min(args.requests,args.samples)<1 or args.warmup<0: ap.error('invalid lane, counts or CPU placement')
    env=environment();env['DOTNET_PROCESSOR_COUNT']='1';env['GOMAXPROCS']='1'
    maven=str(args.maven.resolve()) if args.maven else None
    env['MAVEN_OPTS']=f"-Djava.io.tmpdir={env['TMPDIR']} -Duser.home={WORK/'maven-home'}"
    args.maven=maven
    if args.prepared:
        catalog=json.loads(args.prepared.read_text());lanes={name:catalog[name] for name in names}
        for k in lanes:(WORK/'http'/k).mkdir(parents=True,exist_ok=True)
    else:lanes={name:build(name,env,maven) for name in names}
    checkpoint=args.checkpoint_dir
    del args.checkpoint_dir,args.prepared
    machine=host();os.sched_setaffinity(0,{args.client_cpu})
    rows=[];rng=random.Random(args.seed)
    for block in range(args.samples):
        order=[k for k,v in lanes.items() if v['status']=='built'];rng.shuffle(order)
        for position,name in enumerate(order):
            try:
                saved=checkpoint/f'{name}-{block}.json' if checkpoint else None
                if saved and saved.exists():values=json.loads(saved.read_text())
                else:
                    values=trial(name,lanes[name],args,env)
                    if saved:atomic_json(saved,values)
            except PermissionError:
                raise
            except (OSError,ValueError,RuntimeError,http.client.HTTPException) as err:
                lanes[name].update(status='failed',reason=f'block {block}: {err}')
                continue
            rows.append(dict(lane=name,block=block,position=position,**values))
    save_raw(dict(schema=1,kind='http1',utc=datetime.now(timezone.utc).isoformat(),host=machine,settings=vars(args),lanes=lanes,rows=rows))
    for name,r in lanes.items():print(name,r['status'],r.get('reason',''))
    return int(any(r['status']=='failed' for r in lanes.values()))
if __name__=='__main__':raise SystemExit(main())
