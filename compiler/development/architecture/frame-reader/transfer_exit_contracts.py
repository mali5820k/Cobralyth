# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Probe the commit point in a consuming call, using the real conformance workload."""
import hashlib
import os
from pathlib import Path
import subprocess
from borrow_probes import native_text

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[3]/'tests/conformance/consume-commit.clyth'

def audit_transfers(run,sdk,ir,normal,detached='F'):
    """Observe both push commit points, and the actual child destruction order."""
    llvm=ir.read_text()
    call='call void @d_push(ptr %d,ptr %item)'
    assert llvm.count(call)==1
    audit=ir.with_suffix('.audit.ll')
    audit.write_text(llvm.replace(call,'call void @transfer_push(ptr %d,ptr %item)').replace('@free(', '@transfer_free(')+'\ndeclare void @transfer_push(ptr,ptr)\n')
    lib=sdk/'lib';binary=ir.with_suffix('.audit')
    run(sdk/'libexec/zig-c.sh','-Wno-override-module',audit,lib/'platform.o',lib/'standard.o',HERE/'transfer-exit-audit.c',lib/'allocator.o','-Wl,--gc-sections','-o',binary)
    outcomes={}
    for fail,expected in ((0,normal),(1,'F'),(2,detached)):
        result=subprocess.run([binary],env=dict(os.environ,CLYTH_TEST_FAIL_AT=str(fail)),capture_output=True,text=True,timeout=8)
        assert result.returncode==0 and result.stdout==expected,(ir,fail,result)
        assert result.stderr==f'{1 if fail==1 else 2} pushes, child buffer then descriptor released once\n'
        outcomes[fail]=result.stdout
    return outcomes

def qualify_transfer(run,compiler,sdk,work,styles):
    work.mkdir(exist_ok=True)
    source=BASE.read_text().replace('int32 main()', 'int32 moveChild(bool stop)').replace('    second.clear();','    if(stop){raise Stage.Done("committed");}\n    second.clear();')
    results={};text={}
    for style,mode,_,prefix in styles:
        src='module-semantics: '+mode+'-by-default\nexception Stage { Done }\n'+source
        # push is a consuming operation with a borrowed return in either mode.
        # Both 'prior' and 'found' are borrowed by each spelling.
        for name in ('prior','found'):
            src=src.replace('view<vector<int32>> '+name+' = ',('view<vector<int32>>' if style=='full' else 'vector<int32>')+' '+name+' = '+prefix)
        for label,stop,want in [('normal','false','N'),('unwind','true','U')]:
            p=work/(label+'-'+style+'.clyth')
            p.write_text(src+'\nint32 main(){try {int32 code=moveChild('+stop+');if(code!=0){return code;} emitByte(78);}catch(Stage.Done e){emitByte(85);}catch(Exception.RuntimeException.NativeFailure e){emitByte(70);}return 0;}\n')
            exe=p.with_suffix('');ir=p.with_suffix('.ll')
            run(compiler,'build',p,'--emit-llvm',ir,'-o',exe);assert run(exe).stdout==want
            h=hashlib.sha256(native_text(exe)).hexdigest();assert text.setdefault(label,h)==h
            for fail,output in audit_transfers(run,sdk,ir,want).items():
                results[f'{label}/{style}/{fail}']=output
        # The same alias really is expired once the *destination* drops its child.
        stale=work/('stale-'+style+'.clyth')
        stale.write_text(src.replace('second.clear();','second.clear();return prior[0];')+'\nint32 main(){return moveChild(false);}')
        bad=run(compiler,'build',stale,'-o',stale.with_suffix(''),reject='CLY2101')
        stale.with_suffix('.log').write_text(bad.stderr);results['stale/'+style]='CLY2101'
        # The handler and the old element view live in the same activation.
        # Returning from the handler preserves the separate successful predecessor.
        binding=('view<Vector<int32>>' if style=='full' else 'Vector<int32>')+' old='+prefix+'first[0];'
        template='module-semantics: '+mode+'-by-default\n'+"""int32 moveOne(){
    Vector<Vector<int32>> first=new Vector<Vector<int32>>();
    Vector<Vector<int32>> second=new Vector<Vector<int32>>();
    Vector<int32> child=[10];Vector<int32> independent=[42];
    first.push(child);BIND
    try { second.push(first.transfer(0)); }
    catch(Exception.RuntimeException.NativeFailure e){HANDLER}
    BODY
}
int32 main(){try {int32 result=moveOne();if(result==10){emitByte(78);}else {
    if(result!=42){return 11;} emitByte(68);}
}catch(Exception.RuntimeException.NativeFailure e){emitByte(70);}return 0;}
"""
        for label,handler,body,error in [
            ('local-commit','return independent[0]+first.size()+second.size();','return old[0];',None),
            ('local-stale','return old[0];','return old[0];','CLY2101'),
            ('local-join','','return old[0];','CLY2101'),
            ('local-side-effect','second.clear();return 42;','return old[0];','control-flow scope'),
        ]:
            path=work/(label+'-'+style+'.clyth');ir=path.with_suffix('.ll');app=path.with_suffix('')
            path.write_text(template.replace('BIND',binding).replace('HANDLER',handler).replace('BODY',body))
            result=run(compiler,'build',path,'--emit-llvm',ir,'-o',app,reject=error)
            if error:
                if error=='CLY2101':assert "'old'" in result.stderr and 'Backing lifetime ended here' in result.stderr
                path.with_suffix('.log').write_text(result.stderr);results[label+'/'+style]=error
            else:
                assert run(app).stdout=='N'
                h=hashlib.sha256(native_text(app)).hexdigest();assert text.setdefault(label,h)==h
                for fail,output in audit_transfers(run,sdk,ir,'N','D').items():
                    results[f'{label}/{style}/{fail}']=output
    return {'cases':results,'native_text':text}
