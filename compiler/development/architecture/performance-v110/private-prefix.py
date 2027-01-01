#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check when a subsequent use is outside the partial-construction interval."""
import subprocess
import sys
from pathlib import Path

cc, work = (Path(arg).resolve() for arg in sys.argv[1:])
work.mkdir(parents=True)
loop = 'int32 i=0; while (i<200) { v.push(i); i=i+1; }'
snapshot = 'Vector<int32> snap=v; snap[5]=40; if (v[5]!=5 || snap[5]!=40) { return 1; }'
for name, before, after, expected in [
    ('snapshot', '', snapshot, 1),
    ('alias-before', 'view<Vector<int32>> observed=v;', 'if (observed[5]!=5) {return 2;}', 0),
    ('alias-after', '', 'view<Vector<int32>> seen=v; seen[5]=37; if (v[5]!=37) {return 3;}', 1),
    ('nested', 'int32 j=0; while (j<2) {', snapshot+' j=j+1; }', 0),
]:
    src=work/(name+'.clyth')
    src.write_text('module-semantics: copy-by-default\nint32 main() { Vector<int32> v=new Vector<int32>(); '
                   +before+loop+after+' return 0; }\n')
    ir=work/(name+'.ll')
    exe=work/name
    subprocess.run([cc,'build',src,'--emit-llvm',ir,'-o',exe],check=True)
    subprocess.run([exe],check=True)
    got=ir.read_text().count('call i1 @dense.first.batch(')
    assert got==expected,(name,got,expected)
    print(name, 'batch sites',got)
