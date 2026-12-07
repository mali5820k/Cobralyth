# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Regenerate the operation table from immutable same-block samples, without rerunning programs."""
import csv
import json
from collections import defaultdict
from math import comb
from statistics import median
from compare import OUT

def interval(values):
    """Distribution-free median CI using exact binomial sign-test ranks."""
    ordered=sorted(values)
    n=len(ordered)
    rank=0
    while rank+1 <= n//2 and 2*sum(comb(n,k) for k in range(rank+1))/2**n <= .05:
        rank+=1
    return ordered[max(0,rank-1)],ordered[min(n-1,n-rank)]

def write():
    fields=['run','input','operation','implementation','blocks','median_ns_per_op','median_paired_time_over_production','paired_median_95_low','paired_median_95_high','median_process_peak_mib']
    with (OUT/'operations.csv').open('w',newline='') as fp:
        writer=csv.writer(fp,lineterminator='\n');writer.writerow(fields)
        for path in sorted(OUT.glob('*.json')):
            doc=json.loads(path.read_text())
            if 'samples' not in doc:continue
            groups=defaultdict(dict);rss=defaultdict(list)
            for row in doc['samples']:
                if row['block']==0:continue
                for op,cost in row['nsPerOp'].items():
                    groups[row['case'],op,row['lane']][row['block']]=cost
                if 'peakKiB' in row:rss[row['case'],row['lane']].append(row['peakKiB']/1024)
            for (case,op,lane),costs in sorted(groups.items()):
                control=groups[case,op,'production']
                ratios=[cost/control[b] for b,cost in costs.items() if b in control]
                lo,hi=interval(ratios)
                mem=rss[case,lane]
                writer.writerow([path.stem,case,op,lane,len(costs),f'{median(costs.values()):.4f}',f'{median(ratios):.4f}',f'{lo:.4f}',f'{hi:.4f}',f'{median(mem):.2f}' if mem else ''])

if __name__=='__main__': write()
