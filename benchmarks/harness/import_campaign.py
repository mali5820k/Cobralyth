# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Import verified native campaign receipts into the permanent measurement store."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from common import ROOT, digest, save_raw


def load(path):return json.loads(path.read_text())


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('suite',type=Path,nargs='?',help='native suite.json directory')
    ap.add_argument('--h2',type=Path);ap.add_argument('--h2-provenance',type=Path,help='JSON keyed by exact server SHA-256, including source and release')
    ap.add_argument('--h2-lanes',type=Path,help='optional lane-specific provenance for identical executables from different releases')
    ap.add_argument('--audit',type=Path);a=ap.parse_args()
    if not a.suite and not a.h2:ap.error('supply a native suite or --h2')
    for record in observations(a):save_raw(record)


def observations(a):
    host=None
    at=lambda p:datetime.fromtimestamp(p.stat().st_mtime,timezone.utc).isoformat()
    if a.suite:
        suite=load(a.suite/'suite.json');groups={}
        for g,info in suite['groups'].items():
            if info['exit']!=0:raise ValueError(f'{g} failed')
            path=a.suite/g/'results.json'
            if digest(path)!=info['receipt_sha256']:raise ValueError(f'{g} receipt mismatch')
            groups[g]=load(path)
        matrix=groups['collections']
        host=dict(cpu=matrix['cpu_model'],os_kernel=matrix['host'])
        yield dict(kind='campaign',schema=1,utc=at(a.suite/'suite.json'),host=host,manifest=suite,groups=groups)
    if a.h2:
        report=load(a.h2);meta=load(a.h2_provenance) if a.h2_provenance else {}
        if report['status']!='PASS' or not report['rows'] or {r['lane'] for r in report['rows']}!=set(report['binaries']):raise ValueError('incomplete HTTP/2 receipt')
        for name,sha in report['binaries'].items():
            if sha not in meta:raise ValueError(f'missing binary provenance for {name}')
        lane_meta={}
        if a.h2_lanes:
            lane_meta=load(a.h2_lanes)
            if set(lane_meta)!=set(report['binaries']): raise ValueError('HTTP lane provenance mismatch')
            for lane,info in lane_meta.items():
                if info.get('executable_sha256')!=report['binaries'][lane]:raise ValueError('incorrect lane executable hash')
        elif len(set(report['binaries'].values()))!=len(report['binaries']):
            raise ValueError('multiple lanes produced the same executable; supply release-specific --h2-lanes')
        host=report.get('host',host)
        if not host:raise ValueError('older HTTP receipts require their same-host native suite for machine provenance')
        if report.get('settings',{}).get('hardware_counters'):
            raise ValueError('counter runs are diagnostics and cannot enter the clean timing series')
        yield dict(kind='h2',schema=1,utc=at(a.h2),host=host,report=report,provenance=meta,
                      **({'lane_provenance':lane_meta} if lane_meta else {}),evidence_sha256=digest(a.h2),audit=a.audit.read_text() if a.audit else None)
if __name__=='__main__':main()
