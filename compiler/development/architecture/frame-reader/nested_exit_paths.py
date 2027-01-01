# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise nested handler release on real native results and instrument each destructor."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import sys
from managed_exit_contracts import TYPES, audit_nested
from borrow_probes import native_text

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('sdk', type=Path)
parser.add_argument('work', type=Path)
args = parser.parse_args()
sdk, work = args.sdk.resolve(), args.work.resolve()
work.mkdir(parents=True, exist_ok=True)
exe = sdk / 'bin/clythc'
os.environ.setdefault('ZIG_LOCAL_CACHE_DIR', str(work/'zig-local'))
os.environ.setdefault('ZIG_GLOBAL_CACHE_DIR', str(work/'zig-global'))
os.environ.setdefault('CLYTH_ZIG_TARGET', os.uname().machine+'-linux-musl')
def run(*cmd):
 p=subprocess.run(cmd,capture_output=True,text=True)
 if p.returncode: raise ValueError(f'{cmd}: status {p.returncode}\n{p.stderr}\n{p.stdout}')
 return p
src=work/'packets.clyth';src.write_text(TYPES)
arc=src.with_suffix('.cmod');run(exe,'build-module',src,'--name','packets','-o',arc)
obj=src.with_suffix('.o');obj.write_bytes(subprocess.check_output(['ar','p',arc,'unit.o']));run('objcopy','--redefine-sym','free=nested_free',obj)
tmpl='''module-semantics: MODE-by-default
import packets
int32 route=0;
Packet make(){return new Packet([11,13]);}
int32 observe(view<Packet> p,view<Vector<int32>> data){return p.value+data[0];}
int32 step(){if(route==2){raise End.Late("after");}return 8;}
int32 decode(){
 Packet held=ALLOC;ALIAS alias=PREFIXheld;BUF cells=PREFIXalias.points;
 if(observe(alias,cells)!=11){return 97;}
 try{
   FIRST_ARM
   if(route==1){raise End.Late("before");}
   try{if(route==2){raise End.Early("inner");}}
   catch(End.Early inner){held=null;INSIDE}
   NORMAL
 }catch(End.Late e){HANDLER}
 AFTER_OUTER
}
int32 main(){route=0;int32 a=decode();route=1;int32 b=decode();route=2;int32 c=decode();
 if(a!=A || b!=B || c!=C){return 95;}return 0;}'''
cases=[
 ('scalar-owner','', 'int32 next=8;return next;','return held.points[0];',11,8,True),
 ('scalar-alias','', 'int32 next=8;return next;','return alias.points[0];',11,8,True),
 ('scalar-child','', 'int32 next=8;return next;','return cells[0];',11,8,True),
 ('throw-in-handler','raise End.Late("after");','return 8;','return 19;',19,19,True),
 ('throw-in-work','', 'int32 next=step();return next;','return 19;',19,19,True),
 ('stale-owner','', 'int32 next=step();return next;','return held.value;',0,0,False),
 ('stale-child','', 'int32 next=step();return next;','return cells[0];',0,0,False),
 ('stale-in-catch','raise End.Late("after");','return 8;','return alias.value;',0,0,False),
 ('stale-on-normal','', 'return alias.value;','return 19;',0,0,False)]
cases=[(*case, "") for case in cases]
# The outer normal join has its own predecessors. A releasing arm ending
# in return or throw cannot make the object stale on a separate fallthrough.
for binding, read in [('owner','held.points[0]'),('alias','alias.points[0]'),('child','cells[0]')]:
    cases += [
        ('continuing-'+binding, 'int32 n=8;return n;', '', 'return 7;', 7, 8, True, 'return '+read+'-3;'),
        ('rejoining-'+binding, 'int32 n=8;', '', 'return 7;', 0, 0, False, 'return '+read+'-3;'),
        ('throwing-'+binding, 'int32 n=step();return n;', '', 'return 7;', 7, 7, True, 'return '+read+'-3;'),
    ]
cases=[(*case, "", 8, None) for case in cases]
# Each route runs independently in main. A throw from the direct branch
# can reach Late even though the nested Early handler never executes.
direct = 'if(route==0){held=null;int32 y=8;return y;}'
throwing = 'if(route==0){held=null;raise End.Late("top");}'
for name,branch,handler,a,b,positive,witness in [
    ('direct-exit',direct,'return alias.points[0];',8,11,True,None),
    ('direct-exit-child',direct,'return cells[0];',8,11,True,None),
    ('direct-unwind',throwing,'return 7;',7,7,True,None),
    ('direct-unwind-stale',throwing,'return alias.points[0];',0,0,False,throwing),
    ('direct-use-stale','if(route==0){held=null;return cells[0];}','return cells[0];',0,0,False,None),
    ('direct-call','if(route==0){held=null;int32 y=step();return y;}','return 7;',8,7,True,None),
    ('direct-else','if(route==0){int32 x=8;held=null;return x;}else{if(alias.points[0]!=11){return 99;}}','return alias.points[0];',8,11,True,None),
]:
    cases.append((name,'','int32 next=8;return next;',handler,b,8,positive,'',branch,a,witness))
failed=[];out={};hashes={}
for name,inside,normal,handler,b,c,positive,after,first,a,witness in cases:
 for style,mode,prefix in [('implicit','share',''),('short','copy','view '),('full','copy','')]:
  for allocation,init in [('local','new Packet([11,13])'),('factory','make()')]:
   label=f'{name}-{style}-{allocation}'
   s=tmpl
   for old,new in [('FIRST_ARM',first),('a!=A',f'a!={a}'),('MODE',mode),('ALLOC',init),('ALIAS','view<Packet>' if style=='full' else 'Packet'),('BUF','view<Vector<int32>>' if style=='full' else 'Vector<int32>'),('PREFIX',prefix),('INSIDE',inside),('NORMAL',normal),('HANDLER',handler),('AFTER_OUTER',after),('b!=B',f'b!={b}'),('c!=C',f'c!={c}')]:s=s.replace(old,new)
   path=work/(label+'.clyth');path.write_text(s);ir=path.with_suffix('.ll');binfile=path.with_suffix('')
   try:
    args=(exe,'build',path,'--module','packets='+str(arc),'--emit-llvm',ir,'-o',binfile)
    result=subprocess.run(args,capture_output=True,text=True)
    if not positive:
     assert result.returncode and ('CLY2101' in result.stderr or 'use after transfer or destruction' in result.stderr),result.stderr or 'accepted stale read'
     if witness:
      first_line=next(i for i,line in enumerate(s.splitlines(),1) if witness in line)
      note=result.stderr.split('Backing lifetime ended here.',1)[1].splitlines()[1]
      assert f':{first_line}:' in note, (label, note)
     out[label]=result.stderr;continue
    assert result.returncode==0,result.stderr
    run(binfile)
    audit_nested(run,sdk,ir,[obj],calls=3,owned_packet=True)
    h=hashlib.sha256(native_text(binfile)).hexdigest(); assert hashes.setdefault((name,allocation),h)==h
    out[label]=h
   except Exception as ex:
    print(label,str(ex),flush=True);failed.append(label);out[label]={'failure':str(ex)}
(work/'results.json').write_text(json.dumps(out,indent=2)+'\n')
print(len(out)-len(failed),'passed;',len(failed),'failed',flush=True);sys.exit(bool(failed))
