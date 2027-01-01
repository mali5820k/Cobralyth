# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'benchmarks/harness'))
from application_results import stability,analyze_app,assets
from runtime_efficiency import quantiles
from publish import write

class AppTests(unittest.TestCase):
    def test_lifecycle_histograms_and_tail_support(self):
        self.assertEqual(quantiles({16:10000},8),{'p50_us':.018,'p95_us':.018,'p99_us':.018,'p999_us':.018})
        self.assertEqual(quantiles({32:100000},32)['p9999_us'],.003)
        self.assertNotIn('p9999_us',quantiles({32:99999},32))
        self.assertEqual(quantiles({1023:100000},32),{})
    def test_plateau_requires_independent_holdout(self):
        point={'operations_per_second':300,'p99_us':4}
        self.assertTrue(stability([point]*30)['verified'])
        self.assertFalse(stability([point]*26+[dict(point,p99_us=6)]*4)['verified'])
    def test_published_portfolio(self):
        from common import RESULTS
        root=RESULTS
        catalog=json.loads((root/'latest.json').read_text())
        for ref in catalog.get('application_portfolio',[]):
            d=json.loads((root/ref['file']).read_text())
            self.assertEqual(d['id'],ref['run'])
            if d['kind']=='http-concurrent':
                for cell in d['cells']:
                    c=cell['configuration']
                    self.assertFalse(set(c['server_cpus'])&set(c['load_cpus']))
                    self.assertEqual(c['concurrency'],c['connections']*c['streams_per_connection'])
                    if c['protocol']=='HTTP/1.1':self.assertEqual(c['streams_per_connection'],1)
            else:
                for c in d['cells']:
                    timeline=json.loads(gzip.decompress((root/c['series']).read_bytes()))
                    self.assertEqual(sum(s['operations'] for s in timeline['series']),c['metrics']['operations'])
                    self.assertEqual(c['independent_runs'],1)
                    if c['track']=='http':
                        for exit_record in c['metrics']['process_exits']:
                            self.assertFalse(exit_record['kill_escalation'])
                            self.assertIn(exit_record['exitcode'],(0,143,-15))
                    else:self.assertEqual(c['metrics']['process_exit'],0)
                    self.assertEqual(c['metrics']['failures'],0)
if __name__=='__main__':unittest.main()
