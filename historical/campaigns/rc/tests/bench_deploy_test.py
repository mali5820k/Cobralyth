#!/usr/bin/env python3
import csv,hashlib,importlib.util,io,json,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest import mock
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('deploy',ROOT/'release/bench_deploy.py');deploy=importlib.util.module_from_spec(spec);spec.loader.exec_module(deploy)
def snapshot(root):return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file()}
def write_json(p,value):p.write_text(json.dumps(value))
class DeploymentTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.docs=self.root/'docs';shutil.copytree(ROOT/'rc/tests/fixtures/clyth-docs',self.docs);self.run=self.make_run('2026-10-24_03-15-42');self.original=snapshot(self.docs)
 def make_run(self,name,value=12):
  run=self.root/name;run.mkdir();config={'groups':['web'],'repetitions':2,'benchmarks':[{'group':'web','name':'plaintext','lanes':[{'name':'Clyth'}]}],'benchmarkRevision':'recorded-source-sha'}
  for name,data in {'benchmark-config.json':config,'run-status.json':{'status':'PASS','timed_samples':2,'correctness_gates':1},'environment.json':{'timestamp':'2026-10-24T03:15:42Z'},'versions.json':{'compiler':'verified hash'},'correctness.json':[{'group':'web','benchmark':'plaintext','lane':'Clyth','status':'PASS'}],'raw-results.json':[{'status':'PASS'},{'status':'PASS'}]}.items():write_json(run/name,data)
  with (run/'summary-results.csv').open('w',newline='') as f:
   w=csv.DictWriter(f,['group','benchmark','lane','samples','median_ns_per_op']);w.writeheader();w.writerow({'group':'web','benchmark':'plaintext','lane':'Clyth','samples':2,'median_ns_per_op':value})
  shutil.copy2(run/'summary-results.csv',run/'table-web-summary.csv');(run/'Clyth_Benchmark_Report.pdf').write_bytes(b'%PDF-1.4\n% publication fixture\n');(run/'web-latency.png').write_bytes(b'\x89PNG\r\n\x1a\nfixture')
  for name in ['compiler','scratch.log','generated.ll','unit.o','library.a']:(run/name).write_bytes(b'not publishable')
  (run/'build').mkdir();(run/'build/binary').write_bytes(b'ELF');return run
 def publish(self,**kwargs):return deploy.deploy_results(self.run,self.docs,**kwargs)
 def assert_prose(self):
  for name,digest in self.original.items():self.assertEqual(snapshot(self.docs)[name],digest,name)
  self.assertTrue(all(name in self.original or name.startswith('assets/benchmarks/') for name in snapshot(self.docs)))
 def test_valid_root(self):self.assertEqual(deploy.validate_docs_root(self.docs),self.docs)
 def test_invalid_root_no_modification(self):
  (self.docs/'assets/js/pages.js').unlink();before=snapshot(self.docs)
  with self.assertRaisesRegex(deploy.DeploymentError,'documentation root'):self.publish()
  self.assertEqual(snapshot(self.docs),before)
 def test_pass_manifest_history_and_allowlist(self):
  with mock.patch('subprocess.Popen',side_effect=AssertionError('no subprocess allowed')):result=self.publish()
  self.assertTrue(result['changed']);latest=self.docs/'assets/benchmarks/latest';history=self.docs/'assets/benchmarks/history'/self.run.name
  self.assertEqual(snapshot(latest),snapshot(history));manifest=json.loads((latest/'benchmark-manifest.json').read_text());self.assertEqual(manifest['tables'],{'web':'table-web-summary.csv'});self.assertEqual(manifest['plots'],['web-latency.png']);self.assertEqual(manifest['benchmarkRevision'],'recorded-source-sha');self.assertEqual(manifest['status'],'PASS');self.assertEqual(manifest['runId'],self.run.name)
  for name,digest in manifest['sha256'].items():self.assertEqual(hashlib.sha256((latest/name).read_bytes()).hexdigest(),digest)
  self.assertFalse((latest/'compiler').exists());self.assertFalse((latest/'build').exists());self.assert_prose()
 def test_failed_run_rejected(self):
  write_json(self.run/'run-status.json',{'status':'FAIL'})
  with self.assertRaises(deploy.DeploymentError):self.publish()
  self.assertFalse((self.docs/'assets/benchmarks').exists());self.assert_prose()
 def test_failed_gate_even_with_pass_receipt(self):
  write_json(self.run/'correctness.json',[{'status':'FAIL'}])
  with self.assertRaises(deploy.DeploymentError):self.publish()
  self.assertFalse((self.docs/'assets/benchmarks').exists())
 def test_missing_metadata_and_report(self):
  for name in ['versions.json','Clyth_Benchmark_Report.pdf','run-status.json','summary-results.csv']:
   with self.subTest(name=name):
    data=(self.run/name).read_bytes();(self.run/name).unlink()
    with self.assertRaises(deploy.DeploymentError):self.publish()
    (self.run/name).write_bytes(data)
 def test_missing_optional_topic_table(self):
  (self.run/'table-web-summary.csv').unlink();self.publish();m=json.loads((self.docs/'assets/benchmarks/latest/benchmark-manifest.json').read_text());self.assertEqual(m['tables'],{});self.assertFalse((self.docs/'assets/benchmarks/latest/table-json-summary.csv').exists())
 def test_incomplete_measurements(self):
  write_json(self.run/'run-status.json',{'status':'PASS','timed_samples':1,'correctness_gates':1})
  with self.assertRaises(deploy.DeploymentError):self.publish()
 def test_missing_configured_gate(self):
  c=json.loads((self.run/'benchmark-config.json').read_text());c['benchmarks'][0]['lanes'].append({'name':'C'});write_json(self.run/'benchmark-config.json',c)
  with self.assertRaises(deploy.DeploymentError):self.publish()
 def test_configured_group_without_workload_rejected(self):
  c=json.loads((self.run/'benchmark-config.json').read_text());c['groups'].append('compiler');write_json(self.run/'benchmark-config.json',c)
  with self.assertRaises(deploy.DeploymentError):self.publish()
 def test_mismatched_topic_table_rejected(self):
  (self.run/'table-web-summary.csv').write_text((self.run/'table-web-summary.csv').read_text().replace(',12',',13'))
  with self.assertRaises(deploy.DeploymentError):self.publish()
 def test_empty_summary_rejected(self):
  (self.run/'summary-results.csv').write_text('group,benchmark,lane,samples,median_ns_per_op\n')
  with self.assertRaises(deploy.DeploymentError):self.publish()
 def test_oversized_optional_raw_is_omitted(self):
  (self.run/'raw-results.json').write_bytes(b'x'*(deploy.MAX_RAW+1));self.publish();self.assertFalse((self.docs/'assets/benchmarks/latest/raw-results.json').exists())
 def test_repeated_deployment_is_idempotent(self):
  self.publish();before=snapshot(self.docs);self.assertFalse(self.publish()['changed']);self.assertEqual(snapshot(self.docs),before)
 def test_history_conflict_requires_explicit_overwrite(self):
  self.publish();before=snapshot(self.docs);(self.run/'versions.json').write_text('{"version":"different"}')
  with self.assertRaisesRegex(deploy.DeploymentError,'different contents'):self.publish()
  self.assertEqual(snapshot(self.docs),before);self.assertTrue(self.publish(overwrite_history=True)['changed']);self.assert_prose()
 def test_new_latest_preserves_history(self):
  self.publish();old=self.docs/'assets/benchmarks/history'/self.run.name;before=snapshot(old);self.run=self.make_run('2026-10-24_04-15-42',8);self.publish();self.assertEqual(snapshot(old),before);self.assertEqual(json.loads((self.docs/'assets/benchmarks/latest/benchmark-manifest.json').read_text())['runId'],self.run.name);self.assert_prose()
 def test_staging_failure_preserves_latest(self):
  self.publish();latest=self.docs/'assets/benchmarks/latest';before=snapshot(latest);self.run=self.make_run('2026-10-24_04-15-42')
  with mock.patch.object(deploy.os,'fsync',side_effect=OSError('disk write failure')):
   with self.assertRaises(OSError):self.publish()
  self.assertEqual(snapshot(latest),before);self.assertFalse(list((self.docs/'assets/benchmarks').glob('.deploy-*')))
 def test_atomic_exchange_failure_preserves_latest(self):
  self.publish();latest=self.docs/'assets/benchmarks/latest';before=snapshot(latest);self.run=self.make_run('2026-10-24_04-15-42')
  with mock.patch.object(deploy.ctypes,'CDLL',return_value=object()):
   with self.assertRaisesRegex(deploy.DeploymentError,'atomic directory'):self.publish()
  self.assertEqual(snapshot(latest),before);self.assertTrue((self.docs/'assets/benchmarks/history'/self.run.name).is_dir());self.assert_prose()
 def test_symlink_outside_docs_rejected(self):
  outside=self.root/'outside';outside.mkdir();(self.docs/'assets/benchmarks').symlink_to(outside,target_is_directory=True)
  with self.assertRaises(deploy.DeploymentError):self.publish()
  self.assertEqual(snapshot(outside),{})
 def test_symlink_artifact_rejected(self):
  p=self.run/'versions.json';data=p.read_bytes();p.unlink();outside=self.root/'external.json';outside.write_bytes(data);p.symlink_to(outside)
  with self.assertRaises(deploy.DeploymentError):self.publish()
 def test_cli_no_git(self):
  trap=self.root/'trap';trap.mkdir();git=trap/'git';git.write_text('#!/bin/sh\necho git-ran > "'+str(self.root/'git-ran')+'"\nexit 99\n');git.chmod(0o755)
  q=subprocess.run([sys.executable,ROOT/'release/bench.py','deploy-results',self.run,'--docs-root',self.docs],env=dict(os.environ,PATH=str(trap)+os.pathsep+os.environ['PATH']),capture_output=True,text=True);self.assertEqual(q.returncode,0,q.stderr);self.assertFalse((self.root/'git-ran').exists());self.assert_prose()
 def test_installed_layout(self):
  install=self.root/'install';(install/'bin').mkdir(parents=True);(install/'libexec').mkdir();shutil.copy2(ROOT/'release/bench.py',install/'bin/clyth-bench');shutil.copy2(ROOT/'release/bench_deploy.py',install/'libexec/bench_deploy.py')
  q=subprocess.run([sys.executable,install/'bin/clyth-bench','deploy-results',self.run,'--docs-root',self.docs],capture_output=True,text=True);self.assertEqual(q.returncode,0,q.stderr)
 def test_auto_deploy_same_implementation_after_pass_only(self):
  spec=importlib.util.spec_from_file_location('bench',ROOT/'release/bench.py');bench=importlib.util.module_from_spec(spec);spec.loader.exec_module(bench)
  config={'cpus':[min(os.sched_getaffinity(0))],'groups':['primitives'],'warmup':0,'repetitions':1,'report':False,'benchmarks':[{'group':'primitives','name':'smoke','lanes':[{'name':'Clyth','correctness':['check'],'expected_stdout':'ok','command':['measure']}]}]};path=self.root/'config.json';write_json(path,config)
  with mock.patch.object(bench,'environment',return_value={'timestamp':'2026-10-24T03:15:42Z'}),mock.patch.object(bench,'invoke',side_effect=[('ok',{}),(json.dumps({'elapsed_ns':10,'operations':1}),{})]),mock.patch.object(bench,'deploy_results',return_value={'status':'PASS'}) as publish,mock.patch('sys.stdout',new=io.StringIO()):
   self.assertEqual(bench.run(path,self.root/'auto',self.docs),'PASS');publish.assert_called_once();self.assertEqual(publish.call_args.args[1],self.docs);self.assertTrue((publish.call_args.args[0]/'run-status.json').is_file())
  with mock.patch.object(bench,'environment',return_value={}),mock.patch.object(bench,'invoke',return_value=('wrong',{})),mock.patch.object(bench,'deploy_results') as publish,mock.patch('sys.stdout',new=io.StringIO()):
   self.assertEqual(bench.run(path,self.root/'failed-auto',self.docs),'INCOMPLETE');publish.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
