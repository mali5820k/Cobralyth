# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Check the emitted decision at real source copy sites and validate native behavior."""
import json
import re
import sys
from measure import HERE, ROOT, SDK, WORK, sha, run

lane=sys.argv[2] if len(sys.argv)>2 else 'column-scoped'
dest=WORK/(lane+'-selection');ir=dest.with_suffix('.ll')
sdk=WORK/(lane+'-sdk')
run(sdk/'bin/clythc','build',HERE/'selection.clyth','--emit-llvm',ir,'-o',dest)
run(dest)
text=ir.read_text()
found={}
for name,expected in [('closed','intrinsic_LocalLayoutCopy'),('aliasUse','deepCopy'),('moveWhole','deepCopy'),('newKey','deepCopy')]:
    functions=re.findall(r'^define [^\n]*?@(?:f|k\.(?:status|result|value))\.'+name+r'\([^\n]*\).*?^}',text,re.M|re.S)
    calls=[method for body in functions for method in re.findall(r'call ptr @f\.Map\.G\.[\w.]+?\.(deepCopy|intrinsic_LocalLayoutCopy)\(',body)]
    assert calls==[expected],(name,calls)
    found[name]=calls[0]
with open(sys.argv[1],'x') as f:json.dump(dict(decisions=found,llvm=sha(ir),native=sha(dest),source=sha(HERE/'selection.clyth')),f,indent=2)
