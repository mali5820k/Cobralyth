# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Export a website chart index for one published campaign using only stored results."""
import argparse
import json
from pathlib import Path
import sys

from common import RESULTS, encode


def chart_index(results, campaign):
    if not campaign or Path(campaign).name != campaign or campaign in ('.', '..'):
        raise ValueError('expected a campaign ID')

    def read(path):
        return json.loads((results / path).read_bytes())

    manifest = read(Path('campaigns') / campaign / 'index.json')
    if manifest['campaign'] != campaign:
        raise ValueError('campaign identity mismatch')
    latest = read('latest.json')
    history = {item['run']: item for item in latest['history']}
    applications = {item['run']: item for item in latest.get('application_portfolio', [])}
    groups = {}
    cells = []
    for name, group in manifest['groups'].items():
        runs = []
        for run in group['raw']:
            item = dict(history[run])
            if run in applications:
                app = applications[run]
                item['application_index'] = app['file']
                if app['kind'] == 'runtime-efficiency':
                    overview = read(app['file'])
                    if overview['id'] != run or overview['kind'] != app['kind'] or len(overview['cells']) != app['cells']:
                        raise ValueError('inconsistent application index: ' + run)
                    for cell in overview['cells']:
                        cells.append(dict(cell, group=name, run=run, qualification=item['qualification']))
            runs.append(item)
        groups[name] = dict(status=group['status'], runs=runs)
    return dict(schema_version=1, campaign=campaign, release=manifest['release'],
                evidence=manifest['evidence'], groups=groups, efficiency_cells=cells)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=RESULTS)
    parser.add_argument('--campaign', required=True)
    args = parser.parse_args()
    sys.stdout.buffer.write(encode(chart_index(args.results, args.campaign)))
