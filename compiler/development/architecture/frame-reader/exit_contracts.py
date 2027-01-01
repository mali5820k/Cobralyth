# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare typed callback exits with independently expected values and rejections."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

from borrow_probes import native_text
from callback_contracts import PROGRAM, V
from exception_probes import build_audit
from managed_exit_contracts import qualify_managed
from collection_exit_contracts import qualify_collections, qualify_hook_readers
from callback_loop_contracts import qualify_loops
from callback_codegen import qualify_codegen
from transfer_exit_contracts import qualify_transfer

EVENTS = """struct Reading { int32 value; int32 seen; }
struct Slot { int32 value; }
exception VisitError { Early, Late, Wrapped }
"""
RIGHT = f"void({V},may_clear {V})"
EARLY = RIGHT + " preserves_on(VisitError.Early)"
ARGS = f"{V} left,{V} right"
ACTIONS = f"""import readings
void markSelected(view<Slot> slot) {{slot.value=23;}}
void visitSlot(view<Slot> slot,void(view<Slot>) preserves_backing cb) {{cb(slot);}}
void dispatch({ARGS},{EARLY} cb) {{ cb(left,right); }}
void before({ARGS}) {{
    right[0].seen=7;
    if (left[0].value==41) {{ raise VisitError.Early("early"); }}
    right.clear();
}}
void after({ARGS}) {{
    right.clear(); raise VisitError.Late("late");
}}
void bad({ARGS}) {{
    if (left[0].value==41) {{ raise VisitError.Early("first"); }}
    right.clear(); raise VisitError.Early("second");
}}
"""
FORWARD = f"""import readings
import actions
void forwardSlot(view<Slot> slot,void(view<Slot>) preserves_backing cb) {{visitSlot(slot,cb);}}
void relay({ARGS},{EARLY} cb) {{ dispatch(left,right,cb); }}
void flip({ARGS},{EARLY} cb) {{ dispatch(right,left,cb); }}
void translate({ARGS},{EARLY} cb) {{
    try {{ dispatch(left,right,cb); }}
    catch (VisitError.Early e) {{ raise VisitError.Wrapped("translated"); }}
    catch (Exception rest) {{ return; }}
}}
void repeatEarly({ARGS},{EARLY} cb) {{
    try {{ relay(left,right,cb); }}
    catch (VisitError.Early e) {{ raise VisitError.Early("again"); }}
}}
void translateLate({ARGS},{EARLY} cb) {{
    try {{ dispatch(left,right,cb); }}
    catch (VisitError.Late e) {{ raise VisitError.Wrapped("late"); }}
    catch (Exception rest) {{ return; }}
}}
void passMessage({ARGS},{EARLY} cb) {{
    try {{ dispatch(left,right,cb); }}
    catch(VisitError.Early saved) {{ raise VisitError.Early(saved.message); }}
}}
void loseMessage({ARGS},{EARLY} cb) {{
    try {{ dispatch(left,right,cb); }}
    catch(VisitError.Late saved) {{ raise VisitError.Wrapped(saved.message); }}
    catch(Exception rest) {{return;}}
}}
void openTranslate({ARGS},{EARLY} cb) {{
    try {{ dispatch(left,right,cb); }}
    catch (VisitError.Early e) {{ raise VisitError.Wrapped("translated"); }}
}}
"""
LAST = f"""import readings
import forwarding
void deliver({ARGS},{EARLY} cb) {{ relay(left,right,cb); }}
"""
STYLES = (("implicit","share","Reading",""),("short","copy","Reading","view "),("full","copy","view<Reading>",""))
CASES = {
    "early": ('try { deliver(primary,other,before); return 99; } catch (VisitError.Early e) { return b.value+b.seen; }',12),
    "same-early": ('try { relay(primary,primary,before); return 99; } catch (VisitError.Early e) { return a.value+a.seen; }',48),
    "distinct-normal": ('flip(primary,other,before); return b.value+cast<int32>(primary.size());',5),
    "same-normal-stale": ('deliver(primary,primary,before); return a.value;', 'CLY2101'),
    "normal-stale": ('flip(primary,other,before); return a.value;', 'CLY2101'),
    "late-stale": ('try { deliver(primary,other,after); return 99; } catch (VisitError.Late e) { return b.value; }','CLY2101'),
    "late-distinct": ('try { deliver(primary,other,after); return 99; } catch (VisitError.Late e) { return a.value; }',41),
    "parent-stale": ('try { deliver(primary,other,after); return 99; } catch (VisitError e) { return b.value; }','CLY2101'),
    "same-type-both": ('deliver(primary,other,bad); return 0;', 'does not prove preservation'),
    "translated": ('try { translate(primary,other,before); return 99; } catch (VisitError.Wrapped e) { return b.seen; }',7),
    "same-message": ('try{passMessage(primary,other,before);return 99;}catch(VisitError.Early e){if(e.message!="early"){return 87;}return b.value+b.seen;}',12),
    "translated-message": ('try{loseMessage(primary,other,after);return 99;}catch(VisitError.Wrapped e){return b.value;}','CLY2101'),
    "repeated": ('try { repeatEarly(primary,other,before); return 99; } catch (VisitError.Early e) { return b.seen; }',7),
    "translated-late": ('try { translateLate(primary,other,after); return 99; } catch (VisitError.Wrapped e) { return b.value; }','CLY2101'),
    "open-translation": ('try { openTranslate(primary,other,before); return 99; } catch (VisitError.Wrapped e) { return b.value; }','CLY2101'),
    "nested": ('try { try { deliver(primary,other,before); return 99; } catch (VisitError.Late e) { return 98; } } catch (VisitError.Early e) { return b.seen; }',7),
    "nested-stale": ('try { try { deliver(primary,other,after); return 99; } catch (VisitError.Early e) { return 98; } } catch (VisitError.Late e) { return b.value; }','CLY2101'),
}

SINGLE = """module-semantics: MODE-by-default
exception Stopped;
struct Sample {int32 value;}
void gate(view<Vector<Sample>> seq,void(may_clear view<Vector<Sample>>) preserves_on(Stopped) cb){cb(seq);}
void before(view<Vector<Sample>> seq){if(seq[0].value==11){raise Stopped("stop");}seq.clear();}
int32 main(){
 Vector<Sample> source=new Vector<Sample>();source.push(new Sample());source[0].value=11;
 BINDtry {gate(source,before);return 2;}catch(Stopped e){return old.value-11;}
}"""

def qualify(sdk, work):
    sdk, work = Path(sdk).resolve(), Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    c = sdk/'bin/clythc'
    env=dict(os.environ,TMPDIR=str(work))
    for part in ('global','local'):
        env.setdefault('ZIG_'+part.upper()+'_CACHE_DIR',str(work/('zig-'+part)))

    def run(*args, reject=None):
        res=subprocess.run(args,cwd=work,env=env,capture_output=True,text=True)
        if reject:
            assert res.returncode and reject in res.stderr+res.stdout,(args,reject,res.stderr,res.stdout)
        elif res.returncode:
            raise RuntimeError(f"{args}\n{res.returncode}\n{res.stdout}{res.stderr}")
        return res

    args,objects=[],[]
    def module(name,src,bindings):
        p=work/(name+'.clyth');p.write_text(src)
        obj=p.with_suffix('.cmod')
        run(c,'build-module',p,'--name',name,*bindings,'-o',obj)
        return obj
    for name,source in [('readings',EVENTS),('actions',ACTIONS),('forwarding',FORWARD),('final',LAST)]:
        obj=module(name,source,args)
        args+=['--module',name+'='+str(obj)]
        o=work/(name+'.o');o.write_bytes(subprocess.check_output(['ar','p',obj,'unit.o']))
        run('objcopy','--redefine-sym','free=frame_audit_free',o);objects.append(o)
    results={}; texts={}
    for style,mode,typename,prefix in STYLES:
        src=PROGRAM.replace('import forwarding','import forwarding\nimport final').replace('MODE',mode)
        src=src.replace('BIND_A',f'{typename} a={prefix}primary[0];').replace('BIND_B',f'{typename} b={prefix}other[0];')
        for name,(body,expect) in CASES.items():
            p=work/(name+'-'+style+'.clyth');p.write_text(src.replace('BODY',body).replace('EXPECTED',str(expect if isinstance(expect,int) else 0)))
            exe=p.with_suffix('');ir=p.with_suffix('.ll')
            r=run(c,'build',p,*args,'--emit-llvm',ir,'-o',exe,reject=expect if isinstance(expect,str) else None)
            if isinstance(expect,str):
                p.with_suffix('.log').write_text(r.stderr+r.stdout)
                if expect=='CLY2101':assert 'Backing lifetime ended here' in r.stderr
            else:
                run(exe);aud=p.with_suffix('.audit');build_audit(run,sdk,ir,objects,1,aud);run(aud)
                code=hashlib.sha256(native_text(exe)).hexdigest()
                assert texts.setdefault(name,code)==code
            results[name+'/'+style]=expect
    unary={}
    unary_code=None
    for style,mode,_,prefix in STYLES:
        kind="view<Sample>" if style=="full" else "Sample"
        base=SINGLE.replace("MODE",mode).replace("BIND",f"{kind} old={prefix}source[0];")
        for label,source,error in [
            ("before",base,None),
            ("after",base.replace('raise Stopped','seq.clear();raise Stopped'),"does not prove preservation"),
            ("unannotated",base.replace(" preserves_on(Stopped)",""),"CLY2101")]:
            path=work/("unary-"+label+"-"+style+".clyth");path.write_text(source)
            exe=path.with_suffix("");r=run(c,"build",path,"-o",exe,reject=error)
            if error:path.with_suffix(".log").write_text(r.stderr)
            else:
                run(exe);code=hashlib.sha256(native_text(exe)).hexdigest()
                if unary_code is not None:assert code==unary_code
                unary_code=code
            unary[label+"/"+style]=error or 0
    # An unchanged native ABI is insufficient when an exported callback
    # changes its exceptional guarantee. Rebuild forwarders in dependency order.
    old=work/"old";old.mkdir(exist_ok=True)
    for n in ("actions","forwarding","final"):
        objfile=work/(n+".cmod");(old/objfile.name).write_bytes(objfile.read_bytes())
    def revised(name,source,bindings):
        p=work/("revision-"+name+".clyth");p.write_text(source);out=p.with_suffix(".cmod")
        run(c,"build-module",p,"--name",name,*bindings,"-o",out);return out
    late=EARLY.replace("VisitError.Early","VisitError.Late")
    changed=revised("actions",ACTIONS.replace(EARLY,late),args[:2])
    modern=args[:2]+["--module","actions="+str(changed)]
    example=work/"early-full.clyth"
    stale=run(c,"build",example,*modern,*args[4:],"-o",work/"stale-contract",reject="mismatched")
    (work/"incremental-stale.log").write_text(stale.stderr+stale.stdout)
    probe=work/"weak-to-strong.clyth";probe.write_text(FORWARD)
    failure=run(c,"build-module",probe,"--name","forwarding",*modern,"-o",work/"weak.cmod",reject="callback contract mismatch")
    (work/"weak-to-strong.log").write_text(failure.stderr)
    fwd=revised("forwarding",FORWARD.replace(EARLY,late),modern)
    modern+=["--module","forwarding="+str(fwd)]
    stale=run(c,"build",example,*modern,*args[6:],"-o",work/"stale-second-hop",reject="mismatched")
    (work/"incremental-second-hop.log").write_text(stale.stderr+stale.stdout)
    fin=revised("final",LAST.replace(EARLY,late),modern)
    modern+=["--module","final="+str(fin)]
    # before() can still satisfy the revised target type, but an indirect
    # caller no longer has its old Early guarantee.
    invalid=run(c,"build",example,*modern,"-o",work/"old-read",reject="CLY2101")
    (work/"incremental-old-read.log").write_text(invalid.stderr)
    fresh=work/"revised-read.clyth";fresh.write_text(example.read_text().replace("catch (VisitError.Early e)","catch (VisitError.Late e)").replace("deliver(primary,other,before)","deliver(primary,other,nowLate)").replace("int32 measured",f'void nowLate({ARGS}) {{right[0].seen=7; raise VisitError.Late("early");}}\nint32 measured'))
    run(c,"build",fresh,*modern,"-o",fresh.with_suffix(""));run(fresh.with_suffix(""))
    changed_body=revised("actions",ACTIONS.replace('raise VisitError.Early("early");','right.clear(); raise VisitError.Early("early");'),args[:2])
    stale=run(c,"build",example,*args[:2],"--module","actions="+str(changed_body),*args[4:],"-o",work/"stale-body",reject="mismatched")
    (work/"incremental-body.log").write_text(stale.stderr+stale.stdout)
    new_bindings=args[:2]+["--module","actions="+str(changed_body)]
    for name,source in (("forwarding",FORWARD),("final",LAST)):
        unit=revised(name,source,new_bindings);new_bindings+=["--module",name+"="+str(unit)]
    false_body=run(c,"build",example,*new_bindings,"-o",work/"false-target",reject="does not prove preservation")
    (work/"incremental-rebuilt-body.log").write_text(false_body.stderr)
    # Prove that an indirect argument cannot be retained, recursively reentered,
    # or replaced by an unchecked native symbol.
    for label,src,msg in [
        ("retained",f"import readings\nstruct Keep {{ {EARLY} later; }}","callback"),
        ("cross-thread",f"import readings\nclythroutine later({EARLY} cb) -> int32 {{return 0;}}","thread boundary"),
        ("unchecked-native","extern C void foreignVisit(int32* target);","trusted declaration outside"),
        ("reentry",f"import readings\nimport actions\nvoid recursive({ARGS}) {{ dispatch(left,right,recursive); }}","does not prove preservation"),
        ("strengthen",f"import readings\nimport actions\nvoid unsafeForward({ARGS},{RIGHT} cb) {{dispatch(left,right,cb);}}","callback contract mismatch"),
    ]:
        p=work/(label+".clyth");p.write_text(src)
        invalid=run(c,"build-module",p,"--name",label.replace("-","_"),*args[:4],"-o",p.with_suffix(".cmod"),reject=msg)
        p.with_suffix(".log").write_text(invalid.stderr)
    selected={}
    branch_text={}
    choices="if (flip) { one=other; two=primary; } else { one=primary; two=other; }"
    selection_cases={
        "selected-early": ("try { deliver(one,two,before); return 0; } catch(VisitError.Early e){return b.value+b.seen;}", (12,0)),
        "selected-normal-stale": ("deliver(one,two,before); return a.value;", "CLY2101"),
        "selected-late-stale": ("try { deliver(one,two,after);return 0;} catch(VisitError.Late e){return b.value;}", "CLY2101"),
        "same-selected-early": ("try { deliver(one,one,before); return 0;} catch(VisitError.Early e){return a.value+a.seen;}", (48,0)),
    }
    for style,mode,_,prefix in STYLES:
        typ="view<Vector<Reading>>" if style=="full" else "Vector<Reading>"
        row="view<Reading>" if style=="full" else "Reading"
        src=PROGRAM.replace("MODE",mode).replace("import forwarding","import forwarding\nimport final").replace("int32 decode()","int32 decode(bool flip)")
        src=src.replace("BIND_A",f"{row} a={prefix}primary[0];").replace("BIND_B",f"{row} b={prefix}other[0];")
        start=f"{typ} one={prefix}primary; {typ} two={prefix}other; "+choices
        for name,(body,expected) in selection_cases.items():
            p=work/(name+"-"+style+".clyth");exe=p.with_suffix("");ir=p.with_suffix(".ll")
            entry="return 0;"
            if isinstance(expected,tuple):entry=f"if(decode(false)!={expected[0]}){{return 1;}}return decode(true)-{expected[1]};"
            p.write_text(src.replace("BODY",start+" "+body).replace("return decode()-EXPECTED;",entry))
            r=run(c,"build",p,*args,"--emit-llvm",ir,"-o",exe,reject=expected if isinstance(expected,str) else None)
            if isinstance(expected,str):
                assert "Backing lifetime ended here" in r.stderr;p.with_suffix(".log").write_text(r.stderr)
            else:
                run(exe);aud=p.with_suffix(".audit");build_audit(run,sdk,ir,objects,2,aud);run(aud)
                digest=hashlib.sha256(native_text(exe)).hexdigest();assert branch_text.setdefault(name,digest)==digest
            selected[name+"/"+style]=expected
    # The same immutable boolean selects the directory and guards the later
    # read. The independent expected values catch selecting the wrong object.
    correlation={}
    guarded_native={}
    safe="if(flip){return b.value;}return a.value;"
    wrong="if(!flip){return b.value;}return a.value;"
    normal="relay(trigger,chosen,before);"
    late="try{relay(trigger,chosen,after);return 90;}catch(VisitError.Late e){"
    parent=late.replace("VisitError.Late e","Exception e")
    branches="if(flip){chosen=primary;}else{chosen=other;}"
    opposite="if(!flip){chosen=other;}else{chosen=primary;}"
    for style,mode,row,prefix in STYLES:
        v="view<Vector<Reading>>" if style=="full" else "Vector<Reading>"
        base=PROGRAM.replace("MODE",mode).replace("int32 decode()","int32 decode(bool flip)")
        base=base.replace("BIND_A",f"{row} a={prefix}primary[0];").replace("BIND_B",f"{row} b={prefix}other[0];")
        base=base.replace("return decode()-EXPECTED;","if(decode(true)!=5){return 1;}return decode(false)-41;")
        for name,select,flow,error in [
            ("preserved",branches,normal+safe,None),
            ("other-polarity",opposite,normal+safe,None),
            ("wrong-owner",branches,normal+wrong,"CLY2101"),
            ("changed-flag",branches,normal+"flip=!flip;"+safe,"CLY2101"),
            ("catch-preserved",branches,late+safe+"}",None),
            ("catch-stale",branches,late+wrong+"}","CLY2101"),
            ("catch-all-preserved",opposite,parent+safe+"}",None),
            ("catch-all-stale",opposite,parent+wrong+"}","CLY2101"),
            ("unconditional",branches,normal+"return b.value;","CLY2101"),
            ("both-can-clear",branches,normal+"relay(trigger,other,before);"+safe,"CLY2101")]:
            path=work/("correlation-"+name+"-"+style+".clyth")
            body=f"{v} chosen={prefix}other; "+select+" Vector<Reading> trigger=new Vector<Reading>();trigger.push(new Reading());"+flow
            path.write_text(base.replace("BODY",body));exe=path.with_suffix("")
            result=run(c,"build",path,*args,"-o",exe,reject=error)
            if error:
                assert "Backing lifetime ended here" in result.stderr
                path.with_suffix(".log").write_text(result.stderr)
            else:
                run(exe);digest=hashlib.sha256(native_text(exe)).hexdigest()
                assert guarded_native.setdefault(name,digest)==digest
            correlation[name+"/"+style]=error or [5,41]
    managed=qualify_managed(run,c,sdk,work/'managed',STYLES)
    collections=qualify_collections(run,c,work/'collections',STYLES)
    hooks=qualify_hook_readers(run,c,work/"hooks",STYLES)
    loops=qualify_loops(run,c,work/'loops',args,STYLES)
    transfers=qualify_transfer(run,c,sdk,work/'transfers',STYLES)
    codegen=qualify_codegen(run,c,sdk,work/'codegen',EVENTS,ACTIONS,FORWARD,LAST,args)
    data={'correlation':correlation,'guarded_native':guarded_native,'unary':unary,'codegen':codegen,'cases':results,'native_text':texts,'selected':selected,'managed':managed,'collections':collections,
          'hooks':hooks,'loops':loops,'transfers':transfers,'incremental':['stale contract','stale second hop','old read rejected',
          'revised read passed','stale body','rebuilt false target'],'boundaries':['retained','cross-thread','unchecked-native','reentry','strengthen']}
    (work/'results.json').write_text(json.dumps(data,indent=2)+'\n')
    total=len(results)+len(selected)+len(unary)+len(correlation)+sum(len(x['cases']) for x in (managed,collections,hooks,loops,transfers))
    print(f"{total} typed callback, managed collection, loop and transfer decisions passed.")
if __name__=='__main__':
    qualify(*sys.argv[1:])
