# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check the release series without executing any benchmark or needing a site checkout."""
import csv
import gzip
import hashlib
import json
import statistics
import sys
import tempfile
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'benchmarks/harness'))
from analyze import analyze,summary
from publish import publish
from common import RESULTS
from run import steady_tail,search_data


class PublicationTests(unittest.TestCase):
    def test_exact_interval(self):
        self.assertEqual(summary([1,2,3,4,5,6])['median_ci95'],[1,6])
        self.assertIsNone(summary([1,2,3])['median_ci95'])
        self.assertEqual(summary([5]*12)['iqr'],0)

    def test_steady_window_requires_duration_and_holdout(self):
        self.assertTrue(steady_tail([2_000_000]*32,8))
        self.assertFalse(steady_tail([10_000]*32,8))
        self.assertFalse(steady_tail([2_000_000]*24+[2_500_000]*8,8))
        self.assertFalse(steady_tail([2_000_000]*31,8))

    def test_counted_inputs(self):
        for seed in (0,173,541,65535):
            text,hit,miss=search_data(seed)
            self.assertIn(b'\x00',hit)
            self.assertGreaterEqual(text.find(hit,31),31)
            self.assertEqual(text.find(miss),-1)

    def test_release_integrity(self):
        catalog=json.loads((RESULTS/'latest.json').read_text())
        schema=json.loads((RESULTS/'schema-v1.json').read_text())
        self.assertTrue(set(schema['required'])<=catalog.keys())
        required=schema['properties']['records']['items']['required']
        histories={h['run']:h for h in catalog['history']}
        for row in catalog['records']:
            self.assertTrue(set(required)<=row.keys())
            if row['workload']=='array.copy' and row['track']=='idiomatic':
                self.assertNotIn('paired_ratio',row)
                self.assertIn('comparability',row)
            self.assertEqual(histories[row['run']]['qualification'],'qualified')
            self.assertIn(row['machine'],catalog['machines'])
            build=catalog['builds'][row['build_id']]
            self.assertEqual(row['executable_sha256'],build['executable_sha256'])
            self.assertTrue((RESULTS/row['raw']).is_file())
            self.assertGreaterEqual(row['statistics']['n'],6)
        for h in histories.values():
            raw=RESULTS/'raw'/(h['run']+'.json.gz')
            payload=gzip.decompress(raw.read_bytes())
            self.assertEqual(hashlib.sha256(payload).hexdigest(),h['run'])
            result=analyze(json.loads(payload),'raw/'+raw.name)
            self.assertEqual(result,json.loads((RESULTS/h['file']).read_text()))
        with (RESULTS/'summary.csv').open() as stream:
            self.assertEqual(sum(1 for _ in csv.DictReader(stream)),len(catalog['records']))

    def test_eight_languages_and_runtime_phase_provenance(self):
        release=json.loads((RESULTS/'releases/v1.0.0.json').read_text())
        history=lambda role:json.loads((RESULTS/release['histories'][role]).read_text())['records']
        cells=history('idiomatic')
        self.assertEqual({r['language'] for r in cells},{'clyth','c','cpp','go','rust','java','javascript','csharp'})
        for mode in ('dotnet-native-aot','dotnet-tiered-jit'):
            self.assertTrue(any(r['implementation']==mode and r['language']=='csharp' for r in cells))
        for lang in ('java','csharp','javascript'):
            phases={r['phase'] for r in cells if r['language']==lang and r['implementation']!='dotnet-native-aot'}
            self.assertTrue({'fresh-process','cold-first-kernel','jit-warmup','warm-kernel'}<=phases)
            self.assertTrue(any(r['language']==lang and r['phase']=='verified-timing-plateau' for r in history('jit_confirmation')))
        self.assertEqual({r['release'] for r in cells if r['language']=='clyth'},{release['release']})
        matched=[r for r in history('http2') if r['language']=='clyth']
        self.assertEqual({r['release'] for r in matched},{release['release'],release['previous_release']})

    def test_offline_republication(self):
        base=ROOT/'.build';base.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as scratch:
            dst=Path(scratch);(dst/'raw').symlink_to(RESULTS/'raw',target_is_directory=True)
            publish(dst)
            self.assertFalse((dst/'latest.json.gz').exists())
            for f in ('latest.json','summary.csv','charts/index.json','charts/history.csv','V1.0.0.md','releases/v1.0.0.json'):
                self.assertEqual((dst/f).read_bytes(),(RESULTS/f).read_bytes())
            if (RESULTS/'applications/index.json').exists():
                expected={f.relative_to(RESULTS) for f in (RESULTS/'applications').rglob('*') if f.is_file()}
                actual={f.relative_to(dst) for f in (dst/'applications').rglob('*') if f.is_file()}
                self.assertEqual(expected,actual)
                for f in expected|{Path('HTTP-APPLICATIONS.md')}:
                    self.assertEqual((dst/f).read_bytes(),(RESULTS/f).read_bytes(),str(f))
                release=Path('releases/v1.0.0-applications.json')
                if (RESULTS/release).exists():self.assertEqual((dst/release).read_bytes(),(RESULTS/release).read_bytes())


if __name__=='__main__':unittest.main()
