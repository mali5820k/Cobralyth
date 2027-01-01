# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'benchmarks/harness'))
import campaign
from application_results import render_portfolio
from common import atomic_json

class CampaignTests(unittest.TestCase):
    def plan(self,*options):
        with tempfile.TemporaryDirectory(dir=ROOT/'.build') as d:
            output=io.StringIO()
            with mock.patch.object(campaign,'BASE',Path(d)),mock.patch.object(sys,'argv',['benchmark.sh','plan',*options]),contextlib.redirect_stdout(output):
                campaign.main()
            return output.getvalue().splitlines()

    def test_case_selects_only_matrix(self):
        plan=self.plan('--case','vector.growth','--languages','cpp,rust')
        self.assertEqual(len(plan),1)
        self.assertIn('--languages cpp,rust --case vector.growth',plan[0])

    def test_protocols_and_native_aot_have_distinct_jobs(self):
        commands=self.plan('--tracks','sustained-http','--languages','csharp')
        self.assertEqual(len(commands),2)
        self.assertTrue(all('--lanes kestrel,kestrel-native-aot' in cmd for cmd in commands))
        self.assertIn('--protocol h2',commands[0])
        self.assertIn('--protocol http1',commands[1])

    def test_protocols_survive_latest_summary(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'.build') as d:
            area=Path(d)
            cell=dict(track='http',lane='shared',seconds=300,gc_applicable=False,
                      metrics=dict(operations_per_second=10,cpu_ns_per_operation=2,rss_median_kib=512,throughput_per_mib=20))
            refs=[]
            for proto in ('HTTP/1.1','HTTP/2'):
                path=area/str(len(refs))
                atomic_json(path,dict(kind='runtime-efficiency',measured_at='2026-11-28',cells=[dict(**cell,configuration=dict(protocol=proto))]))
                refs.append(dict(file=path.name))
            render_portfolio(area,refs,lambda path,content:path.write_bytes(content))
            report=(area/'HTTP-APPLICATIONS.md').read_text()
            for proto in ('HTTP/1.1','HTTP/2'):self.assertIn('shared ('+proto+')',report)

class BudgetAndRecoveryTests(unittest.TestCase):
    def test_deadline_kills_a_listener_child_that_ignores_term(self):
        import time
        from deadline import bounded
        with tempfile.TemporaryDirectory(dir=ROOT/'.build') as folder:
            pidfile=Path(folder)/'pid'
            child="import os,signal,sys,time;from pathlib import Path;signal.signal(signal.SIGTERM,signal.SIG_IGN);Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(30)"
            parent="import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',sys.argv[1],sys.argv[2]]);time.sleep(30)"
            self.assertEqual(bounded([sys.executable,'-c',parent,child,str(pidfile)],0.5),124)
            pid=int(pidfile.read_text())
            for _ in range(20):
                stat=Path(f'/proc/{pid}/stat')
                if not stat.exists() or stat.read_text().rsplit(')',1)[1].split()[0]=='Z':
                    break
                time.sleep(.02)
            else:
                self.fail('descendant survived the campaign deadline')

    def test_timeout_reserves_only_the_remaining_time_for_publication(self):
        import deadline
        with mock.patch.object(sys,'argv',['benchmark.sh','run','--id','budget-test']), \
             mock.patch.object(deadline,'bounded',side_effect=[124,0]) as run, \
             mock.patch.object(deadline.time,'monotonic',side_effect=[0.,1137.,1193.]), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(deadline.main(),124)
        self.assertEqual(run.call_args_list[0].args[1],1136)
        command,remaining=run.call_args_list[1].args
        self.assertEqual(command[-3:],['publish','--id','budget-test'])
        self.assertLessEqual(1137+remaining+2,1197)

    def test_publication_has_no_timing_host_preconditions(self):
        with mock.patch.object(sys,'argv',['benchmark.sh','publish','--id','prior']), \
             mock.patch.object(campaign.os,'sched_getaffinity',side_effect=AssertionError('timing host inspected')):
            self.assertEqual(campaign.parse().action,'publish')

    def test_partial_publication_uses_only_committed_runtime_cells(self):
        import json
        from campaign_export import partial_app
        with tempfile.TemporaryDirectory(dir=ROOT/'.build') as folder:
            root=Path(folder)
            area=root/'.build/benchmark-campaigns/short'
            parent=root/'.build/http-portfolio/short-eff-http-h2-4'
            parent.mkdir(parents=True)
            frozen=dict(settings={'cpu':0},host={},lanes={'node-http':{},'kestrel':{}})
            atomic_json(parent/'measurement-inputs.json',frozen)
            atomic_json(parent/'partial.json',dict(frozen,kind='runtime-efficiency',utc='2026-11-28',rows=[],errors=[],unsupported={}))
            (parent/'node-http-4').mkdir()
            atomic_json(parent/'node-http-4/measurement.json',dict(lane='node-http',operations=120,failures=0))
            (parent/'kestrel-4').mkdir()
            (parent/'kestrel-4/client.log').write_text('listener ready')
            with mock.patch('campaign_export.ROOT',root):
                result=partial_app(area,'eff-http-h2-4')
                self.assertTrue(result['partial'])
                self.assertEqual([r['lane'] for r in result['rows']],['node-http'])
                atomic_json(parent/'node-http-4/measurement.json',dict(lane='node-http',operations=120,failures=1))
                with self.assertRaises(ValueError):
                    partial_app(area,'eff-http-h2-4')


class WebsiteExportTests(unittest.TestCase):
    """A failed import or render must leave a local documentation site unchanged."""

    def setUp(self):
        import website_export

        self.export = website_export.export_site
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = Path(tmp.name)
        tools = self.site / "tools"
        tools.mkdir()
        (tools / "build_site.py").touch()
        (tools / "import_benchmarks.py").write_text(
            "from pathlib import Path\nPath('index.html').write_text('new')\n")
        (tools / "import_endurance.py").write_text("raise SystemExit(1)\n")
        (self.site / "build.sh").write_text("test -f index.html\n")
        (self.site / "index.html").write_text("old")

    def test_import_failure_is_staged(self):
        import subprocess
        with self.assertRaises(subprocess.CalledProcessError):
            self.export(self.site, "comparison", "partial")
        self.assertEqual((self.site / "index.html").read_text(), "old")

    def test_render_failure_is_staged(self):
        import subprocess
        (self.site / "build.sh").write_text("exit 2\n")
        with self.assertRaises(subprocess.CalledProcessError):
            self.export(self.site, "comparison")
        self.assertEqual((self.site / "index.html").read_text(), "old")

    def test_export_changes_only_generated_files(self):
        (self.site / "guide.md").write_text("author edits")
        with contextlib.redirect_stdout(io.StringIO()):
            self.export(self.site, "comparison")
        self.assertEqual((self.site / "index.html").read_text(), "new")
        self.assertEqual((self.site / "guide.md").read_text(), "author edits")
        with self.assertRaises(ValueError):
            self.export(self.site, "../missing")
