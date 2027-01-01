#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check implicit parameter and return borrows against explicit signatures."""
from pathlib import Path
import subprocess as sp
import sys

cc, out = (Path(x).resolve() for x in sys.argv[1:])
out.mkdir(parents=True)
steps = []
def run(*args, reject=None):
    p = sp.run(args, cwd=out, text=True, capture_output=True)
    steps.append(' '.join(map(str,args)) + '\n' + p.stderr + p.stdout)
    (out/'checks.log').write_text('\n'.join(steps))
    if reject:
        assert p.returncode == 1 and reject in p.stderr, (args, reject, p.stderr)
    else:
        assert not p.returncode, (args, p.stderr)
    return p.stdout

vec='Vector<int32>'
share='module-semantics: share-by-default\n'
copy='module-semantics: copy-by-default\n'
api=out/'scores.clyth'
module=(cc,'build-module',api,'--name','scores','-o','scores.cmod')
use=('--module','scores=scores.cmod')
relay=out/'relay.clyth'
dep=(cc,'build-module',relay,*use,'--name','relay','-o','relay.cmod')
both=(*use,'--module','relay=relay.cmod')
def app(src, args=(), error=None, name='client'):
    (out/'main.clyth').write_text(src+'\n')
    run(cc,'build','main.clyth',*args,'-o',name,reject=error)
    if not error:
        run(out/name)
def borrow(t,explicit):
    return 'view<'+t+'>' if explicit else t
def library(explicit,mode):
    v=borrow(vec,explicit)
    return mode+f"""
struct Entry {{ int32 score; }}
struct Team {{ Vector<int32> points; }}
{v} edit({v} xs) {{ xs.push(7); return xs; }}
{v} pointsOf({borrow('Team',explicit)} team) {{ return team.points; }}
{borrow('Entry',explicit)} head({borrow('Vector<Entry>',explicit)} rows) {{ return rows[0]; }}
{v} choose({v} left,{v} right,bool flag) {{
    {v} picked=left; if (flag) {{ picked=right; }} return picked;
}}
{vec} snapshot({v} xs) {{ return xs.deepCopy(); }}
{vec} fresh({v} xs) {{ {vec} result=[5]; result[0]=xs[0]+1; return result; }}
"""
for explicit,mode in [(False,share),(True,share),(True,copy)]:
    api.write_text(library(explicit,mode))
    run(*module)
    interface=run('ar','p','scores.cmod','interface.clyth')
    assert 'return xs;' not in interface and '0.points;' in interface
    assert ('__kite_returns borrowed' in interface)==(not explicit)
    relay.write_text(share+'import scores\nVector<int32> forward(Vector<int32> xs) { return edit(xs); }\n')
    run(*dep)
    api.unlink()
    relay.unlink()
    for caller,spelling in [(share,'T x='),(copy,'T x=view '),(copy,'view<T> x=')]:
        start=caller+'import scores\nimport relay\nint32 main(){'
        v=spelling.replace('T',vec)
        base=start+vec+' xs=new Vector<int32>(); '+v+'forward(xs); '
        app(base+'x[0]=9; Vector<int32> s=snapshot(xs); Vector<int32> n=fresh(xs); xs=null; return s[0]+n[0]-19;}',both)
        app(base+'xs=null; return x[0]-7;}',both,None if caller==share else 'CLY2101')
        base=start+'Team team=new Team(); team.points.push(5); '+v+'pointsOf(team); '
        app(base+'x[0]=22; return team.points[0]-22;}',both)
        app(base+'team=null; return x[0];}',both,'CLY2101')
        base=start+'Vector<Entry> rows=new Vector<Entry>(); rows.push(new Entry()); '+spelling.replace('T','Entry')+'head(rows); '
        app(base+'x.score=31; return rows[0].score-31;}',both)
        app(base+'rows.clear(); return x.score;}',both,'CLY2101')
        base=start+vec+' a=[1]; '+vec+' b=[2]; '+v+'choose(a,b,true); '
        app(base+'x[0]=42; if(a[0]!=1){return 1;} return b[0]-42;}',both)
        app(base+'b=null; return x[0];}',both,'CLY2101')
# Explicit and implicit contracts must generate the same text.
for name,mode,v in [('auto',share,vec),('explicit',share,'view<'+vec+'>'),('copy',copy,'view<'+vec+'>')]:
    program=mode+f'{v} adjust({v} xs){{xs[0]=42;return xs;}}\nint32 main(){{{vec} a=[2]; {v} b=adjust(a); b[0]=b[0]+1; return a[0]-43;}}'
    app(program,name=name)
    run('objcopy','--only-section=.text','-O','binary',name,name+'.text')
assert len({(out/(n+'.text')).read_bytes() for n in ('auto','explicit','copy')})==1
app(share+'''struct Wallet {
    Vector<int32> rows;
    Vector<int32> getRows() { return this.rows; }
    Vector<int32> copyRows() { return this.rows.deepCopy(); }
    void forward(Vector<int32> target) { target.push(6); }
}
int32 main(){
    Wallet w=new Wallet(); w.rows.push(5);
    Vector<int32> original=w.getRows();
    Vector<int32> independent=w.copyRows();
    original[0]=8; w.forward(independent);
    if(w.rows[0]!=8 || independent[0]!=5){return 1;}
    return independent[1]-6;
}''')
app(copy+'Vector<int32> bad(view<Vector<int32>> x){return x;} int32 main(){return 0;}',error='CLY1101')
app(copy+'int32 f(Vector<int32> xs){return xs[0];} int32 main(){return 0;}',error='use view<T>')
app(copy+'int32 main(){Vector<int32> a=[2];Vector<int32> b=a;b[0]=9;return a[0]-2;}')
app(share+'Vector<int32> bad(Vector<Vector<int32>> xs){Vector<Vector<int32>> rows=new Vector<Vector<int32>>(); rows.push(new Vector<int32>());return rows[0];} int32 main(){return 0;}',error='outlives local backing')
app(share+'Vector<int32> bad(Vector<int32> x, bool f){if(f){return x;} Vector<int32> y=[9];return y;} int32 main(){return 0;}',error='outlives local backing')
api.write_text(share+'Vector<int32> edit(Vector<int32> xs){return xs;}')
run(*module)
relay.write_text(share+'import scores\nVector<int32> forward(Vector<int32> xs){return edit(xs);}')
run(*dep)
api.write_text(share+'Vector<int32> edit(Vector<int32> xs){return xs.deepCopy();}')
run(*module)
test=share+'import scores\nimport relay\nint32 main(){Vector<int32> a=[8];Vector<int32> b=forward(a);a=null;return b[0]-8;}'
app(test,both,'Missing or mismatched dependency')
run(*dep)
app(test,both)
print(len(steps),'signature checks passed, including mixed modules, invalidation, rebuild and identical native text.')
