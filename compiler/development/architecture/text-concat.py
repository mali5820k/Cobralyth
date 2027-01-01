#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Stable string joins may borrow until the join. An effectful RHS must snapshot."""
from pathlib import Path
import subprocess as sp
import sys

compiler, out = (Path(arg).resolve() for arg in sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)
program = """
struct Row {
    string data;
    string join(string left,string right) { return left+this.data+right; }
    string edit() { this.data="changed"; return "!"; }
    string withEdit(string left) { return left+this.data+this.edit(); }
}
int32 main() {
    Row r=new Row();
    string a="ab".repeat(7);
    string z="";
    string empty=z+z+z;
    if (empty.length!=0) { return 1; }
    string twice=a+a;
    a=a+a+a;
    if (a.length!=42 || twice.length!=28) { return 2; }
    r.data="x".repeat(4096);
    r.data[1]=cast<char>(0);
    string joined=r.join(a,twice);
    if (joined.length!=4166 || joined[43]!=cast<char>(0) || joined[4138]!=cast<char>(97)) { return 3; }
    string old=r.withEdit(a);
    if (old.length!=4139 || old[43]!=cast<char>(0) || old[4138]!=cast<char>(33)) { return 4; }
    if (r.data!="changed") { return 5; }
    int32 i=3;
    int32 n=i+i+i;
    if (n!=9) { return 6; }
    return 0;
}
"""
for mode in ('copy', 'share'):
    src = out / (mode+'.clyth')
    src.write_text('module-semantics: '+mode+'-by-default\n'+program)
    ir = src.with_suffix('.ll')
    sp.run([compiler,'build',src,'--no-packages','--emit-llvm',ir,'-o',out/mode],check=True,cwd=out)
    sp.run([out/mode],check=True,cwd=out)
    code=ir.read_text()
    assert code.count('call ptr @text.concat3(') >= 3
    assert 'call ptr @text.concat(' in code
    print(mode,'passed stable joins, embedded zero, self-assignment and mutation during evaluation')
