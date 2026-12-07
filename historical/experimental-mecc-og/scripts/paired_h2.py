#!/usr/bin/env python3
"""Prepare/run the inherited bounded paired H2 diagnostic. Never a C-parity claim.
No execution without --execute. Uninstrumented binaries are timed; accounting is separate.
"""
from pathlib import Path
import argparse,json,os,re,socket,statistics,subprocess,time
from h2_client import Client
from validate_language import digest,og_runtime_evidence
from process_usage import terminate_with_usage
ROOT=Path(__file__).resolve().parents[2]
ALLOC_NAMES=('malloc','calloc','realloc','free')
def call(args,**kwargs):return subprocess.run([str(x) for x in args],check=True,**kwargs)
def relink_allocations(build,zig,out,*,runtime_archive=None,trace_allocations=False):
 """Reuse the native allocator control; do not edit either ownership runtime."""
 dest=out.parent/(out.name+'-objects');dest.mkdir(parents=True,exist_ok=True)
 cc=[zig,'cc','-target','x86_64-linux-musl','-O2'];raw=dest/'allocator-raw.o';wrapper=dest/'allocator.o'
 control=ROOT/'historical/campaigns/static-experiment/tests/allocation_audit.c'
 source=control
 if trace_allocations:
  # Extend a project-local copy of the pinned control, at its exact audit
  # snapshot. Keep all original counters and acceptance criteria unchanged.
  source=dest/'allocation-trace.c';text=control.read_text()
  marker='__attribute__((destructor)) static void report(void){'
  if text.count(marker)!=1 or not text.rstrip().endswith('}'):
   raise ValueError('allocator control report changed; review trace insertion')
  detail='for(size_t i=0;i<N;i++)if(entries[i].pointer&&(uintptr_t)entries[i].pointer!=1)fprintf(stderr,"ALLOC_LIVE %p %zu %p\\n",entries[i].pointer,entries[i].size,entries[i].caller);'
  source.write_text(text.rstrip()[:-1]+detail+'}\n')
 call(cc+['-c',source,'-o',raw])
 call(['objcopy']+['--redefine-sym=__real_'+n+'='+n for n in ALLOC_NAMES]+[raw,wrapper])
 units=sorted((x for x in build.glob('unit-*.o') if re.fullmatch(r'unit-[0-9]+\.o',x.name)),key=lambda x:int(x.stem.split('-')[1]))
 objects=units+sorted(build.glob('native-*/*.o'))+[build/'clyth_exception_runtime.o']
 if runtime_archive is None:objects.append(build/'clyth_mecc_runtime.o')
 wrapped=[]
 for i,obj in enumerate(objects):
  target=dest/(str(i)+'.o');call(['objcopy']+['--redefine-sym='+n+'=__wrap_'+n for n in ALLOC_NAMES]+[obj,target]);wrapped.append(target)
 link=cc+['-o',out,wrapper]+wrapped
 if runtime_archive is not None:
  archive=dest/'runtime.a'
  call(['objcopy']+['--redefine-sym='+n+'=__wrap_'+n for n in ALLOC_NAMES]+[runtime_archive,archive])
  link.append(archive)
 call(link)
 return {'allocatorControlSha256':digest(control),'instrumentationSourceSha256':digest(source),'allocationTracing':trace_allocations,'runtimeModified':False,'objectCount':len(objects),'runtimeArchiveSha256':digest(runtime_archive) if runtime_archive is not None else None}
def parse(tag,text,required=True):
 m=re.findall(re.escape(tag)+r' (\{[^\n]+\})',text)
 if not m:
  if required:raise AssertionError('missing '+tag+' audit')
  return None
 return json.loads(m[-1])
def accounting(exe,lane,n,w,server_cpu,client_cpu):
 sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close();log=w/(lane+'-'+str(n)+'.log');peak=0
 with log.open('w') as f:
  proc=subprocess.Popen(['taskset','-c',str(server_cpu),str(exe),str(port)],env=dict(os.environ,CLYTH_OG_AUDIT='1'),stdout=f,stderr=subprocess.STDOUT)
  try:
   for _ in range(300):
    if proc.poll() is not None:raise AssertionError('server exited: '+log.read_text())
    try:c=Client(port);break
    except OSError:time.sleep(.01)
   else:raise AssertionError('not ready')
   for _ in range(n):c.request()
   c.close()
   code,usage=terminate_with_usage(proc,15);peak=usage.ru_maxrss if usage and usage.ru_maxrss>0 else None;assert code==0,log.read_text()
  finally:
   if proc.poll() is None:proc.kill();proc.wait()
 text=log.read_text();result={'lane':lane,'requests':n,'peakRssKiB':peak,'allocations':parse('ALLOC_AUDIT',text)}
 if lane=='og':
  result['ownership']=parse('OG_AUDIT',text)
  assert all(result['ownership'].get(k,0)==0 for k in ['liveEntities','liveRegions','dynamicGuards']),result
 else:result['ownership']=None # Never reinterpret MECC 1.x data as OG events.
 return result
def main():
 p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--baseline',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--server-cpu',type=int);p.add_argument('--client-cpu',type=int);p.add_argument('--account-requests',type=int,default=100);p.add_argument('--execute',action='store_true');p.add_argument('--reuse-built',action='store_true');a=p.parse_args()
 allowed=sorted(os.sched_getaffinity(0));server=allowed[0] if a.server_cpu is None else a.server_cpu;client=allowed[-1] if a.client_cpu is None else a.client_cpu
 assert server<client and {server,client}<=set(allowed),'inherited driver requires allowed server CPU < client CPU'
 plan={'sameSource':'og/tests/h2/server.clyth','productionComparisonOnly':True,'timing':'inherited five interleaved pairs; pipeline16; 480 requests; one warmup; one server CPU; one client CPU; adds client completion latency and uninstrumented RSS capture; bounded diagnostic, not saturated or upstream-C parity','accounting':'N and 2N request slopes, native allocation interception; independent OG events with CLYTH_OG_ACCOUNTING=1; no runtime source modifications; recorded RSS includes allocator-control metadata','serverCpu':server,'clientCpu':client}
 if not a.execute:print(json.dumps({'status':'PLAN_ONLY','plan':plan},indent=2));return 0
 w=a.work.resolve();w.mkdir(parents=True,exist_ok=True);env=dict(os.environ,CLYTH_HOME=str(ROOT),CLYTH_DISTRIBUTION_ROOT=str(ROOT),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_STATIC_OWNERSHIP_DEBUG='0',CLYTH_EXPERIMENT_STATIC_TYPES='',CLYTH_EXPERIMENT_STATIC_OWNERS='');builds=[]
 for key,n in [('CLYTH_ZIG_CC','zig-c.sh'),('CLYTH_ZIG_CXX','zig-c++.sh'),('CLYTH_ZIG_AR','zig-ar.sh')]:env[key]=str(ROOT/'scripts'/n)
 if not a.reuse_built:
  for mode in ['timing','accounting']:
   for lane,compiler in [('control',a.baseline),('og',a.compiler)]:
    exe=w/(lane+'-'+mode);e=dict(env,CLYTH_OWNERSHIP_MODE='og' if lane=='og' else '',CLYTH_OG_ACCOUNTING='1' if mode=='accounting' and lane=='og' else '0');q=subprocess.run([str(compiler.resolve()),'build',str(ROOT/'og/tests/h2/server.clyth'),'--mecc=true','-j4','-o',str(exe)],env=e,capture_output=True,text=True,timeout=600);text=q.stdout+q.stderr;(w/(exe.name+'-build.log')).write_text(text);assert q.returncode==0,text[-3000:];build=Path(re.findall(r'temporary build directory:\s*(.+)',text)[-1].strip());row={'lane':lane,'mode':mode,'compilerSha256':digest(compiler),'sourceSha256':digest(ROOT/'og/tests/h2/server.clyth'),'build':str(build),'executable':str(exe),'irUnits':len(list(build.glob('unit-*.ll'))),'llvmBytes':sum(x.stat().st_size for x in build.glob('unit-*.ll'))}
    ir='\n'.join(x.read_text() for x in build.glob('unit-*.ll'))
    sites=re.findall(r'\bcall\b[^\n]*@([A-Za-z0-9_]+)\(',ir)
    row['llvmCallSites']={key:sites.count(key) for key in ['malloc','calloc','clyth_estate_adopt','og_entity_create','og_static_entity_event','og_static_borrow_event']}
    row['llvmCallSitesMeaning']='Static call sites only; not dynamic executions/request'
    if lane=='og':row['modeEvidence']=og_runtime_evidence(text)
    else:assert 'CLYTH_OG_SELECTED' not in text
    if mode=='accounting':row['allocationRelink']=relink_allocations(build,a.zig.resolve(),w/(lane+'-accounted'))
    builds.append(row);(w/'builds.json').write_text(json.dumps(builds,indent=2))
 else:
  builds=json.loads((w/'builds.json').read_text())
  assert len(builds)==4,'incomplete prepared builds'
  for row in builds:
   expected=a.compiler if row['lane']=='og' else a.baseline
   assert row['compilerSha256']==digest(expected),'prepared generator changed'
   assert row['sourceSha256']==digest(ROOT/'og/tests/h2/server.clyth'),'prepared source changed'
   assert Path(row['executable']).exists(),'prepared executable missing'
 # Same inherited workload, with observational latency and per-process resource capture.
 call(['taskset','-c',str(server)+','+str(client),'python3',ROOT/'og/scripts/h2_paired_load.py','--control',w/'control-timing','--experiment',w/'og-timing','--work',w/'throughput'])
 oldaff=os.sched_getaffinity(0);os.sched_setaffinity(0,{client});rows=[]
 try:
  for n in [a.account_requests,2*a.account_requests]:
   for lane in ['control','og']:rows.append(accounting(w/(lane+'-accounted'),lane,n,w,server,client))
 finally:os.sched_setaffinity(0,oldaff)
 slope={}
 for lane in ['control','og']:
  x,y=[r for r in rows if r['lane']==lane];delta=lambda field,key:(y[field][key]-x[field][key])/a.account_requests
  slope[lane]={'allocationsPerRequest':delta('allocations','allocations'),'peakRssKiB':max((v for v in [x['peakRssKiB'],y['peakRssKiB']] if v is not None),default=None),'ownershipEventsPerRequest':{k:delta('ownership',k) for k in y['ownership'] if k not in ['liveEntities','liveRegions','dynamicGuards']} if y['ownership'] else None}
 result={'schemaVersion':1,'status':'PASS','plan':plan,'builds':builds,'measurementNotes':json.loads((w/'measurement-notes.json').read_text()) if (w/'measurement-notes.json').exists() else [],'throughput':json.loads((w/'throughput/throughput.json').read_text()),'accounting':{'method':'2N minus N excludes shared startup/shutdown; separate from throughput binaries','rows':rows,'summary':slope}}
 (w/'paired-h2.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(slope,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
