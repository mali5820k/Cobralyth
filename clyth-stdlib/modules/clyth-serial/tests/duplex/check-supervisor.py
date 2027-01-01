# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run the published V1 child ABI against a Clyth supervisor using a Linux PTY."""
import argparse,fcntl,hashlib,json,os,pty,select,signal,subprocess,sys,termios,time
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
for n in ('session','client','out'): p.add_argument('--'+n,type=Path,required=True)
a=p.parse_args();s=a.session.resolve();c=a.client.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
outcomes=[];fd,slave=pty.openpty();device=os.ttyname(slave); original=termios.tcgetattr(slave)
def cmd(child,baud='115200',fmt='8N1',flow='none',timeout='150'):
    return [s,device,baud,fmt,flow,timeout,'--',*child]
def restored():
    if termios.tcgetattr(slave)!=original:return False
    exclusive=bytearray(4);fcntl.ioctl(slave,getattr(termios,"TIOCGEXCL",0x80045440),exclusive,True)
    return int.from_bytes(exclusive,sys.byteorder)==0
def wait_until(test):
    deadline=time.monotonic()+4
    while not test():
        if time.monotonic()>deadline: raise AssertionError('condition did not become true')
        time.sleep(.01)
def readn(n):
    data=b''
    while len(data)<n:
        assert select.select([fd],[],[],3)[0],data
        data+=os.read(fd,n-len(data))
    return data
def add(name):
    assert restored(),name
    outcomes.append(name)
def launch(args, **opts):return subprocess.Popen(args,cwd=out,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,**opts)
def run_simple(args,status,case):
    r=subprocess.run(args,cwd=out,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=6)
    assert r.returncode==status,(case,r.returncode,r.stdout);add(case)
try:
    with launch(cmd([c,'exchange'])) as child:
        try:
            for i in range(2):
                msg=b'A\x00\xff'+bytes([i]); assert readn(4)==msg
                os.write(fd,msg[:2]);time.sleep(.01);os.write(fd,msg[2:])
            assert child.wait(timeout=4)==0,child.stdout.read()
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=4)
    add('V1 client ABI, timeout, binary exchange with offsets, fragmented input, graceful close')
    (out/'scope-exited').unlink(missing_ok=True)
    with launch(cmd([c,'scope']),stdin=subprocess.PIPE) as child:
        try:
            wait_until(lambda:(out/'scope-exited').exists());wait_until(restored)
            assert child.poll() is None
            child.stdin.write(b'x');child.stdin.flush();assert child.wait(timeout=4)==0
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=4)
    add('release on last FileStream close while application is alive')
    for attach in (False,True):
        # The child waits in an actual request before receiving SIGKILL.
        script='''import os,time
from pathlib import Path
if __import__('sys').argv[1]=='1':
 w=open('/proc/self/fd/3','wb',buffering=0); r=open('/proc/self/fd/4','rb',buffering=0)
 w.write(bytes(3));assert r.read(3)==bytes(3);w.write(bytes([1,0,16]))
Path('pidfile').write_text(str(os.getpid()));time.sleep(90)'''
        mark=out/'pidfile';mark.unlink(missing_ok=True)
        with launch(cmd([sys.executable,'-c',script,str(int(attach))],timeout='60000')) as child:
            try:
                wait_until(mark.exists);pid=int(mark.read_text());assert not restored();start=time.monotonic()
                os.kill(pid,signal.SIGKILL);assert child.wait(timeout=2)==137
                assert time.monotonic()-start<1.0
            finally:
                if child.poll() is None: child.terminate();child.wait(timeout=4)
        add('child SIGKILL restores device '+('during 60-second read' if attach else 'before handshake'))
    with launch(cmd(['/bin/sleep','30'],fmt='8N2',flow='xonxoff')) as child:
        try:
            wait_until(lambda:termios.tcgetattr(slave)[4]==termios.B115200)
            actual=termios.tcgetattr(slave);assert actual[2]&termios.CSTOPB and actual[0]&termios.IXON and actual[0]&termios.IXOFF
            other=subprocess.run(cmd(['/bin/true']),timeout=2,stdout=subprocess.PIPE)
            assert other.returncode==1
            child.terminate();assert child.wait(timeout=4)==143
        finally:
            if child.poll() is None: child.terminate();child.wait(timeout=4)
    add('exclusive ownership and parent SIGTERM without handshake')
    for sig in (signal.SIGHUP, signal.SIGINT):
        with launch(cmd(['/bin/sleep','30'])) as child:
            try:
                wait_until(lambda:termios.tcgetattr(slave)[4]==termios.B115200)
                # Handshake traffic from the child is optional.
                time.sleep(.05);child.send_signal(sig);assert child.wait(timeout=4)==128+sig
            finally:
                if child.poll() is None:child.terminate();child.wait(timeout=4)
        add('forward original '+sig.name+' and restore before waiting for child')
    for variant in [dict(baud='12001'),dict(fmt='7Q2'),dict(flow='invalid'),dict(timeout='-1')]:
        run_simple(cmd(['/bin/true'],**variant),2,'invalid option '+repr(variant))
    run_simple(cmd(['/bin/true'],fmt='7E1'),1,'unsupported PTY line format rollback')
    run_simple(cmd(['/bin/true']),0,'unattached child exits early')
    run_simple(cmd(['/path/absent/clyth-exe']),126,'exec failure restores tty')
    run_simple(cmd([sys.executable,'-c',"open('/proc/self/fd/3','wb',buffering=0).write(bytes([255,0,0]));__import__('time').sleep(10)"]),1,'malformed handshake rejected')
    print(json.dumps(outcomes,indent=2))
    (out/'qualification.json').write_text(json.dumps({'helperSha256':hashlib.sha256(s.read_bytes()).hexdigest(),'v1ChildSha256':hashlib.sha256(c.read_bytes()).hexdigest(),'cases':outcomes,'hardware':False},indent=2)+'\n')
finally:
    os.close(fd);os.close(slave)
