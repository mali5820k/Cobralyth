# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Loopback closed-loop portfolio. One process per worker, direct balanced connections, no load balancer."""
import argparse
from contextlib import contextmanager, ExitStack
from datetime import datetime,timezone
import json, math, os, random, resource, select, socket, statistics, subprocess, time
from pathlib import Path
from common import BENCH,ROOT,digest,environment,host,save_raw,atomic_json
from http_prepare import AREA,DEPS
from http_environment import envelope

SYNC={'cpp-posix','rust-tcp'}
def cpu_list(s):return [int(x) for x in s.split(',')]
def topology(ids):
    result={}
    for cpu in ids:
        p=Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
        result[cpu]={k:(p/k).read_text().strip() for k in ('core_id','physical_package_id','thread_siblings_list')}
    return result

def proc_usage(pid,cpu):
    p=Path(f'/proc/{pid}');status=(p/'status').read_text().splitlines()
    stat=(p/'stat').read_text().rsplit(')',1)[1].split()
    affinity={}
    for t in (p/'task').iterdir():
        try: mask=tuple(sorted(os.sched_getaffinity(int(t.name))))
        except ProcessLookupError:continue
        if set(mask)-{cpu}:raise ValueError(f'{pid}/{t.name} escaped cpu {cpu}: {mask}')
        affinity[','.join(map(str,mask))]=affinity.get(','.join(map(str,mask)),0)+1
    def field(k):return int(next(x for x in status if x.startswith(k+':')).split()[1])
    status_rss=field('VmRSS')
    try:
        with (p/'smaps_rollup').open() as rollup:
            rss=int(next(line for line in rollup if line.startswith('Rss:')).split()[1])
        method='smaps_rollup'
    except (PermissionError,FileNotFoundError):
        rss=status_rss
        method='status-only'
    return dict(status_rss_kib=status_rss,rss_method=method,pid=pid,cpu_ticks=int(stat[11])+int(stat[12]),rss_kib=rss,hwm_kib=field('VmHWM'),thread_masks=affinity)

def terminate(p):
    if p.poll() is None:p.terminate()
    try:p.wait(5)
    except subprocess.TimeoutExpired:p.kill();p.wait()

def stop_server(p,exits,launched):
    if p.returncode is not None:
        exits.append(dict(pid=p.pid,exitcode=p.returncode));return
    try:os.kill(p.pid,15)
    except ProcessLookupError:pass
    start=time.monotonic_ns();killed=False
    while True:
        pid,status,usage=os.wait4(p.pid,os.WNOHANG)
        if pid:break
        if not killed and time.monotonic_ns()-start>5_000_000_000:
            os.kill(p.pid,9);killed=True
        time.sleep(.005)
    p.returncode=os.waitstatus_to_exitcode(status)
    exits.append(dict(pid=pid,exitcode=p.returncode,kill_escalation=killed,termination_ns=time.monotonic_ns()-start,
                      full_lifetime_ns=time.monotonic_ns()-launched,cpu_ns=(usage.ru_utime+usage.ru_stime)*1e9,ru_maxrss_kib=usage.ru_maxrss))

@contextmanager
def servers(lane,info,protocol,cpus,env,path,diagnostics=False):
    with ExitStack() as stack:
        processes=[];ports=[];cmds=[];exits=[]
        reserved=[]
        for _ in cpus:
            sock=socket.socket();sock.bind(('127.0.0.1',0));reserved.append(sock);stack.callback(sock.close)
        start=time.monotonic_ns();launch_ms=time.time_ns()//1000000
        for i,(cpu,sock) in enumerate(zip(cpus,reserved)):
            port=sock.getsockname()[1];ports.append(port);sock.close()
            runenv=env|dict(BENCH_WORKERS='1',BENCH_PROTOCOL=protocol,GOMAXPROCS='1',DOTNET_PROCESSOR_COUNT='1',UV_THREADPOOL_SIZE='1')
            if lane.startswith('java'):runenv['JAVA_TOOL_OPTIONS']='-XX:ActiveProcessorCount=1 -Djava.io.tmpdir='+str(AREA/'tmp')
            if diagnostics:
                runenv['BENCH_GC_LOG']=str(path/f'gc-{i}.log')
                if info['language']=='go':runenv['GODEBUG']='gctrace=1'
                if info['language']=='java':runenv['JAVA_TOOL_OPTIONS']+=' -Xlog:gc*,safepoint:file='+str(path/f'jvm-{i}.log')+':uptimemillis,level,tags'
            cmd=['taskset','-c',str(cpu),*info['run']]
            if diagnostics and lane=='node-http':cmd.insert(-1,'--trace-gc-nvp')
            cmd.append(str(port));cmds.append(cmd)
            log=stack.enter_context((path/f'server-{i}.log').open('w'))
            p=subprocess.Popen(cmd,env=runenv,stdout=log,stderr=log);stack.callback(stop_server,p,exits,start);processes.append(p)
        deadline=time.monotonic()+45
        for p,port in zip(processes,ports):
            while True:
                try:
                    with socket.create_connection(('127.0.0.1',port),.2):break
                except OSError:
                    if p.poll() is not None or time.monotonic()>deadline:raise RuntimeError('listener unavailable: '+str(p.returncode))
                    time.sleep(.02)
        yield processes,ports,dict(listener_ready_ns=time.monotonic_ns()-start,launch_unix_ms=launch_ms,commands=cmds,exits=exits)

def read_line(p,timeout,path):
    if not select.select([p.stdout],[],[],timeout)[0]:raise TimeoutError('client response timed out')
    line=p.stdout.readline()
    if not line:raise RuntimeError((path/'client.log').read_text()[-500:] or 'client exited early')
    return json.loads(line)

def measure(processes,ports,cpus,protocol,connections,streams,args,path,env):
    cmd=['taskset','-c',','.join(map(str,args.client_cpus)),str(DEPS/'load'),'-ports',','.join(map(str,ports)),
         '-connections',str(connections),'-streams',str(streams),'-warm',str(args.warm)+'s','-time',str(args.duration)+'s']
    if protocol=='h2':cmd+=['-h2']
    if args.sustained:cmd+=['-timeline']
    with (path/'client.log').open('w') as log:
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,text=True,env=env|{'GOMAXPROCS':str(len(args.client_cpus))})
        try:
            warm=read_line(p,40+args.warm,path)
            if warm['failures'] or warm['total_dials']!=connections:raise ValueError('warmup: '+str(warm))
            def sample():return [proc_usage(s.pid,cpu) for s,cpu in zip(processes,cpus)]
            before=sample(); start=time.monotonic_ns()
            def client_state():
                stat=Path(f'/proc/{p.pid}/stat').read_text().rsplit(')',1)[1].split()
                masks=set()
                for tid in Path(f'/proc/{p.pid}/task').iterdir():
                    try:masks.add(tuple(sorted(os.sched_getaffinity(int(tid.name)))))
                    except ProcessLookupError:pass
                if masks!={tuple(sorted(args.client_cpus))}:raise ValueError('load generator thread affinity changed')
                return int(stat[11])+int(stat[12])
            client_before=client_state();phase_start_ms=time.time_ns()//1000000;p.stdin.write('start\n');p.stdin.flush()
            samples=[(0,before)]
            while not select.select([p.stdout],[],[],.25 if args.sustained else .12)[0]:
                if time.monotonic_ns()-start>(args.duration+15)*1e9:raise TimeoutError('unresponsive measurement')
                samples.append((time.monotonic_ns()-start,sample()))
            m=read_line(p,1,path);after=sample();client_after=client_state();samples.append((time.monotonic_ns()-start,after))
            p.stdin.write('finish\n');p.stdin.flush();p.wait(3)
            if p.returncode or m['failures'] or m['total_dials']!=connections:raise ValueError('measurement: '+str({k:v for k,v in m.items() if k!='seconds'}))
            n=m['requests'];ns=m['duration_ns'];unit=1e9/os.sysconf('SC_CLK_TCK')
            rss=[sum(w['rss_kib'] for w in sample) for _,sample in samples]
            m.update(phase_start_unix_ms=phase_start_ms,warmup=warm,checked_connections=connections,client_command=cmd,requests_per_second=n*1e9/ns,
                     client_cpu_ns_per_request=(client_after-client_before)*unit/n,
                     server_cpu_ns_per_request=(sum(w['cpu_ticks'] for w in after)-sum(w['cpu_ticks'] for w in before))*unit/n,
                     rss_peak_kib=max(rss),rss_median_kib=statistics.median(rss),worker_high_water_kib=[w['hwm_kib'] for w in after],
                     samples=samples,throughput_per_mib=n*1e9/ns/(statistics.median(rss)/1024),
                     verified_plateau=min(m['window_counts'])>0 and max(m['window_counts'])<=1.05*min(m['window_counts']))
            m['client_busy_fraction']=(client_after-client_before)*unit/(ns*len(args.client_cpus))
            m['rss_verified']=all(w['rss_method']=='smaps_rollup' for _,group in samples for w in group)
            return m
        finally:
            terminate(p);p.stdout.close();p.stdin.close()

def main():
    from common import active
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--lanes');ap.add_argument('--protocols',default='http1,h2');ap.add_argument('--workers',type=cpu_list,default=[1,4])
    ap.add_argument('--one-load',action='store_true',default=argparse.SUPPRESS)
    ap.add_argument('--connections',type=cpu_list,default=[1,8,32,128]);ap.add_argument('--samples',type=int,default=6)
    ap.add_argument('--server-cpus',type=cpu_list,default=[0,2,4,6]);ap.add_argument('--client-cpus',type=cpu_list,default=[8,10,12,13])
    ap.add_argument('--warm',type=float,default=.5);ap.add_argument('--duration',type=float,default=1);ap.add_argument('--sustained',action='store_true')
    ap.add_argument('--name',default='sweep');ap.add_argument('--preflight',action='store_true')
    args=ap.parse_args();lanes=json.loads((AREA/'servers.json').read_text())
    if args.lanes:lanes={k:lanes[k] for k in args.lanes.split(',')}
    ids=args.server_cpus+args.client_cpus;top=topology(ids)
    if len({(v['core_id'],v['physical_package_id']) for v in top.values()})!=len(ids) or set(ids)-os.sched_getaffinity(0):ap.error('CPU sets must use available and disjoint physical cores')
    if min(args.workers+args.connections)<1 or max(args.workers)>len(args.server_cpus) or args.samples<1 or min(args.duration,args.warm)<=0:ap.error('invalid limits')
    env=environment();path=AREA/args.name;path.mkdir(parents=True,exist_ok=True)
    settings=vars(args).copy();settings.update(topology=top,resources=envelope(ids),listener_topology='direct connections round-robin across independent one-worker replicas, one port and one physical core per replica',
        load_sha256=digest(DEPS/'load'),load_source_sha256=digest(BENCH/'harness/http/load.go'),clk_tck=os.sysconf('SC_CLK_TCK'),
        rlimit_as=resource.getrlimit(resource.RLIMIT_AS),rlimit_nofile=resource.getrlimit(resource.RLIMIT_NOFILE),cgroup=Path('/proc/self/cgroup').read_text().strip())
    report=dict(schema=1,kind='http-sustained' if args.sustained else 'http-concurrent',utc=datetime.now(timezone.utc).isoformat(),host=host(),settings=settings,
                lanes=lanes,rows=[],errors=[],unsupported={})
    inputs=dict(host=report['host'],settings=settings,lanes=lanes)
    from common import encode
    signature=path/'inputs.json'
    if signature.exists() and signature.read_bytes()!=encode(inputs):
        raise ValueError('server, observer or settings changed; use a new run ID')
    atomic_json(signature, inputs)
    cases=[]
    for k,v in lanes.items():
        for proto in args.protocols.split(','):
            for w in args.workers:
                if v['status']!='built':
                    report['unsupported'][f'{k}/{proto}']=v.get('reason') or 'Adapter build unavailable';continue
                if proto not in v['protocols']:
                    report['unsupported'][f'{k}/{proto}']='Protocol unsupported by this benchmark adapter';continue
                cs=[c for c in args.connections if k not in SYNC or c<=w]
                if getattr(args,'one_load',False) and k in SYNC:cs=[w]
                if k in SYNC:report['unsupported'][f'{k}/{proto}/{w}']='Synchronous control admits at most one persistent connection per worker'
                if cs:cases.append((k,proto,w,cs))
    rng=random.Random(7321); failed=set()
    for block in range(args.samples):
        rng.shuffle(cases)
        for k,proto,w,cs in cases:
            if (k,proto,w) in failed:continue
            trial=path/f'{block}-{k}-{proto}-{w}';trial.mkdir(exist_ok=True);order=cs[:];rng.shuffle(order)
            saved=trial/'complete.json'
            if saved.exists():
                report['rows'].extend(json.loads(saved.read_text()))
                continue
            active(f'{k} {proto} {w} workers block {block+1}/{args.samples}')
            block_rows=[]
            try:
                with servers(k,lanes[k],proto,args.server_cpus[:w],env,trial,args.sustained) as (processes,ports,boot):
                    for c in order:
                        streams=8 if proto=='h2' else 1
                        row=measure(processes,ports,args.server_cpus[:w],proto,c,streams,args,trial,env)
                        row.update(lane=k,protocol=proto,workers=w,connections=c,streams=streams,block=block,startup=boot)
                        block_rows.append(row)
                atomic_json(saved,block_rows)
                report['rows'].extend(block_rows)
            except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as exc:
                error=dict(lane=k,protocol=proto,workers=w,block=block,connections=c if 'c' in locals() else None,reason=str(exc))
                report['errors'].append(error);print('FAILED',error,flush=True);failed.add((k,proto,w))
        atomic_json(path/'partial.json',report);print('completed block',block+1,len(report['rows']),flush=True)
    (path/'receipt.json').write_text(json.dumps(report))
    if report['errors']:raise SystemExit(1)
    if not args.preflight:save_raw(report)
if __name__=='__main__':main()
