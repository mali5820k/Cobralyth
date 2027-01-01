# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check that a nested handler discharges only a local owner's cleanup on its own edge."""
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from borrow_probes import native_text
from managed_exit_contracts import audit_nested
from owned_handler_cleanup import PACKET, HANDLER

def qualify_nested_cleanup(run,compiler,sdk,work,styles):
    bindings=[arg for key,name in (("packets","packets"),("visit_packet","visit_packet"),("observation","implicit-observer"))
              for arg in ("--module",key+"="+str(work/(name+".cmod")))]
    objects=[work/(n+".o") for n in ("packets","visit_packet","implicit-observer")]
    with TemporaryDirectory(dir=work) as directory:
        source=Path(directory)/"ordered.clyth"
        source.write_text("""import packets
void twice(view<Vector<Packet>> a,view<Vector<Packet>> b,void(may_clear view<Vector<Packet>>) preserves_on(End.Early) visit) {
    visit(a);visit(b);
}
""")
        archive=work/"ordered.cmod"
        run(compiler,"build-module",source,"--name","ordered",*bindings[:2],"-o",archive)
    assert not source.exists()
    obj=archive.with_suffix(".o")
    obj.write_bytes(subprocess.check_output(["ar","p",archive,"unit.o"]))
    run("objcopy","--redefine-sym","free=nested_free",obj)
    objects.append(obj)
    bindings.extend(("--module","ordered="+str(archive)))
    preamble,body=PACKET.split("int32 decode(){")
    setup=body.split("    FLOW")[0].replace("NUMBER;","41; if(i%2==0){signal[0].value=5;}")
    preamble+='int32 checkSignal(view<Packet> p,view<Vector<int32>> cells){return p.value+cells[0];}\n'
    setup+='if(checkSignal(signal[0],signal[0].points)<0){return 89;}'
    call="try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){held=null;"
    cases=[
        ("empty",0,HANDLER+"score=score+independent[1];",0,0),
        ("one",1,HANDLER+"score=score+independent[1];",59,1),
        ("three",3,HANDLER+"score=score+independent[1];",177,3),
        ("continue",3,call+"continue;}score=score+cells[1];",13,3),
        ("break",3,call+"break;}score=score+cells[1];",0,1),
        ("return",3,HANDLER+"if(i==2){return 73;}score=score+1;",73,2),
        ("unwind",3,HANDLER+'if(i==2){raise End.Late("batch");}score=score+1;',83,2),
        ("handler-rethrow",3,call+'raise End.Late("batch");}score=score+cells[1];',83,1),
        ("old-child",2,HANDLER+"score=score+cells[1];","CLY2101",None),
        ("old-owner",2,HANDLER+"score=score+alias.value;","CLY2101",None),
        ("preserved",2,"try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){signal[0].value=9;}score=score+cells[0];",22,2),
    ]
    before="RECORD observed=PREFIXsignal[0];"
    visit="try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){"
    second="Vector<Packet> prior=new Vector<Packet>();prior.push(new Packet([13,17]));signal[0].value=41;"
    ordered="try{twice(prior,signal,visitPacket);}catch(End.Early e){"
    recovered="score=score+observed.value;continue;}score=score+cells[1];"
    cases.extend([
        ("typed-element",3,before+visit+recovered,27,3),
        ("typed-child",3,"BUFFER observed=PREFIXsignal[0].points;"+visit+"score=score+observed[0];continue;}score=score+cells[1];",17,3),
        ("typed-copied",3,before+"PacketRef box=new PacketRef(observed);PacketRef saved=box.deepCopy();"+visit+"score=score+saved.packet.value;continue;}score=score+cells[1];",27,3),
        ("expired-on-return",3,before+visit+"continue;}score=score+observed.value;","CLY2101",None),
        ("expired-on-late",3,before+'try{int32 n=hold(signal,latePacket);}catch(End.Late e){score=score+observed.value;continue;}',"CLY2101",None),
        ("copied-expired-on-return",3,before+"PacketRef box=new PacketRef(observed);PacketRef saved=box.deepCopy();"+visit+"continue;}score=score+saved.packet.value;","CLY2101",None),
        ("ordered-second",3,second+before+ordered+"score=score+observed.value;continue;}return 99;",21,3),
        ("ordered-first",3,second+before.replace("signal[0]","prior[0]")+ordered+"score=score+observed.value;continue;}return 99;","CLY2101",None),
        ("ordered-aliased",3,second+before+ordered.replace("twice(prior,signal","twice(signal,signal")+"score=score+observed.value;continue;}return 99;","CLY2101",None),
        ("copied-expired-before-call",3,before+"PacketRef box=new PacketRef(observed);PacketRef saved=box.deepCopy();"
         +"signal[0].value=5;int32 n=passPacket(signal,visitPacket);signal.push(new Packet([7,9]));signal[0].value=41;"
         +visit+"score=score+saved.packet.value;continue;}return 99;","CLY2101",None),
    ])
    for iteration in (1,2):
        flow=HANDLER+f"if(i=={iteration}){{signal.push(new Packet([7,19]));}}score=score+independent[1];"
        cases.append((f"allocation-{iteration}",3,flow,177,3))
    results={}
    text={}
    audits=0
    visits=0
    failure_runs=0
    for layout,acquire in (("heap","Vector<Packet> pool=new Vector<Packet>();pool.push(new Packet([11,13]));Packet held=pool.transfer(0);"),
                           ("local","Packet held=new Packet([11,13]);")):
        for style,mode,_,prefix in styles:
            template=setup.replace("PLACEMENT",acquire).replace("PREFIX",prefix)
            for tag,typename in (("RECORD","Packet"),("BUFFER","Vector<int32>")):
                template=template.replace(tag,f"view<{typename}>" if style=="full" else typename)
            for label,count,flow,want,visits_expected in cases:
                path=work/f"nested-release-{layout}-{style}-{label}.clyth"
                source=preamble.replace("MODE",mode).replace("import observation","import observation\nimport ordered")+f"int32 decode(){{try{{int32 score=0;int32 i=0;while(i<{count}){{i=i+1;"
                flow=flow.replace("PREFIX",prefix)
                for tag,typ in (("RECORD","Packet"),("BUFFER","Vector<int32>")):
                    flow=flow.replace(tag,f"view<{typ}>" if style=="full" else typ)
                source+=template+flow+'}return score;}catch(End.Late e){if(e.message=="batch"){return 83;}return 91;}}\n'
                source+=f"int32 main(){{return decode()-{want if isinstance(want,int) else 0};}}"
                inject=label.startswith("allocation-")
                if inject:
                    source=source[:source.rindex("int32 main()")]+f'int32 main(){{try{{int32 n=decode();emitByte(78);return n-{want};}}catch(Exception.RuntimeException.NativeFailure e){{emitByte(70);return 0;}}}}'
                path.write_text(source)
                ir=path.with_suffix(".ll")
                exe=path.with_suffix("")
                rejection=None if isinstance(want,int) else want
                result=run(compiler,"build",path,*bindings,"--emit-llvm",ir,"-o",exe,reject=rejection)
                results[f"{layout}/{style}/{label}"]=want
                if rejection:
                    assert any(hint in result.stderr for hint in ("Backing lifetime ended here","This operation can end the backing lifetime"))
                    path.with_suffix(".log").write_text(result.stderr)
                else:
                    actual=run(exe)
                    if inject: assert actual.stdout in (b"N","N")
                    digest=sha256(native_text(exe)).hexdigest()
                    assert text.setdefault(layout+"/"+label,digest)==digest
                    audit_nested(run,sdk,ir,objects,owned_packet=True,batch=visits_expected)
                    # Audit the vector element separately. It can be released
                    # inside an imported callback, including its own native unit.
                    audit_nested(run,sdk,ir,objects,batch=visits_expected,observer="checkSignal")
                    audits+=2
                    visits+=2*visits_expected
                    if inject:
                        audit_nested(run,sdk,ir,objects,owned_packet=True,batch=int(label[-1]),fail_packet=True)
                        failure_runs+=1
    restrictions={}
    for label,body,message in [
        ("intervening-after-nested-release",'Packet held=new Packet([11,13]);try{try{raise End.Early("before");}catch(End.Early e){held=null;}int32 next=8;return next;}catch(End.Late e){return 0;}',
         None),
        ("store-past-iteration","Packet root=new Packet([11,13]);PacketRef result=new PacketRef(root);int32 i=0;while(i<3){i=i+1;Vector<Packet> signal=new Vector<Packet>();signal.push(new Packet([2,3]));result.packet=signal[0];try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){continue;}}return result.packet.value;",
         "view field replacement requires a local owner"),
        ("consume-outer-buffer","Vector<int32> shared=[13,17];BUFFER held=PREFIXshared;int32 i=0;while(i<1){i=i+1;Vector<Packet> signal=new Vector<Packet>();signal.push(new Packet(shared));try{int32 n=passPacket(signal,visitPacket);}catch(End.Early e){return 0;}}return held[0];",
         "consumption needs a local owner in this scope")]:
        for style,mode,_,prefix in styles:
            path=work/f"scope-{style}-{label}.clyth"
            code=body.replace("BUFFER","view<Vector<int32>>" if style=="full" else "Vector<int32>").replace("PREFIX",prefix)
            path.write_text(preamble.replace("MODE",mode)+"int32 decode(){"+code+"}\nint32 main(){return decode()"+("-8" if message is None else "")+";}\n")
            check=run(compiler,"build",path,*bindings,"-o",path.with_suffix(""),reject=message)
            if message is None:
                run(path.with_suffix(""))
                results[label+"/"+style]=8
            else:
                path.with_suffix(".log").write_text(check.stderr)
                restrictions[label+"/"+style]=message
    return {"cases":results,"text":text,"audited_programs":audits,"audited_records":visits,"injected_exits":failure_runs,"restrictions":restrictions}
