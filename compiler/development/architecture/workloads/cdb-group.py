#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Linux must report every task stopped before CDB presents a breakpoint."""
import os,select,subprocess as sp,sys,time,tempfile
from pathlib import Path
sdk=Path(sys.argv[1]).resolve()/'bin'
with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
 os.chdir(tmp)
 Path('threads.clyth').write_text("""clythroutine square(int32 x) -> int32 {
    int32 y = x * x;
    return y;
}
int32 main() {
    Routine<int32> worker = run square(7);
    int32 result = worker.join();
    return result - 49;
}
""")
 sp.run([sdk/'clyth','build','--debug','threads.clyth','-o','threads'],check=True)
 for cmd in [b'resume',b'exit']:
    p=sp.Popen([sdk/'cdb','run','./threads'],stdin=sp.PIPE,stdout=sp.PIPE)
    try:
        p.stdin.write(b'breakpoint add result threads.clyth:3\nstart\n')
        p.stdin.flush()
        data=b''
        deadline=time.monotonic()+12
        while b'-> 3 |' not in data:
            assert time.monotonic()<deadline and select.select([p.stdout],[],[],10)[0],data
            msg=os.read(p.stdout.fileno(),4096)
            assert msg,data
            data+=msg
        children=Path(f'/proc/{p.pid}/task/{p.pid}/children').read_text().split()
        child,=[Path('/proc',x) for x in children if Path('/proc',x,'exe').resolve()==Path('threads').resolve()]
        states=[(t/'status').read_text().split('State:')[1].strip().split()[0] for t in (child/'task').iterdir()]
        assert len(states)>=2 and set(states)=={'T'},states
        out=p.communicate(cmd+b'\n',timeout=8)[0]
        assert p.returncode==0 and not child.exists(),out
        if cmd==b'resume':assert b'Program exit status 0' in out,out
        print('All',len(states),'tasks stopped before prompt.',cmd.decode(),'reaped child.')
    finally:
        if p.poll() is None:p.kill();p.wait()
