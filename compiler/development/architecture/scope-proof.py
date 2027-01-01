#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise lifetime plans independently of alias spelling and of the native optimizer."""
from pathlib import Path
import hashlib
import subprocess
import sys

compiler, work = (Path(x).resolve() for x in sys.argv[1:])
work.mkdir(exist_ok=True, parents=True)
row = "struct Row { int32 value; }\n"
styles = [("implicit", "share", "Row", ""), ("short", "share", "Row", "view "),
          ("full", "share", "view<Row>", "")]
controls = [(n+"-copy", "copy", t, b) for n, _, t, b in styles[1:]]


def check(label, program, reject=None, *, copy=False, flags=()):
    hashes = set()
    for name, mode, typename, prefix in styles + (controls if copy else []):
        exe = work / f"{label}-{name}"
        src = exe.with_suffix(".clyth")
        src.write_text(f"module-semantics: {mode}-by-default\n" +
                       program.replace("ALIAS", typename).replace("BORROW", prefix))
        result = subprocess.run([compiler, "build", src, *flags, "--emit-llvm",
                                 exe.with_suffix(".ll"), "-o", exe], capture_output=True, text=True)
        exe.with_suffix(".log").write_text(result.stdout + result.stderr)
        if reject:
            assert result.returncode and reject in result.stderr, (exe, reject, result.stderr)
            if label == "second-argument-clear":
                assert "'element' refers" in result.stderr and "visitor(rows,rows)" in result.stderr
            continue
        assert not result.returncode, (exe, result.stderr)
        subprocess.run([exe], timeout=8, check=True)
        if label == "nested-choice":
            ir = exe.with_suffix(".ll").read_text()
            function = ir.split("@k.result.read(i32 %p0) {", 1)[1].split("\n}", 1)[0]
            assert "call ptr @malloc" not in function and "call void @free(" not in function
            assert function.count("alloca %T.Row") == 6
            assert "define internal void @drop.Row(ptr %base) {\n  ret void" in ir
        text = subprocess.check_output(["objcopy", "--only-section=.text", "-O", "binary", exe, "/dev/stdout"])
        assert text
        hashes.add(hashlib.sha256(text).hexdigest())
    assert len(hashes) == (0 if reject else 1), (label, hashes)
    print(label, reject or hashes.pop(), flush=True)


# A failing factory drops its partial result before the original. Successful
# replacement leaves the alias on the original and drops the new owner first.
check("factory-drop", """int32 trace=0;
int32 count=0;
exception Stop;
struct Row {
    int32 value;
    void on_free(){trace=trace*10+this.value;count=count+1;}
}
Row fresh(bool fail){
    Row temp=new Row();temp.value=3;
    if(fail){raise Stop("init");}
    return temp.transfer();
}
int32 test(bool yes,bool fail) {
    Row owner=new Row();owner.value=1;
    ALIAS saved=BORROWowner;
    if(yes){owner=fresh(fail);owner.value=5;}
    if(trace!=0){return 1;}
    return saved.value*10+owner.value;
}
int32 main(){
    if(test(false,false)!=11 || trace!=1 || count!=1){return 2;}
    trace=0;count=0;
    if(test(true,false)!=15 || trace!=51 || count!=2){return 3;}
    trace=0;count=0;
    try {return test(true,true);}catch(Stop e){
        if(trace!=31 || count!=2){return 4;}return 0;
    }
}
""")

# Every level chooses between its own stack site and a deeper choice.
# The slot remains in the same function. No branch duplicates the tail.
body = "Row temp=new Row(); temp.value=14; chosen=temp;"
for i in reversed(range(1, 5)):
    body = (f"if(depth>={i}){{{body}}}else{{Row item{i}=new Row();"
            f"item{i}.value={i+9}; chosen=item{i};}}")
nested = row + """
int32 read(int32 depth){
    Row first=new Row(); first.value=7; ALIAS chosen=BORROWfirst;
    BODY
    ALIAS again=BORROWchosen;
    again.value=again.value+1;
    return chosen.value;
}
int32 main(){
    int32 i=0;
    while(i<5){if(read(i)!=11+i){return 1;}i=i+1;}
    return 0;
}
""".replace("BODY", body)
check("nested-choice", nested)
check("nested-escape", row + """
view<Row> outside(bool flag) {
    Row first=new Row(); ALIAS chosen=BORROWfirst;
    if(flag){Row temp=new Row(); chosen=temp;}
    return chosen;
}
int32 main(){return 0;}
""", "outlives")

loop = row + """
Row make(int32 v){Row r=new Row();r.value=v;return r;}
int32 choose(bool left,int32 count) {
    Row a=new Row(); a.value=2; Row b=new Row(); b.value=7;
    ALIAS selected=BORROWa; int32 i=0; int32 sum=0;
    while(i<count) {
        sum=sum+selected.value;
        if(left){selected=a;b=make(7);}else{selected=b;a=make(2);}
        left=!left;i=i+1;if(i==2){continue;} if(i==4){break;}
    }
    return sum+selected.value;
}
int32 main(){
    if(choose(true,0)!=2 || choose(true,1)!=4 || choose(false,1)!=9){return 1;}
    if(choose(true,9)!=20 || choose(false,9)!=20){return 2;}
    return 0;
}
"""
check("loop-factory", loop, copy=True)
check("loop-rebind", loop.replace("selected=b;a=make(2);",
                                  "selected=b;b=make(7);selected=b;"), copy=True)
check("loop-invalid", loop.replace("selected=b;a=make", "selected=b;b=make"), "CLY2101", copy=True)

# A separate module supplies the target. The caller sees only its checked
# summary. Even passing the very same vector twice must preserve its element.
lib = work / "edits.clyth"
lib.write_text(row + """
void visit(view<Vector<Row>> left,view<Vector<Row>> right){left.size();right[0].value=21;}
void erase(view<Vector<Row>> left,view<Vector<Row>> right){left.size();right.clear();}
""")
module = lib.with_suffix(".cmod")
subprocess.run([compiler, "build-module", lib, "--name", "edits", "-o", module], check=True)
lib.unlink()
bindings = ("--module", f"edits={module}")
call = """import edits
int32 use(bool flag,void(view<Vector<Row>>,view<Vector<Row>>) preserves_backing visitor){
    Vector<Row> rows=new Vector<Row>(); rows.push(new Row());
    ALIAS element=BORROWrows[0];
    Row owner=new Row();owner.value=4;
    ALIAS old=BORROWowner;
    if(flag){owner=new Row();}
    visitor(rows,rows);
    if(!flag){return old.value;}
    return element.value;
}
int32 main(){
    if(use(false,visit)!=4 || use(true,visit)!=21){return 1;}
    return 0;
}
"""
check("two-argument-guard", call, flags=bindings, copy=True)
check("false-contract", call.replace(",visit)", ",erase)"), "callback must preserve", flags=bindings, copy=True)
clearing = call.replace(",visit)", ",erase)").replace(
    ",view<Vector<Row>>) preserves_backing", ",may_clear view<Vector<Row>>)")
# Keep the earlier guard separate so a diagnostic on old cannot hide a
# missed invalidation on element via the second argument.
check("second-argument-clear", clearing.replace("if(!flag){return old.value;}", ""),
      "CLY2101", flags=bindings, copy=True)

# Select and replace a fresh result in a nested block, then use both
# aliases through a loop after a separately compiled visitor runs.
composed = """import edits
Row makeRow(int32 n){ Row r=new Row();r.value=n;return r.transfer(); }
int32 walk(bool outer,bool inner,void(view<Vector<Row>>,view<Vector<Row>>) preserves_backing visitor){
    Row first=makeRow(3);
    ALIAS chosen=BORROWfirst;
    if(outer) {
        Row middle=makeRow(5); chosen=middle;
        if(inner) {
            Row last=makeRow(7); chosen=last;
            last=makeRow(9);
        }
    }
    ALIAS saved=BORROWchosen;
    first=makeRow(11);
    Vector<Row> rows=new Vector<Row>(); rows.push(new Row());
    ALIAS element=BORROWrows[0];
    visitor(rows,rows);
    int32 i=0;
    while(i<3){saved.value=saved.value+element.value; i=i+1;}
    if(first.value!=11){return 99;}
    return chosen.value;
}
int32 main(){
    if(walk(false,false,visit)!=66){return 1;}
    if(walk(true,false,visit)!=68){return 2;}
    if(walk(true,true,visit)!=70){return 3;}
    return 0;
}
"""
check("combined", composed, flags=bindings)
check("combined-invalid", composed.replace("visitor(rows,rows);", "visitor(rows,rows); rows.clear();"),
      "'element' refers", flags=bindings)
