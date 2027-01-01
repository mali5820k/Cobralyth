# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run the published compiler's generic-argument scanner over mutable token indices."""
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from borrow_probes import native_text


def qualify_compiler_tokens(run,compiler,work):
    root=Path(__file__).resolve().parents[4]
    frontend=root/'compiler/selfhost/specialize.clyth'
    source=frontend.read_text()
    start=source.index('int32 closeAngle(')
    implementation=source[start:source.index('int32 findTemplates()',start)]
    # Exercise the real spelling in the invoice workshop. Only the token table
    # and the diagnostic boundary are supplied by this test.
    workshop=(root/'examples/cdb-workshop/invoice.clyth').read_text()
    spelling=re.search(r'view<Vector<int32>>(?= parts)',workshop)[0]
    tokens=re.findall(r'\w+|[<>]',spelling)
    assert tokens==['view','<','Vector','<','int32','>','>']
    kinds=[ord(t) if t in ('<','>') else 1 for t in tokens]
    work.mkdir(parents=True,exist_ok=True)
    cases={};bad={};copies={};sections=set()
    for mode,flag in [('copy','C'),('share','S')]:
        archive=work/f'token-scan-{mode}.cmod'
        with TemporaryDirectory(dir=work) as directory:
            helper=Path(directory)/'token_scan.clyth'
            helper.write_text('module-semantics: '+mode+'-by-default\n'
                +'exception Syntax { Unterminated }\nvector<int32> kinds=new vector<int32>();\n'
                +'void addKind(int32 k){kinds.push(k);}\n'
                +'int32 error(string message){raise Syntax.Unterminated(message);}\n'+implementation)
            run(compiler,'build-module',helper,'--name','token_scan','-o',archive)
        assert not helper.exists()
        info=run('ar','p',archive,'module.bind').stdout
        if isinstance(info,bytes):info=info.decode()
        assert info.splitlines()[0].split()[-1]==flag
        for style,caller,binding in [
                ('implicit','share','Vector<int32> ids=source;'),
                ('short','copy','Vector<int32> ids=view source;'),
                ('full','copy','view<Vector<int32>> ids=source;')]:
            base='module-semantics: '+caller+'-by-default\nimport token_scan\nint32 main(){\n'
            base+=''.join(f'addKind({k});' for k in kinds)+'Vector<int32> source=[0,1,2,3,4,5,6];'+binding
            using=['--module','token_scan='+str(archive)]
            path=work/f'{mode}-{style}.clyth';exe=path.with_suffix('')
            path.write_text(base+'Vector<int32> saved=source.deepCopy();if(closeAngle(ids,2,7)!=6){return 91;}'
                +'ids[3]=2;if(closeAngle(source,2,7)!=5){return 92;}if(closeAngle(saved,2,7)!=6){return 93;}'
                +'ids[5]=2;ids[6]=2;try{int32 pos=closeAngle(ids,2,7);return 94;}'
                +'catch(Syntax.Unterminated e){if(e.message!="unterminated generic argument list"){return 95;}}'
                +'emitText("6 5 6 unterminated\\n");return 0;}')
            run(compiler,'build',path,*using,'-o',exe)
            result=run(exe).stdout;assert result in (b'6 5 6 unterminated\n','6 5 6 unterminated\n')
            h=sha256(native_text(exe)).hexdigest();sections.add(h);cases[mode+'/'+style]=h
            neg=work/f'{mode}-{style}-released.clyth'
            neg.write_text(base+'source=null;return closeAngle(ids,2,7);}')
            refusal=run(compiler,'build',neg,*using,'-o',neg.with_suffix(''),reject='CLY2101')
            assert 'ids' in refusal.stderr and 'Backing lifetime ended here' in refusal.stderr
            neg.with_suffix('.log').write_text(refusal.stderr);bad[mode+'/'+style]='CLY2101'
        for caller,expected in [('share',5),('copy',6)]:
            src=work/f'{mode}-{caller}-assignment.clyth'; app=src.with_suffix('')
            src.write_text('module-semantics: '+caller+'-by-default\nimport token_scan\nint32 main(){'+
                ''.join(f'addKind({k});' for k in kinds)+'Vector<int32> source=[0,1,2,3,4,5,6];'
                +'Vector<int32> ids=source;ids[3]=2;int32 pos=closeAngle(source,2,7);emitNumber(pos);return 0;}')
            run(compiler,'build',src,*using,'-o',app)
            got=run(app).stdout;assert got in (str(expected),str(expected).encode())
            copies[mode+'/'+caller]=expected
    assert len(sections)==1
    return {'published_function':'compiler/selfhost/specialize.clyth:closeAngle',
            'function_sha256':sha256(implementation.encode()).hexdigest(),'input_spelling':spelling,
            'expected':'6 5 6 unterminated','equivalent_borrows':cases,'rejections':bad,'plain_assignment':copies}
