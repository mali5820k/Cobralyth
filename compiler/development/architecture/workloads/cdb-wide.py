#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check automatic wide snapshots, explicit indices, length bounds and recording."""
import os,subprocess as sp,sys,tempfile
from pathlib import Path
work=tempfile.TemporaryDirectory(dir=Path.cwd())
sdk=Path(sys.argv[1]).resolve()
os.chdir(work.name)
s=sdk/'bin'
v=','.join(map(str,range(250)))
open('wide.clyth','w').write('int32 main() {\n    Vector<int32> a = ['+v+'];\n'+''.join('    int32 n%d = %d;\n'%(i,i) for i in range(42))+'    return 0;\n}\n')
for test,opts in [('automatic',[]),('specific',['--line','45','--watch','45:a[249]','--watch','45:a[250]','--watch','45:n41'])]:
 sp.run([s/'clyth','build','--debug','wide.clyth',*opts,'-o',test],check=True)
 for live in (True,False):
  rec=test+'.rec'
  cmd=['--record',rec,'run','./'+test] if live else ['replay',rec]
  out=sp.check_output([s/'cdb',*cmd],text=True,input='breakpoint add wide.clyth:45\nstart\n'+('resume\n' if not live and not opts else '')+('show a[249] + n41\n' if opts else 'show a[63] + n41\n')+'locals\nresume\nexit\n',timeout=30)
  print(out[-560:])
  assert ('a[249] + n41 = 290' if opts else 'a[63] + n41 = 104') in out,out
  assert 'n41   int32   41' in out and ('a[249]   int32   249' if opts else 'a[63]   int32   63') in out and 'a[250]' not in out
