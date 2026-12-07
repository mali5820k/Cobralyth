#!/usr/bin/env python3
import argparse,hashlib,json,os,pathlib,re,subprocess,time
p=argparse.ArgumentParser();p.add_argument('--compiler',type=pathlib.Path,required=True);p.add_argument('--zig',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--disable',action='store_true');a=p.parse_args();r=pathlib.Path(__file__).resolve().parents[2];b=a.out.resolve();b.mkdir(parents=True,exist_ok=True);rows=[]
e=dict(os.environ,CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_CORE_RETURN_STORAGE='0' if a.disable else '1')
for name in ['return_storage','return_fallback']:
 d=b/name;d.mkdir(exist_ok=True);(d/'core').mkdir(exist_ok=True);env=dict(e,CLYTH_CORE_IR_DUMP=str(d/'core'));start=time.monotonic()
 with (d/'build.log').open('w') as log:x=subprocess.run([a.compiler.resolve(),'build',r/'rvo/tests'/(name+'.clyth'),'--mecc=true','-j4','-o',d/'test'],env=env,stdout=log,stderr=subprocess.STDOUT)
 if x.returncode:print((d/'build.log').read_text()[-5000:]);raise SystemExit(x.returncode)
 x=subprocess.run([d/'test'],capture_output=True,timeout=30);assert x.returncode==0,(name,x.returncode,x.stderr)
 directory=pathlib.Path(re.findall(r'temporary build directory: (.+)',(d/'build.log').read_text())[-1]);ir='\n'.join(f.read_text() for f in directory.glob('*.ll'));bodies={n:body for n,body in re.findall(r'^define [^\n]*?@([^ (]+)\([^\n]*\).*?\{\n(.*?)^}',ir,re.M|re.S)}
 proofs={f.stem:f.read_text().splitlines()[1] for f in (d/'core').glob('*.storage.core')}
 targets=['named_string','written_string','named_pair','named_text','named_array','conditional_string','nested_array','copied_local','default_string','default_text','with_other_cleanup','borrowed_local','borrowed_slot','yy_write'] if name=='return_storage' else ['escaped_string','identity_string','indirect_string','foreign_string','parameter_string','constructor_result','observable_result','pointer_result','shadowed_string','branch_escape','loop_escape','exceptional_string','length_field_escape','recursive_string']
 excerpt='\n\n'.join('FUNCTION '+n+'\n'+bodies.get(n,'MISSING') for n in targets);(d/'ownership-excerpts.txt').write_text(excerpt)
 row={'name':name,'status':'PASS','seconds':time.monotonic()-start,'compiler_sha256':hashlib.sha256(a.compiler.read_bytes()).hexdigest(),'binary_sha256':hashlib.sha256((d/'test').read_bytes()).hexdigest(),'proofs':proofs,'targets':{n:{'string_copy_calls':bodies.get(n,'').count('call ptr @.clyth.string.copy('),'lines':len(bodies.get(n,'').splitlines())} for n in targets}};rows.append(row)
 if not a.disable:
  if name=='return_storage':
   for n in targets:assert 'valid=1' in proofs.get(n+'.storage',''),(n,proofs.get(n+'.storage'))
  else:
   for n in ['escaped_string','identity_string','indirect_string','foreign_string','shadowed_string','branch_escape','loop_escape','exceptional_string','length_field_escape','recursive_string']:assert 'valid=0' in proofs.get(n+'.storage',''),(n,proofs.get(n+'.storage'))
 (b/'results.json').write_text(json.dumps({'status':'PASS','disabled':a.disable,'rows':rows},indent=2));print(name,'PASS',flush=True)
