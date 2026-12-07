# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run a private SDK through table fault injection and native generations."""
import importlib.util
import os
import sys
from candidate import BASE, ROOT, WORK
os.environ.update(CLYTH_TABLE_BASE=str(BASE),CLYTH_TABLE_WORK=str(WORK))
path=ROOT/'experimental/table-study'
sys.path.insert(0,str(path))
spec=importlib.util.spec_from_file_location('table_qualification',path/'qualify.py')
validation=importlib.util.module_from_spec(spec)
spec.loader.exec_module(validation)
if __name__=='__main__':
    lane=sys.argv[1];(WORK/(lane+'-sdk')/'tmp').mkdir(exist_ok=True)
    validation.qualify(lane,sealed_grouped=True)
