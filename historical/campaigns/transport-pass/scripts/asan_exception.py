from pathlib import Path
import re,subprocess,os,argparse,json
arg=argparse.ArgumentParser();arg.add_argument('--ir',type=Path,required=True);arg.add_argument('--work',type=Path,required=True);arg.add_argument('--support',type=Path,required=True);arg.add_argument('--zig',type=Path,required=True);a=arg.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True);p=a.ir.resolve();s=p.read_text();m=re.search(r'^define [^\n]*@work\([^\n]*\).*?^}',s,re.M|re.S);assert m
body=m[0];arms=list(re.finditer(r'store i1 false, ptr (%[^\s]+)',body));assert len(arms)>=2
idx=arms[1].end();q=re.search(r'icmp ne ptr %[^,]+, null',body[idx:]);assert q;start=idx+q.start();end=idx+q.end();body=body[:start]+'icmp ne ptr null, null'+body[end:];s=s[:m.start()]+body+s[m.end():];s=re.sub(r'^(define [^\n]*?)\s*\{$',r'\1 sanitize_address {',s,flags=re.M);ir=w/'forced-null.ll';ir.write_text(s)
z=str(a.zig.resolve());q=subprocess.run([z,'cc','-target','x86_64-linux-gnu','-O0','-c',str(ir),'-o',str(w/'forced-null.o')],capture_output=True,text=True);assert q.returncode==0,q.stderr
objects=[w/'forced-null.o']+list(a.support.resolve().glob('clyth_*runtime.o'));assert len(objects)==3
for other in a.support.resolve().glob('unit-*.ll'):
 if '@work(' not in other.read_text():objects.append(other.with_suffix('.o'))
q=subprocess.run(['cc','-fsanitize=address,undefined','-o',str(w/'fixture')]+[str(p) for p in objects],capture_output=True,text=True);assert q.returncode==0,q.stderr
q=subprocess.run([str(w/'fixture')],env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'),capture_output=True,text=True);assert q.returncode==0,(q.returncode,q.stdout,q.stderr);print('Forced exceptional edge after capture, before slot clear: catch+ASAN PASS')

(w/'fault.json').write_text(json.dumps({'status':'PASS','exceptionEdgeForced':True,'caught':True,'sanitizers':'ASAN generated LLVM and ASAN+UBSan native runtime','leakSanitizer':False},indent=2))
