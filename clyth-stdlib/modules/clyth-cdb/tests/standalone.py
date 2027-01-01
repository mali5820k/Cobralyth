#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check the installed debugger with no source, compiler, other tools or PATH."""
from pathlib import Path
import os, pty, select, shutil, subprocess as sp, sys, termios, time

sdk=Path(sys.argv[1]).resolve(strict=True)
work=Path(sys.argv[2]).absolute()
work.mkdir()
os.chdir(work)
os.environ['TMPDIR']=str(work)
compiler=sdk/'bin/clyth'
shutil.copy2(sdk/'bin/cdb','console')
env={'PATH':'/nonexistent','HOME':str(work),'LANG':'C'}
def run(*args,commands='',bad=False):
    p=sp.run(['./console',*args],input=commands,text=True,capture_output=True,timeout=12,env=env)
    result=p.stdout+p.stderr
    assert bool(p.returncode)==bad,(args,p.returncode,result)
    return result

def expect(text,*items):
    for item in items:
        assert item in text,(item,text)

src=Path('probes.clyth')
src.write_text("""int32 sum(int32 x, int32 y) {
    int32 total = x + y;
    return total;
}
int32 main() {
    int32 x = 4;
    int32 y = 6;
    int32 total = sum(x, y);
    int32 again = sum(x, y);
    while (x < 12) {
        x = x + 1;
    }
    emitNumber(total + again);
    emitByte(10);
    ProcessControl proc = new ProcessControl();
    emitNumber(proc.argumentByte(1, 0));
    emitByte(10);
    return 0;
}
""")
Path('project.json').write_text('{"Entry":"probes.clyth","Build":{"ModuleSemantics":"share-by-default"}}')
sp.run([compiler,'build','--debug','-o','probes'],check=True)
assert not sp.check_output(['readelf','-d','console'],text=True).count('NEEDED')
src.unlink()
for p in Path('.').glob('probes.*json'):p.unlink()
expect(run('run','probes',commands='show probes.clyth:8\nexit\n'),'int32 total = sum(x, y);')
assert not Path("live.cdbt").exists()
result=run('--record','live.cdbt','run','./probes','Z value','--record',commands="""files
show probes.clyth:6-8
search again
breakpoint add startSum probes.clyth:8
breakpoint add probes.clyth:3 if (x == 1)
breakpoint add nope probes.clyth:4
breakpoint rm 2
breakpoint add later probes.clyth:14
breakpoints
variable add x
variable add sum (x + y)
variable add (x + y)
variable add sum x
variable add bad x()
variable --cond_stop add atTen if (x == 10)
start
variables
show 2 + 3 * 4
show (1 + 4) * 2
show 1 / 0
variable rm (x + y)
variable --cond_stop add ready if (total == 10)
resume
resume
resume
resume
resume
resume
resume
""")
print(result)
expect(result,'no executable statement','Breakpoint 3 : later','duplicate variable name','side effects are unavailable',
       'sum   int32   10','(x + y)   int32   10','Removed (x + y)','2 + 3 * 4 = 14','(1 + 4) * 2 = 10',
       'division by zero','20\n90\nProgram exit status 0')
assert result.count('Stopped at condition "atTen"')==1
assert result.count('Stopped at condition "ready"  probes.clyth:3')==2
assert 'Breakpoint 2   probes.clyth:3' not in result
dest=Path('live.cdbt')
before=dest.read_bytes()
assert dest.stat().st_mode & 0o077==0
expect(run('--record','live.cdbt','run','probes',commands='start\n',bad=True),'cannot create recording')
assert dest.read_bytes()==before
expect(run('--record','run','probes',bad=True),'Usage')
expect(run('run','console',bad=True),'no embedded stop map')
expect(run('verify',dest),'valid stops')
Path('broken.cdbt').write_bytes(before[:-3])
expect(run('verify','broken.cdbt',bad=True),'incomplete recording')
Path('probes').unlink()
replay=run('replay',dest,commands='breakpoint add probes.clyth:8\nstart\nresume\nshow x\nstep into\nstack\nstep out\nstep backward\nshow total\nlive\nresume\nexit\n')
print(replay)
expect(replay,'x = 4','Recorded  probes.clyth:3','total = 10','End of recording')
def test(tui):
 master,slave=pty.openpty()
 old=termios.tcgetattr(slave)
 p=sp.Popen(['./console',*(['--tui'] if tui else []),'replay','live.cdbt'],stdin=slave,stdout=slave,stderr=slave)
 capture=bytearray()
 def waitfor(s):
    start=len(capture)
    until=time.monotonic()+3
    while s not in capture[start:]:
        if time.monotonic()>until: raise AssertionError((s,bytes(capture[-280:])))
        if select.select([master],[],[],0.1)[0]:capture.extend(os.read(master,8192))
 def send(s):os.write(master,s)
 try:
    waitfor(b'cdb> ')
    if not tui:
        send(b'breakpoint add pro\t')
        waitfor(b'cdb> breakpoint add probes.clyth:')
        send(b'\t')
        waitfor(b'int32 x = 4;')
        send(b'8\r')
        waitfor(b'Breakpoint 1 at probes.clyth:8')
        send(b'start\r')
        waitfor(b'probes.clyth:6')
        send(b'resume\r')
        waitfor(b'probes.clyth:8')
        send(b'variable add sum (x + y)\rvariables\r')
        waitfor(b'sum   int32   10')
        send(b'exit\r')
    else:
        send(b'start\r')
        waitfor(b'PAUSED')
        send(b's')
        waitfor(b'probes.clyth:7')
        send(b'q')
    assert p.wait(timeout=3)==0 and termios.tcgetattr(slave)==old
    print('passed',tui)
 finally:
    if p.poll() is None:p.kill()
    os.close(master);os.close(slave)
test(False);test(True)

# At a worker stop, selecting main must leave the worker and timeline alone.
# Scheduling permits main to have reached the launch or the join.
workshop=sdk/'share/clyth/examples/cdb-workshop/native.clyth'
shutil.copyfile(workshop,'native.clyth')
sp.run([compiler,'build','--debug','native.clyth','-o','invoice'],check=True)
Path('native.clyth').unlink()
for file in Path('.').glob('invoice.*json'):file.unlink()
cmd="""threads
breakpoint add price native.clyth:6
breakpoint add joined native.clyth:21
start
threads
thread switch main
stack
show units
locals
thread switch 99
show unitPrice
thread switch 2
stack
show subtotal
thread switch main
thread switch current
show subtotal
resume
threads
show due
thread switch 2
"""
for record in [False,True]:
    flags=['--record','workers.cdbt'] if record else []
    extra='goto 1\nthreads\nthread switch 2\nlive\n' if record else ''
    out=run(*flags,'run','./invoice',commands=cmd+extra+'resume\n')
    print(out)
    expect(out,'No thread observations yet','Thread 1 (main)  last observed','Thread 2  paused  lineTotal',
           'Last observed  native.clyth:', 'units = 3','no observation for that thread','unitPrice = 275',
           'lineTotal\n    quote','subtotal = 825','main  Thread 1','due = 950',
           'no observation for that thread at this stop','Program exit status 0')
    assert out.count('subtotal = 825')==2
    assert 'Thread 2  paused' not in out.split('Breakpoint 2 joined')[-1]
    if record:assert out.count('no observation for that thread at this stop')==2
out=run('run','invoice',commands='breakpoint add native.clyth:6\nstart\nthread switch main\nstep\nthreads\nresume\n')
assert 'main  Thread 1' in out.split('Stopped  native.clyth:')[-1] and 'Program exit status 0' in out,out
Path('invoice').unlink()
out=run('replay','workers.cdbt',commands='breakpoint add native.clyth:6\nstart\nresume\nthreads\nthread switch main\nshow units\nthread switch current\nshow subtotal\nresume\ngoto 1\nthread switch 2\nexit\n')
expect(out,'Thread 2  recorded','units = 3','subtotal = 825','no observation for that thread at this stop')
print('Thread selection passed live, recorded, on replay and before worker creation')
def panes():
    master,slave=pty.openpty()
    old=termios.tcgetattr(slave)
    p=sp.Popen(['./console','--tui','replay','workers.cdbt'],stdin=slave,stdout=slave,stderr=slave)
    def check(keys,needle):
        if keys:os.write(master,keys)
        data=bytearray()
        until=time.monotonic()+4
        while needle not in data:
            if time.monotonic()>until:raise AssertionError((needle,bytes(data[-500:])))
            if select.select([master],[],[],.1)[0]:data.extend(os.read(master,32768))
    try:
        check(b'',b'cdb> ')
        check(b'breakpoint add native.clyth:6\r',b'Breakpoint 1 at')
        check(b'start\r',b'PAUSED')
        check(b'c',b'native.clyth:6 ')
        check(b'\x1b[35;120R',b'INSPECT')
        check(b'3',b'Thread 1 (main)')
        check(b'\r',b'unitPrice = 275')
        check(b'2',b'Frame 1   main')
        check(b'3',b'Thread 2')
        check(b'\x1b[B\r',b'subtotal = 825')
        check(b'3\r',b'LAST OBSERVED')
        check(b's',b'Thread 1 ')
        os.write(master,b'q')
        assert p.wait(timeout=4)==0 and termios.tcgetattr(slave)==old
        print('TUI selected main, inspected stack and locals, switched back and stepped main')
    finally:
        if p.poll() is None:p.kill()
        os.close(master);os.close(slave)
panes()

# Embedded source boundaries and scalar field locations survive relocation.
project=Path("project")
project.mkdir()
(project/"sources.txt").write_text("tax.clyth\nmain.clyth\n")
(project/"tax.clyth").write_text("""struct Bill {
    int32 units;
    int32 price;
}
int32 total(int32 units, int32 price) {
    int32 cents = units * price;
    return cents;
}
""")
(project/"main.clyth").write_text("""int32 main() {
    Bill item = new Bill();
    item.units = 4;
    item.price = 7;
    int32 due = total(item.units, item.price);
    emitNumber(due);
    return 0;
}
""")
sp.run([compiler,"build",project,"--debug","-o","bills"],check=True)
project.rename("removed-sources")
commands="""files
show main.clyth:4-6
show tax.clyth:9
breakpoint add check main.clyth:5
breakpoint add cost tax.clyth:7
start
show item
show item.price
show item.units * item.price
resume
locals
stack
resume
exit
"""
for flags in [("--record","bills.rec","run","./bills"),("replay","bills.rec")]:
    result=run(*flags,commands=commands.replace("start\n","start\nresume\n") if flags[0]=="replay" else commands)
    expect(result,"tax.clyth  8 lines","main.clyth  8 lines","outside source file",
           "item.units = 4","item.price = 7","item.units * item.price = 28",
           "tax.clyth:7","cents   int32   28","Program exit status 0")
    print(result)
expect(run("verify","bills.rec"),"valid stops")
Path("method.clyth").write_text("""struct Wallet {
    int32 credits;
    int32 add(int32 n) {
        int32 total = this.credits + n;
        this.credits = total;
        return total;
    }
    void reset(int32 initial) {
        this.credits = initial;
    }
}
int32 main() {
    Wallet wallet = new Wallet();
    wallet.reset(2);
    int32 result = wallet.add(5);
    return result - 7;
}
""")
sp.run([compiler,"build","--debug","--no-source","method.clyth","-o","method"],check=True)
result=run("run","./method",commands="breakpoint add Wallet.reset\nbreakpoint add method.clyth:6\nstart\nlocals\nresume\nlocals\nresume\n")
assert "k.status." not in result,result
expect(result,"Wallet.reset","initial   int32   2","Wallet.add","<source omitted>","total   int32   7","Program exit status 0")
print("Project source coordinates, field expressions, replay and method stops passed")

Path("value.clyth").write_text("""struct Child { int32 code; int16 price; }
struct Parent { Child inner; int32 n; }
int32 main() {
    Parent p = new Parent();
    p.inner = new Child();
    p.inner.code = 9;
    p.n = 4;
    Vector<int32> nums = [-1,2,3];
    nums.push(4);
    nums.clear();
    return 0;
}
""")
sp.run([compiler,"build","--debug","value.clyth","-o","value"],check=True)
cmd="""breakpoint add value.clyth:9
breakpoint add value.clyth:10
breakpoint add value.clyth:11
start
show p.inner.code
show nums
show nums[0] + p.inner.code
resume
show nums
resume
show nums
resume
"""
for flags in [("--record","values.cdbt","run","./value"), ("replay","values.cdbt")]:
    # Playback starts at event 1. Resume to reach the first breakpoint.
    script=cmd if flags[0]=="--record" else cmd.replace("start\n","start\nresume\n")
    result=run(*flags,commands=script)
    print(result)
    expect(result,"p.inner.code = 9","nums.size = 3","nums[0] = -1","nums[0] + p.inner.code = 8","nums.size = 4","nums[3] = 4","nums.size = 0")
    assert "nums[" not in result.split("nums.size = 0")[-1],result
    assert "nums[3] =" not in result.split("nums.size = 4")[0],result
    if flags[0]=="--record":
        expect(result,"Program exit status 0")
        Path("value").unlink()

# Full-width scalar values and two-digit vector indexes must survive recording.
Path("wide.clyth").write_text("""int32 main() {
    int64 total = -5000000000;
    uint32 tick = cast<uint32>(4294967295);
    uint64 sample = cast<uint64>(total);
    int64 floor = -9223372036854775807 - 1;
    uint64 top = cast<uint64>(-1);
    Vector<int32> values = [1,2,3,4,5,6,7,8,9,10,11,12];
    values.push(13);
    values.clear();
    return 0;
}
""")
sp.run([compiler,"build","--debug","wide.clyth","-o","wide"],check=True)
cmd="""breakpoint add wide.clyth:8
breakpoint add wide.clyth:9
breakpoint add wide.clyth:10
start
locals
show total
show tick
show sample
show floor
show top
show top + 1
show top - 1
show top / 3
show floor / -1
show floor / 2
show floor % 3
show -9223372036854775808
show top > floor
show top == 18446744073709551615
show total * 2
show total * total
show tick + 1
show top * 0
show false && (1 / 0)
show values[10] + values[11]
variable add end values[12]
resume
variables
resume
variables
resume
"""
for flags in [("--record","wide.cdbt","run","./wide"), ("replay","wide.cdbt")]:
    script=cmd if flags[0]=="--record" else cmd.replace("start\n","start\nresume\n")
    result=run(*flags,commands=script)
    print(result)
    expect(result,"total = -5000000000","sample = 18446744068709551616","tick = 4294967295",
           "floor = -9223372036854775808","top = 18446744073709551615",
           "top - 1 = 18446744073709551614","top / 3 = 6148914691236517205",
           "floor / -1 = <division by zero or overflow>","floor / 2 = -4611686018427387904",
           "floor % 3 = -2","-9223372036854775808 = -9223372036854775808",
           "top > floor = true","top == 18446744073709551615 = true",
           "total * 2 = -10000000000","total * total = <division by zero or overflow>",
           "tick + 1 = 4294967296","top * 0 = 0","false && (1 / 0) = false",
           "top + 1 = <division by zero or overflow>","values[10] + values[11] = 23",
           "end   int32   13","end   <unavailable at this stop>")
    if flags[0]=="--record":
        expect(result,"Program exit status 0")
        Path("wide").unlink()

Path("worker.clyth").write_text("""clythroutine scale(view<Vector<int32>> data) -> void {
    data[0] = data[0] * 2;
}
int32 bonus(int32 n) {
    return n+1;
}
int32 main() {
    Vector<int32> scores = [20];
    Routine<void> task = run scale(scores);
    int32 add = bonus(1);
    task.join();
    int32 result = scores[0] + add;
    return result-42;
}
""")
sp.run([compiler,"build","--debug","worker.clyth","-o","worker"],check=True)
result=run("run","./worker",commands="breakpoint add worker.clyth:10\nbreakpoint add worker.clyth:12\nstart\nlocals\nresume\nlocals\nresume\n")
print(result)
expect(result,"Breakpoint 1  worker.clyth:10","Breakpoint 2  worker.clyth:12","scores[0]   int32   40","Program exit status 0")
assert "scores[" not in result.split("Breakpoint 2  worker.clyth:12")[0],result
print("Nested fields, bounded vector inspection, replay and worker loan stops passed")
