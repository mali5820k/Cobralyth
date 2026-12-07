#!/usr/bin/env python3
import argparse,json,os,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--source',type=Path);p.add_argument('--baseline-root',type=Path);p.add_argument('--native-only',action='store_true');a=p.parse_args();r=(a.source or Path(__file__).resolve().parents[2]).resolve();o=a.out.resolve();o.mkdir(parents=True,exist_ok=True)
base=a.baseline_root.resolve() if a.baseline_root else r
for n in ['module-src','third-party','scripts']:shutil.copytree(base/n,o/n,dirs_exist_ok=True)
w=o/'module-src/runtime/web';f=w/'src/web.clyth';s=f.read_text();original_s=s;s='extern C void rc_stage_begin(int32 stage)\nextern C void rc_stage_end(int32 stage)\n'+s
s='struct RcIterationTiming {constructor(){rc_stage_begin(8)} on_free(){rc_stage_end(8)}}\n'+s
s=s.replace('for int64 n=0;n<100&&clyth_web_stopping()==0;n+=1{','for int64 n=0;n<100&&clyth_web_stopping()==0;n+=1{RcIterationTiming iterationTiming;')
s=s.replace('HTTPRead read=webReadRequest(fd,&receive);','rc_stage_begin(0);HTTPRead read=webReadRequest(fd,&receive);rc_stage_end(0);').replace('HTTPRead read=web_read_request(fd,pending);','rc_stage_begin(0);HTTPRead read=web_read_request(fd,pending);rc_stage_end(0);').replace('Response response=router.dispatch(read.request);','rc_stage_begin(1);Response response=router.dispatch(read.request);rc_stage_end(1);').replace('string wire=web_response(response,keep);','rc_stage_begin(2);string wire=web_response(response,keep);rc_stage_end(2);')
s=s.replace('if webWriteResponse(fd,&response,keep,&responseState)<0||!keep','rc_stage_begin(2);int64 sent=webWriteResponse(fd,&response,keep,&responseState);rc_stage_end(2);if sent<0||!keep')
s=s.replace('string head=webResponseHead(response,keepAlive)','rc_stage_begin(4);string head=webResponseHead(response,keepAlive);rc_stage_end(4)')
f.write_text(original_s if a.native_only else s);shutil.copy2(r/'rc/tests/alloc_profile.c',w/'c-binding/src/rc_profile.c')
socket=w/'c-binding/src/socket_binding.c';code=socket.read_text();wrappers='\nextern void rc_stage_begin(int32_t);extern void rc_stage_end(int32_t);\n'
for name,ret,params,args,stage in [('clyth_web_recv','int64_t','int32_t fd,void* data,int64_t size','fd,data,size',5),('clyth_web_send','int64_t','int32_t fd,const void* data,int64_t size','fd,data,size',3),('clyth_web_send_parts','int64_t','int32_t fd,const void* head,int64_t head_size,const void* body,int64_t body_size','fd,head,head_size,body,body_size',3),('clyth_web_accept','int32_t','int32_t fd','fd',6),('clyth_web_close','int32_t','int32_t fd','fd',7)]:
 if ret+' '+name+'(' not in code:continue
 code=code.replace(ret+' '+name+'(', 'static '+ret+' rc_impl_'+name+'(',1)
 wrappers+=ret+' '+name+'('+params+'){rc_stage_begin('+str(stage)+');'+ret+' result=rc_impl_'+name+'('+args+');rc_stage_end('+str(stage)+');return result;}\n'
socket.write_text(code+wrappers)
wrapper=o/'wrap.py';wrapper.write_text("""#!/usr/bin/env python3
import os,sys,subprocess,tempfile
from pathlib import Path
a=sys.argv[1:]
if '-c' not in a and '-S' not in a:
 d=Path(tempfile.mkdtemp(prefix='rc-profile-link-'))
 for i,v in enumerate(a):
  if v.endswith(('.o','.a')) and Path(v).is_file():
   dest=d/(str(i)+Path(v).suffix)
   flags=[]
   for n in ['malloc','calloc','realloc','free','memcpy','memmove']:
    flags += ['--redefine-sym',n+'=__wrap_'+n,'--redefine-sym','__real_'+n+'='+n]
   subprocess.run(['objcopy']+flags+[v,str(dest)],check=True)
   a[i]=str(dest)
os.execv(WRAPPER,[WRAPPER]+a)
""".replace('WRAPPER',repr(str(r/'scripts/zig-c.sh'))));wrapper.chmod(0o755)
env=dict(os.environ,CLYTH_HOME=str(o),CLYTH_DISTRIBUTION_ROOT=str(o),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_ZIG_CC=str(wrapper),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
entry=r/'rc/tests/web_ladder.clyth'
if a.native_only:
 (o/'rc/tests').mkdir(parents=True,exist_ok=True);shutil.copy2(entry,o/'rc/tests/web_ladder.clyth');entry=o/'rc/tests/web_ladder.clyth'
with (o/'build.log').open('w') as log:subprocess.run([a.compiler.resolve(),'build',entry,'--mecc=true','-j4','-o',o/'server'],env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
