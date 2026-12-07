# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Isolate compact-handler placement from direct grouped erasure on ordinary clones."""
import argparse
import json
import os
from pathlib import Path
from measure import HERE, ROOT, SDK, WORK, OUT, compare, legacy, scalar, report, run, sha, transition
from importlib import util

def finish(dest,new=None):
    dest.mkdir(parents=True,exist_ok=True);os.sched_setaffinity(0,{2})
    compare.OUT=legacy.OUT=scalar.OUT=report.OUT=dest
    if new is None:new=['column-scoped-outline','column-scoped-project']
    for lane in new:
        sdk=WORK/(lane+'-sdk')
        run(sdk/'bin/clythc','build',HERE/'transition.clyth','-o',WORK/(lane+'-transition'))
    panel=['production','std','column-scoped',*new]
    for name,seed in [('screen',691381),('confirmation',523717)]:
        compare.measure(panel,name+'-distributions',15,seed)
        legacy.measure(panel,name+'-records',seed+5,15)
    transition(['production',*new],dest)
    # Reuse the original scalar receipt only when the whole executable matches.
    matches={lane:sha(WORK/(lane+'-scalar')) for lane in ['production',*new]}
    if len(set(matches.values()))>1:
        scalar.measure(['production',*new],'scalar',973417,9)
    from candidates import old
    corpus=ROOT/'.build/storage-proof';expected=old.pinned('expected-index')
    apps={}
    for lane in ['production',*new]:
        sdk=SDK if lane=='production' else WORK/(lane+'-sdk')
        exe=WORK/(lane+'-ordered-families')
        run(sdk/'bin/clythc','build',corpus/'families.clyth','-o',exe)
        out=run(exe,cwd=corpus,capture_output=True).stdout
        assert out==expected
        apps[lane]=sha(exe)
    with (dest/'applications.json').open('x') as f:
        json.dump(dict(scalarExecutables=matches,identifierExecutables=apps,identifierOracle=sha(corpus/'expected-index')),f,indent=2)
    readonly=util.spec_from_file_location('readonly',HERE/'scoped-panel.py')
    module=util.module_from_spec(readonly);readonly.loader.exec_module(module)
    read_panel=['production',*new]
    if 'column-scoped-values' in new:read_panel+=['column-scoped-inline','column-scoped-native']
    module.readonly(dest,read_panel)
    report.write()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT/'erasure');p.add_argument('--lanes',nargs='+');a=p.parse_args();finish(a.out,a.lanes)
