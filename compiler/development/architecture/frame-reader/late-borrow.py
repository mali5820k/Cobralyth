#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Direct assignments to local bindings. The explicit control retires the old owner first."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PRELUDE = """
int32 drops=0;
int32 copies=0;
struct Box : Protocols(Copyable<Box>) {
    int32 data;
    void on_free(){drops=drops+1;}
    Box deepCopy(){copies=copies+1;Box result=new Box();result.data=this.data;return result;}
}
"""
CASES = {
    "live": ("b.data=20;return a.data;", 20, 2),
    "prior-alias": ("return old.data;", None, None),
    "source-expired": ("a=null;return b.data;", None, None),
    "source-replaced": ("a=new Box();return b.data;", None, None),
    "end-view": ("b=null;a.data=19;return a.data;", 19, 2),
    "other": ("Box next=new Box();b=next;b.data=11;return a.data+b.data;", 23, 3),
    "transfer": ("Box next=a.transfer();b.data=14;return next.data;", 14, 2),
    "destroy-moved": ("Box next=a.transfer();next=null;return b.data;", None, None),
    "handler": ('raise Stop.Now("done");', 12, 2),
    "empty": ("b.data=23;return a.data;", 23, 1),
    "vector": ("b[0]=9;return a[0];", 9, 0),
    "vector-expired": ("a=null;return b[0];", None, None),
    "element": ("b[0].data=17;return a[0].data;", 17, 2),
    "element-cleared": ("BIND item=VIEWb[0];a.clear();return item.data;", None, None),
}
def program(case,form,body,expected,count):
    bare=case=="empty"
    t="Box"
    owner="Box a=new Box();a.data=12;"
    start="new Box()"
    if case.startswith("vector"):
        t="Vector<int32>"
        owner=t+" a=[12];"
        start="[8]"
    if case.startswith("element"):
        t="Vector<Box>"
        owner=t+" a=new Vector<Box>();a.push(new Box());"
        start="new Vector<Box>()"
    assign=t+" b;"
    if not bare:
        assign=t+" b="+start+";"
        if case.startswith("element"):
            assign+="b.push(new Box());"
        if case=="prior-alias":
            assign+="b.data=7;BIND old=VIEWb;"
    if form=="full":
        assign=("" if bare else assign.replace(" b=", " retired=").replace("VIEWb;", "VIEWretired;").replace("b.push(", "retired.push(").replace("b.data=", "retired.data=")+"retired=null;")+"view<"+t+"> b=a;"
    else:
        assign+="b=VIEWa;"
    if case=="handler":
        body='b.data=12;'+body
    code="int32 run(){"+owner+assign+body+"}\n"
    if case=="handler":
        code+='int32 main(){try{int32 x=run();return 98;}catch(Stop.Now e){if(drops!=2 || copies!=0){return 91;}return 0;}}'
    elif expected is not None:
        code+=f"int32 main(){{if(run()!={expected} || drops!={count} || copies!=0){{return 92;}}return 0;}}"
    else:
        code+="int32 main(){return run();}"
    return code.replace("BIND","view<Box>" if form=="full" else "Box").replace("VIEW","view " if form=="short" else "")


def qualify(sdk,work):
    compiler=sdk.resolve()/"bin/clythc"
    work=work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    results={}
    def test(case,form,source,invalid=False,*,sharing=False):
        name=case+"-"+form
        path=work/(name+".clyth")
        mode="share" if sharing or form=="implicit" else "copy"
        path.write_text(f"module-semantics: {mode}-by-default\nexception Stop {{ Now }}\n"+PRELUDE+source+"\n")
        exe=work/name
        res=subprocess.run([compiler,"build",path,"-o",exe],capture_output=True,text=True)
        if invalid:
            if res.returncode==0 or "CLY2101" not in res.stderr:
                raise ValueError(f"{name} expected expired borrow\n{res.stderr}")
            results[name]={"rejection":res.stderr}
            return
        if res.returncode:
            raise ValueError(f"{name}\n{res.stderr}")
        subprocess.run([exe],check=True)
        data=subprocess.check_output(["objcopy","-O","binary","--only-section=.text",exe,"/dev/stdout"])
        results[name]={"text":hashlib.sha256(data).hexdigest()}
    for case,(body,expected,count) in CASES.items():
        for form in ("implicit","short","full"):
            if case == "prior-alias":
                # The saved name denotes the previous b, independently of the
                # later binding to a. Observe both identities and both drops.
                read = "b.data=35;return old.data*100+a.data;"
                test(case + "-share", form, program(case, form, read, 735, 2), sharing=True)
                if form != "implicit":
                    test(case, form, program(case, form, read, None, None), invalid=True)
            elif case=="source-replaced":
                # The old b, original a, and replacement a each drop once.
                # A write to the replacement must leave b reading 12.
                changed=body.replace("a=new Box();","a=new Box();a.data=51;")
                test(case+"-share",form,program(case,form,changed,12,3),sharing=True)
                if form!="implicit":
                    test(case,form,program(case,form,changed,None,None),invalid=True)
            elif form=="implicit" and case in ("source-expired","destroy-moved","vector-expired"):
                # The source name ends in both modes. In a sharing module
                # the new binding keeps the object and its one cleanup.
                test(case,form,program(case,form,body,12,0 if case=="vector-expired" else 2))
            else:
                test(case,form,program(case,form,body,expected,count),expected is None)
        if expected is not None or case=="source-replaced":
            key=case+"-share" if case=="source-replaced" else case
            hashes={results[key+"-"+form]["text"] for form in ("implicit","short","full")}
            if len(hashes)!=1:
                raise ValueError("Different machine code for "+case)
    for form in ("implicit","short"):
        for name,source,value,copies in [
            ("explicit-copy","b=a.deepCopy();b.data=17;return a.data;",12,1),
            ("explicit-move","b=a.transfer();return b.data;",12,0),
            ("self","b=b;return b.data;",0,0) if form=="implicit" else
            ("independent","b=a;b.data=17;return a.data;",12,1),
        ]:
            test(name,form,"int32 run(){Box a=new Box();a.data=12;Box b=new Box();"+source+
                 f"}}int32 main(){{if(run()!={value} || copies!={copies} || drops!={2+copies}){{return 95;}}return 0;}}")
    (work/"results.json").write_text(json.dumps(results,indent=2)+"\n")
    print(len(results),"late assignments, invalidations, explicit transfers and independent copies passed.")

if __name__=="__main__":
    qualify(Path(sys.argv[1]),Path(sys.argv[2]))
