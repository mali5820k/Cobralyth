# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""A worker may call checked imports, but never arbitrary external bodies."""
from pathlib import Path
import hashlib
import subprocess as sp
import sys

cli=Path(sys.argv[1]).resolve()
work=Path(sys.argv[2]).resolve()
work.mkdir(parents=True,exist_ok=True)

def build(name,src,imports=(),library=False,error=None):
    path=work/(name+'.clyth')
    path.write_text(src)
    out=work/(name+'.cmod' if library else name)
    cmd=[cli,'build-module' if library else 'build',path,'--no-packages','-o',out]
    if library:
        cmd+=['--name',name]
    for dep in imports:
        cmd+=['--module',dep+'='+str(work/(dep+'.cmod'))]
    proc=sp.run(cmd,cwd=work,stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
    if error:
        assert proc.returncode and error in proc.stdout, (name,error,proc.stdout)
    else:
        assert proc.returncode==0,(name,proc.stdout)
        if not library:
            sp.run([out],check=True,cwd=work,timeout=10)

provider="""
readonly array<int32> ports=[7,9];
readonly array<string> labels=["first","second"];
int32 mutableState=3;
int32 touch() { return mutableState; }
int32 clockAndPoll() {
    TcpSocket socket=new TcpSocket();
    PosixPoller poll=new PosixPoller();
    if (socket.open() || poll.open()!=0 || monotonicNanos()==0) { return 1; }
    if (labels[0]!="first" || ports.size()!=2) { return 2; }
    return ports[1];
}
"""
build('clocklib',provider,library=True)
forward="""import clocklib
int32 relay() { return clockAndPoll(); }
int32 indirect() { return touch(); }
"""
build('relaylib',forward,('clocklib',),True)
client="""import relaylib
clythroutine worker() -> int32 { return relay(); }
int32 main() {
    Routine<int32> one=run worker();
    Routine<int32> two=run worker();
    int32 left=one.join();
    int32 right=two.join();
    return left+right-18;
}
"""
for mode in ('copy','share'):
    program='module-semantics: '+mode+'-by-default\n'+client
    build(mode,program,('clocklib','relaylib'))
    build(mode+'global',program.replace('return relay();','return indirect();'),('clocklib','relaylib'),error='CLY2202')
    for i,action in enumerate(('ports[0]=1;', 'view<array<int32>> alias=ports;', 'labels[0]="new";')):
        build(mode+str(i),'module-semantics: '+mode+'-by-default\nimport clocklib\nint32 main() { '+action+' return 0; }',('clocklib',),error='readonly table')
build('claim','int32 f() __kite_worker_safe { return 0; }',library=True,error='worker effects are generated')
build('localbad','int32 state=0; clythroutine task() -> int32 { state=1; return 0; } int32 main() { return 0; }',error='CLY2202')
build('signals','clythroutine task() -> int32 { ProcessControl p=new ProcessControl(); return p.watchTermination(); } int32 main() { return 0; }',error='CLY2202')
build('clocklib',provider.replace('return ports[1];','return mutableState;'),library=True)
build('relaylib',forward,('clocklib',),True)
build('changed',client,('clocklib','relaylib'),error='CLY2202')
print('Worker-local socket, poller, clock and indexed table reads passed across two imports. Unsafe effects rejected.')

# A helper can only lend a caller's vector while it controls completion.
# Check both imported worker launch and a synchronous imported launcher.
code = {}
styles = {
    'implicit': 'Vector<int32> alias = first;',
    'short': 'Vector<int32> alias = view first;',
    'full': 'view<Vector<int32>> alias = first;',
}
cases = {
    'separate': ("""Routine<void> t=run update(alias);
    int32 n=adjust(second,3); t.join();
    if(n!=12 || second[0]!=12){return 1;} return first[0]-11;""", None),
    'busy': ("""Routine<void> t=run update(alias);
    int32 n=adjust(first,3); t.join(); return n;""", 'CLY2201'),
    'hidden': ("""Routine<void> t=run update(alias);
    int32 n=indirectRead(); t.join(); return n;""", 'CLY2202'),
    'relay': ('if(complete(alias)!=11){return 1;} return first[0]-11;', None),
    'overlap': ('Routine<void> t=run update(alias); return complete(first);', 'CLY2201'),
    'drop': ('Routine<void> t=run update(alias); first=null; t.join(); return 0;', 'CLY2201'),
    'scope': ("""if(first[0]==3){
        Routine<void> t=run update(alias); Vector<int32> alt=[4]; alt[0]=1;
    } return first[0]-11;""", None),
    'siblings': ("""Routine<void> t=run update(alias); Routine<void> u=run update(second);
    t.join(); first[0]=20; u.join();
    if(first[0]!=20){return 1;} return second[0]-17;""", None),
}
for library_mode in ('copy','share'):
    build('workerlib', 'module-semantics: '+library_mode+'-by-default\n'+"""
int32 state=0;
int32 touchState(){return state;}
int32 indirectRead(){return touchState();}
int32 adjust(view<Vector<int32>> v,int32 n){v[0]=v[0]+n; return v[0];}
clythroutine update(view<Vector<int32>> a) -> void { a[0]=a[0]+8; }
int32 complete(view<Vector<int32>> v) {
    Routine<void> t=run update(v);
    t.join();
    return v[0];
}
""", library=True)
    for style, binding in styles.items():
        mode = 'share' if style == 'implicit' else 'copy'
        for label, (body, error) in cases.items():
            name = f'{label}-{library_mode}-{style}'
            source = f"""module-semantics: {mode}-by-default
import workerlib
int32 main() {{
    Vector<int32> first=[3]; Vector<int32> second=[9];
    {binding}
    {body}
}}
"""
            build(name,source,('workerlib',),error=error)
            if error is None:
                native=sp.check_output(['objcopy','-O','binary','--only-section=.text',work/name,'/dev/stdout'])
                digest=hashlib.sha256(native).hexdigest()
                assert code.setdefault(label,digest)==digest, name
print(f'{len(cases)*len(styles)*2} mixed-module worker decisions passed, including synchronous reborrows, helper calls and independent joins.')
