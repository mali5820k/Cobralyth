# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Validate new-key, borrow, and closed-receiver calls before LLVM optimization."""
import json
import re
import sys
from pathlib import Path
from measure import HERE, WORK, run, sha

lane=sys.argv[1];sdk=WORK/(lane+'-sdk');exe=WORK/(lane+'-dispatch-check');ir=exe.with_suffix('.ll')
run(sdk/'bin/clythc','build',HERE/'dispatch-check.clyth','--emit-llvm',ir,'-o',exe);run(exe)
evidence={}
for function,(recipe,removal) in {'ordinaryErase':('deepCopy','intrinsic_RegularRemove'),'aliasedErase':('deepCopy','remove'),'compactErase':('intrinsic_LocalLayoutCopy','remove')}.items():
    definitions=re.findall(r'^define [^\n]*?@(?:f|k\.(?:status|result|value))\.'+function+r'\([^\n]*\).*?^}',ir.read_text(),re.M|re.S)
    found=re.findall(r'call [^\n]*?@(?:f|k\.result)\.(?:Map|intrinsic_Buckets)\.G\.[\w.]+?\.(deepCopy|intrinsic_LocalLayoutCopy|intrinsic_RegularRemove|remove)\(', '\n'.join(definitions))
    assert found==[recipe,removal],(function,found)
    evidence[function]=found
with Path(sys.argv[2]).open('x') as f:json.dump(dict(calls=evidence,llvm=sha(ir),elf=sha(exe),source=sha(HERE/'dispatch-check.clyth')),f,indent=2)
