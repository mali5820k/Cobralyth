#!/usr/bin/env python3
"""Restore a source checkpoint, self-build, compare exact IR/binary, run focused probes."""
import argparse,hashlib,json,os,re,subprocess,tarfile,time
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False);root=out/'source';root.mkdir();rows=[];start=time.monotonic()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with tarfile.open(a.archive) as t:t.extractall(root,filter='data')
manifest=json.loads((root/'RELEASE_CHECKPOINT.json').read_text())
for name,digest in manifest['files'].items():assert sha(root/name)==digest,name
proof=root/'exceptions/results/convergence-final.json'
expected=json.loads(proof.read_text())['samples'][0]
env=dict(os.environ,CLYTH_HOME=str(root),CLYTH_DISTRIBUTION_ROOT=str(root),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1')
runner=out/'resource-run';subprocess.run([root/'scripts/zig-c.sh',root/'ecosystem/tests/resource_run.c','-o',runner],env=env,check=True,capture_output=True)
build_start=time.monotonic()
with (out/'build.log').open('w') as log:subprocess.run([runner,a.compiler.resolve(),'build',root/'compiler/clyth/bootstrap-v1/cmd/clyth/main.clyth','--mecc=true','-j4','-o',out/'compiler'],env=env,cwd=root,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=900)
build_seconds=time.monotonic()-build_start
resources=(out/'build.log').read_text().split('__RESOURCE__ ')[-1].split()
units=Path(re.findall(r'temporary build directory: (.+)',(out/'build.log').read_text())[-1]);ir={f.name:sha(f) for f in sorted(units.glob('*.ll')) if not f.name.endswith('.native.ll')};assert ir==expected['unit_ir_hashes'],'restored IR mismatch'
subprocess.run(['objcopy','--strip-debug',out/'compiler',out/'stripped'],check=True);assert sha(out/'stripped')==expected['stripped_sha256'],'restored stripped compiler mismatch'
subprocess.run([out/'compiler','--core-ir-self-test'],env=env,cwd=root,check=True,capture_output=True)
fixtures=[(name,root/'ecosystem/tests'/(name+'.clyth')) for name in ['json_surface','json_concurrency','ui_retained']]
if (root/'rvo/tests').is_dir():fixtures += [(name,root/'rvo/tests'/(name+'.clyth')) for name in ['return_storage','return_fallback','temporary_projection']]
if (root/'optimizer/tests').is_dir():fixtures += [(name,root/'optimizer/tests'/(name+'.clyth')) for name in ['observation_windows','character_core','web_token_correctness']]
fixtures += [('exception-'+name,root/'exceptions/tests'/(name+'.clyth')) for name in ['basic','cleanup_nested','null_surfaces','thread_promise','pool_failure','protocol_failure','index_protocol_failure','legacy_callable','array_construction','return_cleanup']]
if (root/'runtime-final/tests').is_dir():fixtures += [('runtime-final-'+name,root/'runtime-final/tests'/(name+'.clyth')) for name in ['nested_owner_repro','direct_owner_repro','index_receiver_cleanup','web_header_storage','stream_state','allocator','allocator_thread','json_pool']]
if (root/'web-hard-pass/tests').is_dir():fixtures += [('web-hard-'+name,root/'web-hard-pass/tests'/(name+'.clyth')) for name in ['scan_boundaries','header_value_copy','route_fallback','region_observation','receiver_observation','explicit_custody_call','legacy_frame']]
for name,source in fixtures:
 with (out/(name+'.log')).open('w') as log:subprocess.run([out/'compiler','build',source,'--mecc=true','-j4','-o',out/name],env=env,cwd=root,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
 run=subprocess.run([out/name],env=env,cwd=root,check=True,capture_output=True,timeout=60);rows.append({'name':name,'exit_code':run.returncode,'sha256':sha(out/name)})
for name,digest in manifest['files'].items():assert sha(root/name)==digest,'restored source mutated: '+name
result={'status':'PASS','archive_sha256':sha(a.archive),'input_compiler_sha256':sha(a.compiler),'restored_files':len(manifest['files']),'exact_llvm_units':len(ir),'stripped_sha256':sha(out/'stripped'),'core_self_test':'PASS','focused':rows,'seconds':time.monotonic()-start,'clean_self_build_seconds':build_seconds,'user_cpu_seconds':float(resources[0]),'system_cpu_seconds':float(resources[1]),'peak_child_rss_kib':int(resources[2]),'llvm_bytes':sum(f.stat().st_size for f in units.glob('*.ll') if not f.name.endswith('.native.ll')),'toolchain':'Zig 0.16.0','production':'Core ON O2 LTO OFF MECC ON -j4','scope':'Verified self-hosted companion recovery; not a fresh Go-seed bootstrap.'};(out/'restore.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
