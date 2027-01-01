# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the published debugger workshop and package with independent trace and cleanup checks."""
from hashlib import sha256
import json
from pathlib import Path
import re
from struct import unpack_from
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from borrow_probes import native_text

ROOT = Path(__file__).resolve().parents[4]
AUDIT = r"""
#include <stdlib.h>
static void *invoice;
static unsigned drops, frees;
static void done(void) {
    if (!invoice || drops != 1 || frees != 1) abort();
    free(invoice);
}
void watch_invoice(void *p) {
    if (!p || invoice || atexit(done)) abort();
    invoice = p;
}
void drop_invoice(void *p) {
    if (!p || p != invoice || ++drops != 1 || frees) abort();
}
void invoice_free(void *p) {
    if (p && p == invoice) {
        if (drops != 1 || ++frees != 1) abort();
    } else {
        free(p);
    }
}
"""

def check_tape(path, quantity):
    data = path.read_bytes()
    assert data[:9] == b"CDBT\x01\x15\x00\x00\x00"
    events = []
    pos = 9
    for _ in range(21):
        kind, thread, frame, obj, target, line, column = unpack_from("<B6I", data, pos)
        pos += 25
        fields = []
        for _ in range(3):
            size, = unpack_from("<I", data, pos)
            pos += 4
            fields.append(data[pos:pos+size].decode())
            pos += size
        file, name, value = fields
        assert file == "invoice.clyth" and line > 0 and column == 5
        events.append((kind,thread,frame,obj,target,name,value))
    assert pos == len(data)
    assert [(e[0],e[3],e[5]) for e in events if e[0] in (4,5,6,7)] == [
        (4,1,"draft"), (5,1,"preview"), (6,1,"pending[0]"), (6,1,"paid"), (7,1,"paid")]
    assert [(e[5],e[6]) for e in events if e[0] in (3,8)] == [
        ("quantity",str(quantity)), ("subtotal",str(quantity*7)), ("shipping","2"),
        ("total",str(quantity*7+2)), ("total",str(quantity*7+2))]
    return sha256(data).hexdigest()

def exercise(exe, work):
    original = work/"recorded.cdbt"
    replay = work/"replayed.cdbt"
    branch = work/"changed.cdbt"
    invalid = work/"invalid.cdbt"
    for args, code, expected in [
        ([original,"4"],0,b"Invoice total: 30\n"),
        ([replay,"",original],0,b"Invoice total: 30\n"),
        ([branch,"6",original,"3"],0,b"Invoice total: 44\n"),
        ([invalid,"0"],1,b"quantity must be 1 through 1000\n")]:
        p = subprocess.run([exe,*args],cwd=work,capture_output=True)
        assert (p.returncode,p.stdout,p.stderr)==(code,expected,b""),(exe,args,p)
    assert not invalid.exists() and original.read_bytes()==replay.read_bytes()
    return {"record":check_tape(original,4), "branch":check_tape(branch,6)}

def qualify_invoice(run,compiler,sdk,work):
    work.mkdir(parents=True,exist_ok=True)
    pin=json.loads((ROOT/"packages/official-sources.lock.json").read_bytes())["packages"]["cdb"]
    package=ROOT/".build/official-sources"/pin["url"].rsplit("/",1)[-1]
    assert sha256(package.read_bytes()).hexdigest()==pin["sha256"]
    invoice=(ROOT/"examples/cdb-workshop/invoice.clyth").read_text()
    expected_text=None
    expected_tape=None
    cases={}
    native=work/"invoice-audit.c"
    native.write_text(AUDIT)
    for mode,flag in (("copy","C"),("share","S")):
        archive=work/f"cdb-{mode}.cmod"
        with TemporaryDirectory(dir=work) as directory, ZipFile(package) as release:
            source=Path(directory)
            names=release.read("sources.txt").decode().splitlines()
            for name in ["sources.txt",*names]:
                assert name in pin["files"]
                release.extract(name,source)
            (source/"sources.txt.licenses.json").write_bytes(release.read("ExternalLicenses.json"))
            (source/"project.json").write_text(json.dumps({"Build":{"ModuleSemantics":mode+"-by-default"}}))
            run(compiler,"build-module",source,"--name","cdb","-o",archive)
        info=subprocess.check_output(["ar","p",archive,"module.bind"]).decode().splitlines()[0]
        assert info.split()[-1]==flag and not source.exists()
        obj=archive.with_suffix(".o")
        obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
        for label,caller,alias in (("implicit","share","Invoice preview=draft;"),
                                  ("short","copy","Invoice preview=view draft;"),
                                  ("full","copy","view<Invoice> preview=draft;")):
            case=work/(mode+"-"+label)
            case.mkdir(exist_ok=True)
            path=case/"invoice.clyth"
            path.write_text("module-semantics: "+caller+"-by-default\n"+
                            invoice.replace("view<Invoice> preview=draft;",alias))
            exe=case/"invoice"
            ir=exe.with_suffix(".ll")
            args=["--module","cdb="+str(archive)]
            run(compiler,"build",path,*args,"--emit-llvm",ir,"-o",exe)
            tapes=exercise(exe,case)
            text=sha256(native_text(exe)).hexdigest()
            expected_text=expected_text or text
            expected_tape=expected_tape or tapes
            assert (text,tapes)==(expected_text,expected_tape)
            output=ir.read_text().replace("@free(","@invoice_free(")
            new="define internal i1 @construct.Invoice(ptr %base) {"
            drop="define internal void @drop.Invoice(ptr %base) {"
            assert output.count(new)==output.count(drop)==1
            assert re.search(r"%o\d+ = call ptr @malloc\(i64 ptrtoint \(ptr getelementptr \(%T\.Invoice,",output)
            output=output.replace(new,new+"\n  call void @watch_invoice(ptr %base)")
            output=output.replace(drop,drop+"\n  call void @drop_invoice(ptr %base)")
            audit=case/"audit.ll"
            audit.write_text(output+"\ndeclare void @watch_invoice(ptr)\ndeclare void @drop_invoice(ptr)\n")
            lib=sdk/"lib"
            run(sdk/"libexec/zig-c.sh","-Wno-override-module",audit,obj,native,lib/"platform.o",
                lib/"standard.o",lib/"allocator.o","-Wl,--gc-sections","-o",case/"audited")
            assert exercise(case/"audited",case)==tapes
            neg=case/"stale.clyth"
            neg.write_text(path.read_text().replace("paid=null; entry","paid=null; int32 stale=preview.total; entry"))
            result=run(compiler,"build",neg,*args,"-o",case/"invalid",reject="CLY2101")
            assert "'preview'" in result.stderr and "Backing lifetime ended here" in result.stderr
            line_no,line=next((n,line) for n,line in enumerate(neg.read_text().splitlines(),1) if "int32 stale=" in line)
            owner_column=line.index("paid=null")+1
            assert f":{line_no}:{owner_column}" in result.stderr.split("Backing lifetime ended here.",1)[1]
            (case/"stale.log").write_text(result.stderr)
            cases[mode+"/"+label]={"text":text,"tapes":tapes,"audited_exits":4,"stale_after_destroy":"CLY2101"}
    return {"upstream_package":pin["sha256"],"cases":cases}
