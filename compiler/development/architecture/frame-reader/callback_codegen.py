# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare actual instructions and relocations with the identical unannotated module."""
import hashlib
from pathlib import Path
import re
import subprocess
from borrow_probes import native_text

def module_instructions(obj):
    """Capture instructions and check what every relocated literal actually denotes."""
    listing=subprocess.check_output(['objdump','-h',obj],text=True)
    records={};literals={}
    def literal(match):
        name=match.group()
        if name not in literals:
            # IDs are source token offsets. Check the actual bytes and
            # forbid nested relocations before comparing by content.
            data=native_text(obj,name)
            assert "RELOCATION RECORDS" not in subprocess.check_output(["objdump","-r","-j",name,obj],text=True)
            literals[name]="literal{"+data.hex()+"}"
        return literals[name]
    for section in re.findall(r'^\s*\d+\s+(\.text\.\S+)\s+',listing,re.M):
        blob=native_text(obj,section)
        disasm=subprocess.check_output(['objdump','-dr','--section='+section,obj],text=True).split('Disassembly of section ',1)[1]
        disasm=re.sub(r'\.rodata\.\.Llit[0-9]+',literal,disasm)
        records[section]={'bytes':len(blob),'sha256':hashlib.sha256(blob).hexdigest(),
                          'disassembly':disasm}
    return records

def qualify_codegen(run,compiler,sdk,work,events,actions,forward,last,source_args):
    work.mkdir(exist_ok=True)
    bounded=' preserves_on(VisitError.Early)'
    bindings=[];sections={}
    for (name,src),original in zip((('readings',events),('actions',actions),('forwarding',forward),('final',last)),source_args[1::2]):
        path=work/(name+'.clyth');path.write_text(src.replace(bounded,''))
        unit=path.with_suffix('.cmod');run(compiler,'build-module',path,'--name',name,*bindings,'-o',unit)
        bindings+=['--module',name+'='+str(unit)]
        proven=Path(original.split('=',1)[1])
        outputs=[]
        for label,archive in [('contract',proven),('control',unit)]:
            obj=work/(name+'-'+label+'.o')
            obj.write_bytes(subprocess.check_output(['ar','p',archive,'unit.o']))
            outputs.append(module_instructions(obj))
        assert outputs[0]==outputs[1],name
        sections.update(outputs[0])
    symbol='.text.k.status.actions.dispatch'
    assert symbol in sections and len(sections)>12
    # Compare the indirect ABI entry against a hand-written native forwarding call.
    reference=work/'reference.c'
    reference.write_text('_Bool reference(void *a,void *b,_Bool (*f)(void*,void*)){return f(a,b);}\n')
    out=work/'reference.o'
    run(sdk/'libexec/zig-c.sh','-O2','-ffunction-sections','-c',reference,'-o',out)
    default_control=native_text(out,'.text.reference')
    (work/'reference-default.asm').write_text(run('objdump','-dr','--section=.text.reference',out).stdout)
    # Zig's C frontend normally emits a frame pointer for this wrapper.
    # Match the frame policy used for the Clyth LLVM unit as a second control.
    run(sdk/'libexec/zig-c.sh','-O2','-fomit-frame-pointer','-ffunction-sections','-c',reference,'-o',out)
    control=native_text(out,'.text.reference')
    assert hashlib.sha256(control).hexdigest()==sections[symbol]['sha256']
    (work/'dispatch.asm').write_text(sections[symbol]['disassembly'])
    (work/'forwarding.asm').write_text(''.join(s['disassembly'] for s in sections.values()))
    return {'identical_sections':len(sections),'same_relocation_targets_by_content':True,'reference_bytes':control.hex(),'c_default_frame_bytes':default_control.hex(),
            'reference_symbol':symbol,'sections':{k:{'bytes':v['bytes'],'sha256':v['sha256']} for k,v in sections.items()}}
