from pathlib import Path
import subprocess,re,os,argparse,json
p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--work',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);a=p.parse_args();b=a.build.resolve();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True);z=str(a.zig.resolve());objects=[]
for p in b.glob('unit-*.ll'):
 if not re.fullmatch('unit-[0-9]+',p.stem):continue
 s=re.sub(r'^(define [^\n]*?)\s*\{$',r'\1 sanitize_address {',p.read_text().replace('@main(', '@clyth_fixture_main('),flags=re.M);ir=w/p.name;ir.write_text(s);obj=ir.with_suffix('.o');q=subprocess.run([z,'cc','-target','x86_64-linux-gnu','-O0','-c',str(ir),'-o',str(obj)],capture_output=True,text=True);assert q.returncode==0,q.stderr;objects.append(obj)
for name in ['clyth_mecc_runtime.c','clyth_exception_runtime.c']:
 p=b/name;obj=w/(p.stem+'.o');q=subprocess.run(['cc','-g','-O0','-fsanitize=address,undefined','-fno-omit-frame-pointer','-c',str(p),'-o',str(obj)],capture_output=True,text=True);assert q.returncode==0,q.stderr;objects.append(obj)
h=w/'harness.c';h.write_text('extern long work(void);int main(void){for(int i=0;i<10000;i++)if(work()!=26)return 1;return 0;}');ho=w/'harness.o';subprocess.run(['cc','-O0','-fsanitize=address,undefined','-c',str(h),'-o',str(ho)],check=True);objects.append(ho)
q=subprocess.run(['cc','-fsanitize=address,undefined','-o',str(w/'fixture')]+[str(p) for p in objects],capture_output=True,text=True);assert q.returncode==0,q.stderr
q=subprocess.run([str(w/'fixture')],env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0'),capture_output=True,text=True);assert q.returncode==0,(q.returncode,q.stdout,q.stderr);print('ASAN 10000 old/new generation replacements using instrumented generated LLVM + native runtime PASS')

(w/'sanitizer.json').write_text(json.dumps({'status':'PASS','replacements':10000,'generatedLLVM':'ASAN/O0','nativeRuntime':'ASAN+UBSan/O0','leakSanitizer':False,'note':'Validation-only GNU sanitizer build; production remains Zig0.16/CoreON/O2/noLTO/MECCON/j4.'},indent=2))
