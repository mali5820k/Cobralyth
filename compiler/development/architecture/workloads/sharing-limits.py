#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compile equivalent local borrows in both modes. Never run a forbidden case."""
import concurrent.futures, hashlib, json, pathlib, re, shutil, subprocess, sys, tempfile
Path = pathlib.Path
stored = sys.argv[3:] == ["--stored-inputs"]
four_inputs = sys.argv[3:] == ["--four-inputs"]
wide = sys.argv[3:] == ["--wide-inputs"]
combined = sys.argv[3:] == ["--combined-inputs"]
if len(sys.argv)!=3 and not (four_inputs or wide or combined or stored):
    raise SystemExit("usage: sharing-limits.py COMPILER OUT [--four-inputs|--wide-inputs|--combined-inputs|--stored-inputs]")
compiler, out = (Path(v).resolve() for v in sys.argv[1:3])
out.mkdir(parents=True, exist_ok=True)
cases = {}
def case(name, program, expected="run"):
    if name in cases: raise ValueError("duplicate scenario "+name)
    cases[name]=(program,expected)

pre = """struct Box { int32 n; }
exception Oops { Before, After }
"""
def program(body, prefix=""):
    return pre+prefix+"\nint32 main() {\n"+body+"\n}\n"
base = """    Box box = new Box();
    box.n = 7;
    ALIAS Box other = box;
"""
case("write", program(base+"    other.n=42; return box.n-42;"))
case("replace",program(base+"    box=new Box(); box.n=5; return other.n*10+box.n-75;"),"unsafe")
case("copy-unavailable",program(base+"    Box saved=other.deepCopy(); return saved.n;"),"CLY1401")
case("snapshot",program(base+"    Box saved=other.deepCopy(); other.n=42; return saved.n+box.n-49;").replace(
    "struct Box { int32 n; }", """struct Box : Protocols(Copyable<Box>) {
    int32 n;
    Box deepCopy() { Box fresh=new Box(); fresh.n=this.n; return fresh; }
}"""))
case("return-local",program("    return 0;", "view<Box> bad() {\n"+base+"    return other;\n}"),"unsafe")
case("transfer",program(base+"    Box next=box.transfer(); other.n=10; return next.n-10;"))
case("transfer-replaced",program(base+"    Box next=box.transfer(); next=new Box(); next.n=5; return other.n*10+next.n-75;"),"unsafe")
select = """int32 selectBox(bool flag) {
    Box a=new Box(); a.n=7;
    Box b=new Box(); b.n=35;
    ALIAS Box current = a;
    if (flag) { current=b; }
    CHANGE
    return current.n;
}
"""
for key,change,safe in [
    ("selected", "if (flag) { a=new Box(); } else { b=new Box(); }",True),
    ("selected-bad","if (flag) { b=new Box(); }",False),
    ("selected-joined","if (flag) { current=b; a=new Box(); } else { current=a; b=new Box(); }",True),
    ("selected-joined-stale","if (flag) { current=b; b=new Box(); } else { current=a; b=new Box(); }",False),
    ("selected-joined-stale-else","if (flag) { current=b; a=new Box(); } else { current=a; a=new Box(); }",False),
    ("selected-joined-stale-later","if (flag) { current=b; a=new Box(); } else { current=a; b=new Box(); } a=new Box();",False),
    ("selected-joined-swap","if (flag) { current=a; b=new Box(); } else { current=b; a=new Box(); }",True),
    ("mutated-snapshot","bool same=flag; same=!same; if (same) { a=new Box(); } else { b=new Box(); }",False),
    ("changed-original","bool same=flag; flag=!flag; if (flag) { a=new Box(); } else { b=new Box(); }",False),
    ("inverse-flag","bool same=flag; if (!same) { a=new Box(); } else { b=new Box(); }",False),
    ("negated-flag","bool same=flag; if (!same) { b=new Box(); } else { a=new Box(); }",True),
    ("equivalent-flag","bool same=flag; if (same) { a=new Box(); } else { b=new Box(); }",True)]:
    case(key,program("    return selectBox(false)+selectBox(true)-42;",select.replace("CHANGE",change)),"run" if safe else "unsafe")
# The sum alone would also pass if the two selected objects were swapped.
retained_choices = {"selected-bad", "selected-joined-stale", "selected-joined-stale-else",
                    "selected-joined-stale-later", "mutated-snapshot", "changed-original", "inverse-flag"}
for label in ("selected","equivalent-flag","negated-flag","selected-joined","selected-joined-swap", *sorted(retained_choices)):
    src,expected=cases[label]
    left,right=(35,7) if label.endswith("-swap") else (7,35)
    cases[label]=(src.replace("return selectBox(false)+selectBox(true)-42;",
        f"if(selectBox(false)!={left}){{return 1;}} if(selectBox(true)!={right}){{return 2;}} return 0;"),expected)
tracked=select.replace("CHANGE","if(flag){current=b; a=new Box();}else{current=a; b=new Box();}")
case("selected-cleanup",program("""
    if(selectBox(false)!=7 || drops!=3){return 1;}
    if(selectBox(true)!=35 || drops!=6){return 2;} return 0;""",tracked).replace(
    "struct Box { int32 n; }","int32 drops=0; struct Box { int32 n; void on_free(){drops=drops+1;} }"))
rows="""    Vector<Box> rows=new Vector<Box>();
    rows.push(new Box()); rows[0].n=42;
    ALIAS Box row = rows[0];
"""
for key,stmt,expected in [
    ("preserved","rows[0].n=42;","run"),
    ("append","rows.push(new Box());","run"),
    ("cleared","rows.clear();","unsafe"),
    ("replaced","rows[0]=new Box();","unsafe"),
    ("unrelated","Vector<Box> other=new Vector<Box>(); other.push(new Box()); other.clear();","run")]:
    case(key,program(rows+"    "+stmt+"\n    return row.n-42;"),expected)
guard="""int32 drops=0;
struct Guard { void on_free(){ drops=drops+1; } }
"""
for key,late,catch,expected in [
    ("typed","After","Oops.Before","run"),
    ("same","Before","Oops.Before","unsafe"),
    ("wide","After","Oops","unsafe")]:
    body=guard+"int32 process(bool stop){\n"+rows+"""
    try {
        Guard active=new Guard();
        if (stop) { raise Oops.Before("before"); }
        rows.clear();
        raise Oops.LATE("after");
    }
    catch (CATCH e) {
        if (e.message!="") { return row.n; }
        return 0;
    }
    REST
}
""".replace("LATE",late).replace("CATCH",catch).replace("REST",'catch (Oops.After e) { return 0; }' if key=="typed" else "")
    case("throw-"+key,program("    int32 x=process(true); int32 y=process(false);\n    if(drops!=2){return 1;} return x+y-42;",body),expected)
worker="""clythroutine change(view<Vector<int32>> batch) -> void {
    batch[0]=42;
}
"""
loan="""    Vector<int32> values=[7];
    ALIAS Vector<int32> other = values;
    Routine<void> task=run change(other);
"""
for key,statement,expect in [
    ("join","task.join(); return values[0]-42;","run"),
    ("read","int32 n=values[0]; task.join(); return n;","unsafe"),
    ("alias-write","other[0]=9; task.join(); return 0;","unsafe"),
    ("clear","values.clear(); task.join(); return 0;","unsafe"),
    ("second","Routine<void> t=run change(values); t.join(); task.join(); return 0;","unsafe"),
    ("independent","Vector<int32> rest=[3]; rest[0]=9; task.join(); return other[0]+rest[0]-51;","run")]:
    case("worker-"+key,program(loan+"    "+statement,worker),expect)
case("worker-error",program(loan+"""    try { task.join(); }
    catch (Oops.After e) { return values[0]-42; }
    return 1;""",worker.replace("batch[0]=42;",'batch[0]=42; raise Oops.After("done");')))
case("worker-global",program("    Routine<int32> t=run increment(); return t.join();",
    "int32 count=0;\nclythroutine increment() -> int32 { count=count+1; return count; }"),"unsafe")
case("worker-external",program("    Vector<int32> mine=[4]; return launch(mine);",worker+"""
int32 launch(view<Vector<int32>> values) {
    ALIAS Vector<int32> other = values;
    Routine<void> t=run change(other); t.join(); return values[0]-42;
}"""))
case("worker-parent",program("    Vector<int32> mine=[4]; ALIAS Vector<int32> other = mine;\n    Routine<void> t=run change(other); t.join(); return mine[0]-42;",worker))
# An ordinary worker parameter owns its input in either mode. Compare
# both results so an omitted store cannot make the private-copy test pass.
for label,kind,oracle in [("private","Vector<int32>",7),("borrow","view<Vector<int32>>",42)]:
    inspect=worker.replace("view<Vector<int32>>",kind).replace("-> void","-> int32").replace("batch[0]=42;","batch[0]=42; return batch[0];")
    case("worker-"+label,program(loan.replace("Routine<void>","Routine<int32>")+f"""
    int32 seen=task.join();
    if (seen!=42) {{ return 2; }}
    return values[0]-{oracle};""",inspect))
case("worker-try-launch",program(loan.replace("Routine<void>", "try { Routine<void>")+"""
        task.join(); }
    catch (Oops.After e) { return values[0]-42; }
    return 1;""",worker.replace("batch[0]=42;",'batch[0]=42; raise Oops.After("done");')))
case("worker-scalar",program(loan.replace("Routine<void>", "int32 n=6; Routine<void>")+"""
    n=n+1; task.join(); return n+values[0]-49;""",worker))
case("changed-flag",program("    if(selectBox(false)!=7 || selectBox(true)!=35){return 1;}return 0;",select.replace("CHANGE",
    "bool changed=!flag; if(changed){ a=new Box(); } else { b=new Box(); }")),"unsafe")
case("branch-rebind",program("    return selectBox(true)+selectBox(false)-42;",select.replace(
    "if (flag) { current=b; }", "").replace("CHANGE",
    "if (flag) { current=b; a=new Box(); } else { current=a; b=new Box(); }")))
case("handler-local",program(rows+"""
    try { raise Oops.Before("before"); }
    catch (Oops.Before e) {
        ALIAS Box copy = row;
        copy.n=43;
        return rows[0].n-43;
    }"""))
case("handler-stale",program(rows+"""
    try { rows.clear(); raise Oops.After("after"); }
    catch (Oops.After e) {
        ALIAS Box copy = row;
        return copy.n;
    }"""),"unsafe")
case("sync-param",program("    Vector<int32> mine=[4]; ALIAS Vector<int32> alias = mine;\n    transform(alias); return mine[0]-42;", "void transform(PARAM a) { a[0]=42; }"))
case("plain-copy",program("    Vector<int32> a=[3]; Vector<int32> b=a; b[0]=9; return a[0]-ORACLE;"))
case("explicit-copy",program("    Vector<int32> a=[3]; Vector<int32> b=a.deepCopy(); b[0]=9; return a[0]-3;"))
# A copy of a wrapper has its own lifetime but still holds the same borrow.
wrapper="""struct Ticket : Protocols(Copyable<Ticket>) {
    view<Box> entry;
    constructor(view<Box> item) { this.entry=item; }
    Ticket deepCopy() { return new Ticket(this.entry); }
}
"""
tickets=rows+"""
    Ticket original=new Ticket(row);
    Ticket saved=original.deepCopy();
    original=null;
"""
case("ticket-live",program(tickets+"    saved.entry.n=9; return rows[0].n-9;",wrapper))
case("ticket-clear",program(tickets+"    rows.clear(); return saved.entry.n;",wrapper),"unsafe")
case("ticket-escape",program("    return 0;",wrapper+"Ticket exportTicket(){\n"+tickets+"    return saved.transfer();\n}"),"unsafe")
case("ticket-catch",program(tickets+"""
    try { raise Oops.Before("early"); }
    catch (Oops.Before e){ saved.entry.n=11; return row.n-11; }""",wrapper))
case("ticket-stale-catch",program(tickets+"""
    try { rows.clear(); raise Oops.After("late"); }
    catch (Oops.After e){ return saved.entry.n; }""",wrapper),"unsafe")
case("two-loans",program(loan.replace("Routine<void>", "Vector<int32> second=[1]; Routine<void>")+"""
    Routine<void> sibling=run change(second);
    sibling.join(); task.join(); return values[0]+second[0]-84;""",worker))
# Both launch orders must prove the same owners, including when join
# throws before the sibling can be joined explicitly.
for order in ("alias-first","alias-last"):
    launches=["Routine<void> failing=run fail(other);","Routine<void> sibling=run change(second);"]
    if order=="alias-last": launches.reverse()
    case("worker-"+order,program(loan.split("Routine<void>")[0]+"""
    Vector<int32> second=[1];
    try {
        Guard guard=new Guard();
        START
        failing.join(); sibling.join();
    }
    catch (Oops.After e) {
        if(drops!=1){return 1;}
        if(values[0]!=11){return 2;}
        if(second[0]!=42){return 3;}
        return 0;
    }
    return 4;""".replace("START"," ".join(launches)),worker+guard+"""
clythroutine fail(view<Vector<int32>> batch) -> void {
    batch[0]=11; raise Oops.After("after");
}
"""))
case("worker-second-alias",program(loan+"""
    Routine<void> sibling=run change(other);
    sibling.join(); task.join(); return 0;""",worker),"unsafe")
case("worker-scope",program(loan.replace("Routine<void>", "if(values[0]==7){ Routine<void>")+"""
    }
    return other[0]-42;""",worker))
case("worker-replace",program(loan+"    values=[1]; task.join(); return 0;",worker),"unsafe")
case("worker-overlap-hidden",program(loan+"    int32 n=peek(other); task.join(); return n;",worker+
    "int32 peek(view<Vector<int32>> data){return data[0];}"),"unsafe")
case("worker-preallocated",program(loan.replace("Routine<void>", "Vector<int32> rest=[3]; Routine<void>")+"""
    rest[0]=9; task.join(); return other[0]+rest[0]-51;""",worker))
case("worker-snapshot",program(loan.replace("Routine<void>", "Vector<int32> saved=values.deepCopy(); Routine<void>")+"""
    task.join(); return saved[0]+values[0]-49;""",worker))
case("worker-rethrow",program(loan.replace("Routine<void>", "try { try { Routine<void>")+"""
        task.join(); }
        catch (Oops.After e) { raise Oops.Before(e.message); }
    }
    catch (Oops.Before e) { return values[0]-42; }
    return 1;""",worker.replace("batch[0]=42;",'batch[0]=42; raise Oops.After("done");')))

# Loan windows end at the observed handle, even with two workers.
pair=loan.replace("Routine<void>", "Vector<int32> second=[1]; Routine<void>")+"""
    Routine<void> sibling=run change(second);
"""
for first,last,ready,busy in [('task','sibling','values','second'),('sibling','task','second','values')]:
    case('joined-'+first,program(pair+f"""
    {first}.join(); {ready}[0]=9; {last}.join(); return {ready}[0]+{busy}[0]-51;""",worker))
    case('worker-busy-'+first,program(pair+f"""
    {first}.join(); {busy}[0]=9; {last}.join(); return 0;""",worker),"unsafe")
case("worker-try-early-read",program(loan+"""
    try { int32 n=other[0]; task.join(); return n; }
    catch (Oops.After e){return 0;}""",worker),"unsafe")
case("worker-double-join",program(loan+"""
    try { task.join(); } catch (Oops.After e){return 0;}
    task.join(); return 0;""",worker),"CLY2203")
case("worker-index-hidden",program(loan.replace("Routine<void>","Vector<int32> rest=[1]; Routine<void>")+"""
    rest[values[0]]=9; task.join(); return 0;""",worker),"unsafe")
case("worker-initializer-hidden",program(loan+"""
    Vector<int32> rest=[other[0]]; task.join(); return 0;""",worker),"unsafe")
case("worker-external-overlap",program("    Vector<int32> mine=[4]; return launch(mine,mine);",worker+"""
int32 launch(view<Vector<int32>> values,view<Vector<int32>> second) {
    ALIAS Vector<int32> other = values;
    Routine<void> t=run change(other); second[0]=9; t.join(); return 0;
}"""),"unsafe")
case("worker-external-unjoined",program("    Vector<int32> mine=[4]; return launch(mine).join();",worker+"""
Routine<void> launch(view<Vector<int32>> values) {
    ALIAS Vector<int32> other = values;
    Routine<void> t=run change(other); return t;
}"""),"unsafe")
case("worker-unwind",program("""    int32 n=work();
    if(drops!=1){return 1;} return n-42;""",worker.replace('batch[0]=42;', 'batch[0]=42; raise Oops.After("after");')+guard+"""
int32 work(){
    Guard g=new Guard();
"""+loan+"""
    try { task.join(); } catch (Oops.After e){return other[0];}
    return 0;
}"""))
# A call may take scalar values and proven separate local storage. It may
# neither observe the pending loan nor reach unverified shared state.
helpers=worker+"""
int32 twice(int32 n){return n*2;}
int32 bonus(int32 n){return twice(n)+1;}
void adjust(view<Vector<int32>> spare,int32 n){spare[0]=spare[0]+n;}
int32 amount(view<Vector<int32>> spare){return spare[0];}
"""
spare=loan.replace("Routine<void> task", """Vector<int32> right=[3];
    ALIAS Vector<int32> alias = right;
    Routine<void> task""")
case("worker-calc",program(loan+"""
    int32 input=4; int32 total=bonus(input);
    task.join(); if(total!=9){return 1;} return other[0]-42;""",helpers))
case("worker-assist",program(spare+"""
    adjust(alias,4); int32 total=amount(right); task.join();
    if(total!=7){return 1;} return other[0]-42;""",helpers))
case("worker-conflict",program(spare+"""
    adjust(other,4); task.join(); return 0;""",helpers),"unsafe")
case("worker-argument",program(spare+"""
    adjust(right,other[0]); task.join(); return 0;""",helpers),"unsafe")
case("worker-call-global",program(loan+"""
    int32 total=outer(); task.join(); return total;""",worker+"""
int32 sharedCount=7;
int32 inner(){return sharedCount;}
int32 outer(){return inner();}
"""),"CLY2202")
case("worker-call-throw",program("""
    Vector<int32> values=[7];
    ALIAS Vector<int32> other = values;
    try {
        Guard guard=new Guard();
        Routine<void> task=run change(other);
        int32 total=checkValue(1);
        task.join();
    } catch (Oops.Before e) {
        if(drops!=1){return 1;} return values[0]-42;
    }
    return 2;""",worker+guard+"""
int32 checkValue(int32 n){if(n==1){raise Oops.Before("stop");} return 1;}
"""))
# Each truth-table row has its own oracle, so swapping the choices fails.
import itertools
for name,first,setup,second,safe,fn in [
    ('bool-equal','flag == true','','false != flag',True,lambda a,b:a),
    ('bool-inverse','!flag','','flag == false',True,lambda a,b:not a),
    ('bool-and','flag && ready','','ready && flag',True,lambda a,b:a and b),
    ('bool-or','flag || ready','','!(!ready && !flag)',True,lambda a,b:a or b),
    ('bool-copy','flag && !ready','bool again=(!ready && flag);','again',True,lambda a,b:a and not b),
    ('bool-nested','flag && (ready || !ready)','','flag',True,lambda a,b:a),
    ('bool-unrelated','flag && ready','','ready || flag',False,lambda a,b:a and b),
    ('bool-reset','flag && ready','ready=!ready;','flag && ready',False,lambda a,b:a and b),
    ('bool-reset-copy','flag && ready','bool again=flag && ready; again=!again;','again',False,lambda a,b:a and b),
    ('bool-inverted','flag == ready','','flag != ready',False,lambda a,b:a==b),
]:
    body=select.replace('bool flag)', 'bool flag,bool ready)').replace('if (flag)',f'if ({first})').replace(
        'CHANGE',setup+f' if ({second}) {{ a=new Box(); }} else {{ b=new Box(); }}')
    calls='\n'.join(f'    if(selectBox({str(x).lower()},{str(y).lower()})!={35 if fn(x,y) else 7}){{return {i+1};}}' for i,(x,y) in enumerate(itertools.product((False,True),repeat=2)))
    case(name,program(calls+'\n    return 0;',body),'run' if safe else 'unsafe')
for name, middle, second, safe in [
    ("pair-demorgan","","!ready || !flag",True),
    ("pair-call","int32 extra=bonus(2);","!(ready && flag)",True),
    ("pair-call-updated","ready=flip(ready);","!(ready && flag)",False),
    ("pair-call-overlap","int32 extra=bonus(2);","!flag || ready",False),
    ("pair-local","int32 extra=3;","!(ready && flag)",True),
    ("pair-changed","flag=!flag;","!flag || !ready",False),
    ("pair-overlap","","!flag || ready",False),
]:
    pair=select.replace('bool flag)','bool flag,bool ready)').replace('if (flag) { current=b; }','if (flag && ready) { a=new Box(); }').replace("CHANGE\n    return current.n;",middle+f' if({second}){{return current.n;}} return 35;')
    # Oracle order FF, FT, TF, TT. An original reached through a promoted
    # binding still reads 7. The other return is the literal 35.
    answers = {'pair-call-updated': (7,7,35,7), 'pair-call-overlap': (7,7,35,7),
               'pair-changed': (7,35,7,7), 'pair-overlap': (7,7,35,7)}.get(name, (7,7,7,35))
    calls='\n'.join(f'    if(selectBox({str(x).lower()},{str(y).lower()})!={answers[i]}){{return {i+1};}}' for i,(x,y) in enumerate(itertools.product((False,True),repeat=2)))
    if name.startswith("pair-call"):
        pair="int32 bonus(int32 n){return n+1;}\nbool flip(bool x){return !x;}\n"+pair
    case(name,program(calls+'\n    return 0;',pair),'run' if safe else 'unsafe')
case("worker-observe",program(loan+" int32 score=3; 11; score; task.join();return values[0]+score-45;",worker))
case("worker-observe-busy",program(loan+" 11; other[0];task.join();return 0;",worker),"unsafe")

# Limitations are deliberately distinguished from unsafe uses. Review any
# change to these outcomes, including an improvement in what Kite accepts.
restrictions={
}
def diagnostic(name,expected):
    if name in restrictions: return restrictions[name]
    if expected!='unsafe': return expected
    if name in ('return-local','ticket-escape'): return 'CLY2103'
    if name=='worker-global': return 'CLY2202'
    if name.startswith('worker-'): return 'CLY2201'
    return 'CLY2101'

# These projects deliberately differ in which name keeps the original
# alive. Explicit views in copy projects cannot supply that ownership.
promotions = retained_choices | {'replace', 'transfer-replaced', 'pair-call-updated',
              'pair-call-overlap', 'pair-changed', 'pair-overlap'}

# In share mode these names retain their original whole objects even
# when the later condition changes. Check the original selection on
# every input. Both explicit copy-mode controls must still reject.
promotions.update({"changed-flag", "bool-unrelated", "bool-reset", "bool-reset-copy",
                   "bool-inverted", "four-stale", "four-change", "six-reassigned",
                   "six-wrong-part", "six-changed", "six-stale", "six-wrong",
                   "orthogonal-stale", "overlap-stale", "overlap-changed"})

def choice_program(name):
    return "int32 selectBox(" in cases[name][0] or "int32 both(bool flag,bool ready)" in cases[name][0]

def run(pair):
    name,style=pair
    src,expect=cases[name]
    share=style=='implicit' or style.endswith('-share')
    spelling=style.removesuffix('-share')
    if name in promotions and share: expect='run'
    src=re.sub(r'ALIAS (\S+) (\w+) = ',lambda m:(m[1] if spelling!='full' else 'view<'+m[1]+'>')+' '+m[2]+' = '+('view ' if spelling=='short' else ''),src)
    src=src.replace('ORACLE','9' if share else '3').replace('PARAM','Vector<int32>' if share else 'view<Vector<int32>>')
    folder=out/name/style
    folder.mkdir(exist_ok=True,parents=True)
    (folder/'main.clyth').write_text(src)
    mode=('share' if share else 'copy')+'-by-default'
    (folder/'project.json').write_text(json.dumps(dict(Entry='main.clyth',Build=dict(ModuleSemantics=mode))))
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        for file in ("project.json","main.clyth"):
            shutil.copyfile(folder/file,Path(temp)/file)
        ir=['--emit-llvm','app.ll'] if choice_program(name) else []
        allocs=None
        proc=subprocess.run([compiler,'build','main.clyth','-o','app',*ir],cwd=temp,capture_output=True,text=True,timeout=90)
        if not proc.returncode and diagnostic(name,expect)=='run':
            if ir:
                llvm=(Path(temp)/'app.ll').read_text()
                body=re.search(r'^define .*?@k[.]result[.](?:selectBox|both)[(][^\n]*\n(.*?)^}',llvm,re.M|re.S)
                assert body, name
                allocs=body[1].count("call ptr @malloc(")
            for file in ("app","app.target.json"):
                shutil.copy2(Path(temp)/file,folder/file)
    result=dict(expectation=expect,expected=diagnostic(name,expect),restriction=name in restrictions)
    if allocs is not None: result['allocations']=allocs
    (folder/'build.log').write_text(proc.stdout+proc.stderr)
    if proc.returncode:
        code=re.search(r'CLY\d+',proc.stderr+proc.stdout)
        result['actual']=code[0] if code else 'other failure'
    elif diagnostic(name,expect)!="run":
        result['actual']='UNEXPECTED ACCEPT'
    else:
        assert json.loads((folder/'app.target.json').read_bytes())['moduleSemantics']==mode
        proc=subprocess.run([folder/'app'],cwd=folder,capture_output=True,timeout=8)
        result['actual']='run' if proc.returncode==0 else 'WRONG RESULT '+str(proc.returncode)
        text=subprocess.check_output(['objcopy','--only-section=.text','-O','binary',folder/'app','/dev/stdout'])
        result['text']=hashlib.sha256(text).hexdigest()
    return pair,result

# Exercise all 16 assignments for the original four-input boundary. Keep this larger
# truth table separate from the normal stress run.
if four_inputs:
    cases.clear()
    def original(a,b,c,d): return (a and b) or (c and d)
    for name,first,setup,second,oracle in [
        ("four-demorgan","(flag && ready) || (valid && open)","","!((!ready || !flag) && (!valid || !open))",lambda a,b,c,d:(a and b) or (c and d)),
        ("four-compare","(flag != ready) && (valid == open)","","(open == valid) && (ready != flag)",lambda a,b,c,d:a!=b and c==d),
        ("four-stale","(flag && ready) || (valid && open)","","(flag && ready) || (valid || open)",None),
        ("four-change","(flag && ready) || (valid && open)","open=!open;","(flag && ready) || (valid && open)",None),
    ]:
        body=select.replace('bool flag)', 'bool flag,bool ready,bool valid,bool open)').replace('if (flag)',f'if ({first})').replace(
            'CHANGE',setup+f' if ({second}) {{ a=new Box(); }} else {{ b=new Box(); }}')
        calls='\n'.join(f'    if(selectBox({",".join(str(x).lower() for x in args)})!={35 if (oracle or original)(*args) else 7}){{return {i+1};}}' for i,args in enumerate(itertools.product((False,True),repeat=4)))
        case(name,program(calls+'\n    return 0;',body),'run' if oracle else 'unsafe')

if wide:
    # Compare an independently computed result for every possible input.
    # Rejected variants differ by one predicate, write or owner.
    cases.clear()
    first = "(flag && ready) || (valid && open) || (left != right)"
    equivalent = "!((!ready || !flag) && (!valid || !open) && (right == left))"
    for name,setup,second,flip,safe in [
        ("six-equivalent","",equivalent,False,True),
        ("six-complement","","!("+equivalent+")",True,True),
        ("six-snapshot","bool same="+equivalent+";","same",False,True),
        ("six-forward","bool same="+equivalent+"; bool chosen=same;","chosen",False,True),
        ("six-split","bool pair=flag && ready; bool rest=valid && open; bool same=pair || rest || (left != right);","same",False,True),
        ("six-composed","bool pair=flag && ready; bool rest=valid && open;","!(pair || rest || (right != left))",True,True),
        ("six-reassigned","bool same="+equivalent+"; same=!same; bool chosen=same;","chosen",False,False),
        ("six-wrong-part","bool pair=flag || ready; bool rest=valid && open;","pair || rest || (left != right)",False,False),
        ("six-changed","right=!right;",first,False,False),
        ("six-stale","",equivalent,True,False),
        ("six-wrong","","(flag && ready) || (valid && open) || (left == right)",False,False),
    ]:
        yes,no=("b","a") if flip else ("a","b")
        body=select.replace("bool flag)", "bool flag,bool ready,bool valid,bool open,bool left,bool right)").replace(
            "if (flag)", f"if ({first})").replace("CHANGE",setup+f" if ({second}) {{ {yes}=new Box(); }} else {{ {no}=new Box(); }}")
        calls=[]
        for i,args in enumerate(itertools.product((False,True),repeat=6)):
            a,b,c,d,e,f=args
            expected=35 if (a and b) or (c and d) or e!=f else 7
            calls.append(f'    if(selectBox({",".join(str(x).lower() for x in args)})!={expected}){{return {i+1};}}')
        case(name,program('\n'.join(calls)+'\n    return 0;',body),'run' if safe else 'unsafe')

if combined:
    cases.clear()
    for name,first,second,change,safe in [
        ("orthogonal","flag","ready","if(flag){a=new Box();}else{b=new Box();} if(ready){c=new Box();}else{d=new Box();}",True),
        ("orthogonal-stale","flag","ready","if(flag){a=new Box();}else{b=new Box();} if(ready){d=new Box();}else{c=new Box();}",False),
        ("overlap","flag || ready","flag && ready","if(flag){a=new Box();} if(!ready){d=new Box();}",True),
        ("overlap-stale","flag && ready","flag || ready","if(flag){a=new Box();} if(!ready){d=new Box();}",False),
        ("overlap-changed","flag || ready","flag && ready","flag=!flag; if(flag){a=new Box();} if(!ready){d=new Box();}",False),
    ]:
        fn=f"""int32 both(bool flag,bool ready) {{
    Box a=new Box(); a.n=7;
    Box b=new Box(); b.n=35;
    Box c=new Box(); c.n=50;
    Box d=new Box(); d.n=80;
    ALIAS Box x = a;
    ALIAS Box y = c;
    if ({first}) {{ x=b; }}
    if ({second}) {{ y=d; }}
    {change}
    return x.n*100+y.n;
}}
"""
        calls=[]
        for i,(x,y) in enumerate(itertools.product((False,True),repeat=2)):
            l,r=(x,y) if name.startswith("orthogonal") else (x or y,x and y)
            if name=="overlap-stale": l,r=x and y,x or y
            expected=(35 if l else 7)*100+(80 if r else 50)
            calls.append(f"    if(both({str(x).lower()},{str(y).lower()})!={expected}){{return {i+1};}}")
        case(name,program('\n'.join(calls)+'\n    return 0;',fn),'run' if safe else 'unsafe')

if stored:
    cases.clear()
    ticket="""struct Ticket {
    view<Box> item;
    constructor(view<Box> input) { this.item=input; }
}
int32 read(int32 count) {
    Box a=new Box(); a.n=3;
    Box b=new Box(); b.n=7;
    Ticket t=new Ticket(a);
    int32 i=0;
    while (i<count) {
        i=i+1;
        BODY
    }
    AFTER
    ALIAS Box now = t.item;
    return now.n;
}
"""
    for name,body,after,expected in [
        ('direct','t.item=b;','',(3,7,7)),
        ('mutation','t.item=b; b.n=b.n+1;','',(3,8,10)),
        ('alternate','if (i==2) {t.item=a;break;} t.item=b;continue;','',(3,7,3)),
        ('zero-expired','t.item=b;','a=null;',None),
        ('later-expired','t.item=b;','b=null;',None),
        ('overwritten','t.item=b;','b=new Box();',None),
        ('original-replaced','t.item=b;','a=new Box();',None),
        ('rebind','t.item=b; t.item=a;','b=null;',(3,3,3)),
        ('last-read','t.item=b;','Box c=new Box(); c.n=41; t.item=c; b=null; a=null;',(41,41,41)),
        ('branch-stale','if(i==1){t.item=b;continue;} t.item=a;','b=null;',None),
        ('carry','if(i>1){return t.item.n;} t.item=b;continue;','',(3,7,7)),
        ('replace-after','t.item=b; b=new Box();','',None),
        ('replace-before','b=new Box(); b.n=12; t.item=b;','',(3,12,12)),
        ('expire-inside','t.item=b; b=new Box(); return t.item.n;','',None),
        ('rebind-new','t.item=b; b=new Box(); b.n=18; t.item=b;','',(3,18,18)),
        ('post-preserve','t.item=b;','Box c=new Box(); t.item=c; c=null;',None),
    ]:
        calls='\n'.join(f'    if(read({n})!={v}){{return {n+1};}}' for n,v in zip((0,1,3),expected or (0,0,0)))
        case('stored-'+name,program(calls+'\n    return 0;',ticket.replace('BODY',body).replace('AFTER',after)), 'run' if expected else 'unsafe')
    # Two fields must keep separate origins even when initialized alike.
    pair=ticket.replace('int32 i=0;', 'Ticket u=new Ticket(a); int32 i=0;')
    for name,assign,drop,wanted in [
        ('both','t.item=b; u.item=b;', '', (6,14,14)),
        ('split','t.item=b; u.item=a;', '', (6,10,10)),
        ('second-stale','t.item=a; u.item=b;', 'b=null;', None),
        ('first-stale','t.item=b; u.item=a;', 'b=null;', None),
    ]:
        sample=pair.replace('BODY',assign).replace('AFTER',drop).replace('return now.n;', 'return now.n+u.item.n;')
        calls='\n'.join(f'    if(read({n})!={v}){{return {n+1};}}' for n,v in zip((0,1,3),wanted or (0,0,0)))
        case('stored-'+name, program(calls+'\n    return 0;',sample), 'run' if wanted else 'unsafe')

results={}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    for (name,style),result in pool.map(run,[(n,style) for n in cases for style in (('implicit','short-share','full-share','short','full') if choice_program(n) else ('implicit','short','full'))]):
        results.setdefault(name,{})[style]=result
        (out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
        if style=='full':
            print(name,result['expected'],*(v['actual'] for v in results[name].values()),flush=True)

failures=[]
for name,row in results.items():
    for style,data in row.items():
        if data["actual"]!=data["expected"]:
            failures.append((name,style,data))
    if choice_program(name):
        if len({row[k].get("text") for k in ("implicit","short-share","full-share")}) != 1 or row["short"].get("text") != row["full"].get("text"):
            failures.append((name,"same-mode spelling changed machine code"))
        if name not in promotions and row["implicit"].get("text") != row["short"].get("text"):
            # Stack promotion can remove the stable heap descriptor used
            # for an explicit borrow across joined ownership slots.
            if row["implicit"].get("allocations") != 0 or not row["short"].get("allocations"):
                failures.append((name,"unexplained placement difference"))
            else:
                print(name, "heap sites", row["short"]["allocations"], "-> 0")
        continue
    distinct=len({v.get("text") for v in row.values()})
    if distinct!=(2 if name=="plain-copy" or name in promotions else 1):
        failures.append((name,"unexpected machine code difference"))
if failures:
    raise SystemExit(str(failures))
print(f"{len(results)} cases, {sum(map(len,results.values()))} decisions in 3 spellings passed, including {len(restrictions)} documented restrictions")
