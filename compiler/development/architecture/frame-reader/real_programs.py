# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build complete SDK examples with the candidate and compare their observable results."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from borrow_probes import native_text
from captured_fields import qualify_captured_fields, qualify_field_origins, qualify_guarded_fields, qualify_field_code
from borrowed_visitor import qualify_borrowed_visitors
from collection_exit_contracts import qualify_table_key_borrows
from exit_contracts import STYLES
from extracted_fields import qualify_extracted_fields
from invoice_workload import qualify_invoice
from managed_observers import qualify_managed_observers
from owned_handler_cleanup import qualify_owned_cleanup
from nested_handler_cleanup import qualify_nested_cleanup
from branch_cleanup import qualify_branch_cleanup
from compiler_tokens import qualify_compiler_tokens
from terminal_release import qualify_terminal_release
from routine_borrows import qualify_routines

ROOT=Path(__file__).resolve().parents[4]

def digest(data):
    return hashlib.sha256(data).hexdigest()

def qualify(sdk, work):
    work.mkdir(exist_ok=True,parents=True)
    env=dict(os.environ,TMPDIR=str(work))
    for part in ('local','global'):
        env.setdefault('ZIG_'+part.upper()+'_CACHE_DIR',str(work/('zig-'+part)))
    compiler=sdk/'bin/clythc'
    def run(*argv,reject=None):
        process=subprocess.run(argv,cwd=work,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        if reject:
            diagnostic=process.stderr.decode(errors='replace')
            assert process.returncode and reject in diagnostic,(argv,reject,diagnostic)
            return subprocess.CompletedProcess(argv,process.returncode,process.stdout.decode(),diagnostic)
        if process.returncode:
            raise RuntimeError(f'{argv}: exit {process.returncode}\n'+process.stderr.decode(errors='replace'))
        return process
    evidence={};code={}
    def source(relative,mode):
        data=(ROOT/relative).read_bytes()
        return (b'' if mode is None else f'module-semantics: {mode}-by-default\n'.encode())+data
    def program(label,relative,mode,bindings=()):
        path=work/(label+'.clyth');path.write_bytes(source(relative,mode));exe=path.with_suffix('')
        run(compiler,'build',path,*bindings,'-o',exe)
        observed=run(exe)
        assert not observed.stdout and not observed.stderr,(label,observed)
        text=digest(native_text(exe));assert code.setdefault(relative,text)==text,(label,text,code)
        evidence[label]={'source':relative,'source_sha256':digest((ROOT/relative).read_bytes()),
                         'mode':mode or 'unconfigured','exit':0,'native_text_sha256':text}
    for mode in (None,'copy','share'):
        suffix=mode or 'unconfigured'
        program('cdb-'+suffix,'examples/cdb-workshop/native.clyth',mode)
        program('arrays-'+suffix,'examples/array-types/main.clyth',mode)
    invoice=qualify_invoice(run,compiler,sdk,work/"invoice-workshop")
    (work/"invoice-workshop.json").write_text(json.dumps(invoice,indent=2)+"\n")
    print("The published CDB workshop passed in six builds with 24 audited executions and six stale-read controls.")
    value_source='compiler/development/architecture/frame-reader/value-assignment.clyth'
    for mode in ('copy','share'):
        program('value-assignment-'+mode,value_source,mode)
    for library_mode in ('copy','share'):
        path=work/('configuration-'+library_mode+'.clyth')
        path.write_bytes(source('examples/project-config/config/configuration.clyth',library_mode))
        unit=path.with_suffix('.cmod')
        run(compiler,'build-module',path,'--name','config','-o',unit)
        for mode in ('copy','share'):
            program('configuration-'+library_mode+'-'+mode,'examples/project-config/main.clyth',mode,
                    ['--module','config='+str(unit)])
    # A value-copy hook and an external destructor counter make both a hidden
    # copy and a missing release observable across a real module boundary.
    value_type=(ROOT/'tests/conformance/copy-hook.clyth').read_text().split('int32 main()')[0]
    counts={}
    text_hash=None
    for lib_mode in ('copy','share'):
        path=work/('value-api-'+lib_mode+'.clyth')
        api='module-semantics: '+lib_mode+'-by-default\n'+value_type
        param='Value' if lib_mode=='share' else 'view<Value>'
        path.write_text(api+'int32 touch('+param+' v){v.tag=41;return v.tag;}\n'
                        'int32 made(){return constructed;}int32 freed(){return destroyed;}\n')
        unit=path.with_suffix('.cmod')
        run(compiler,'build-module',path,'--name','value_api','-o',unit)
        if lib_mode=='copy':
            rejected=work/('owning-parameter-'+lib_mode+'.clyth')
            rejected.write_text(api+'int32 touch(Value item){item.tag=31;return item.tag;}')
            result=run(compiler,'build-module',rejected,'--name','unsupported','-o',rejected.with_suffix('.cmod'),
                       reject='use view<T>')
            rejected.with_suffix('.log').write_text(result.stderr)
        for spelling,caller_mode,_,prefix in STYLES:
            app=work/('explicit-copy-call-'+lib_mode+'-'+spelling)
            kind='view<Value>' if spelling=='full' else 'Value'
            app.with_suffix('.clyth').write_text(f"""module-semantics: {caller_mode}-by-default
import value_api
int32 exercise(){{
    Value owner=new Value();{kind} alias={prefix}owner;
    Value independent=owner.deepCopy();int32 written=touch(independent);
    if(written!=41 || owner.tag!=13 || alias.tag!=13 || made()!=2 || freed()!=0){{return 1;}}
    int32 second=touch(alias);if(second!=41 || owner.tag!=41 || made()!=2){{return 2;}}
    independent=null;if(freed()!=1){{return 3;}}return 0;
}}
int32 main(){{int32 value=exercise();if(value!=0){{return value;}}
    if(made()!=2 || freed()!=2){{return 4;}}return 0;}}
""")
            run(compiler,'build',app.with_suffix('.clyth'),'--module','value_api='+str(unit),'-o',app)
            run(app)
            current=digest(native_text(app))
            assert text_hash is None or text_hash==current
            text_hash=current
            counts[app.name]={'constructed':2,'destroyed':2}
    (work/'copy-hook.json').write_text(json.dumps({'observations':counts,'native_text':text_hash,
        'plain_formal_rejected':['copy'], 'plain_formal_borrowed':['share']},indent=2)+'\n')
    generic=(ROOT/'tests/conformance/generic-copy.clyth').read_text()
    library,application=generic.split('int32 main()')
    generic_results={};generic_text=None
    for library_mode in ('copy','share'):
        unit=work/('boxes-'+library_mode+'.cmod')
        path=unit.with_suffix('.clyth')
        path.write_text('module-semantics: '+library_mode+'-by-default\n'+library)
        run(compiler,'build-module',path,'--name','boxes','-o',unit)
        for style,mode,_,prefix in STYLES:
            def declaration(kind):
                return 'view<'+kind+'>' if style=='full' else kind
            body=application.replace('Box<int32> copy = number;',declaration('Box<int32>')+' copy='+prefix+'number;')
            body=body.replace('!= 14','!= 22').replace('view<Box<vector<int32>>> v = borrow',
                          declaration('Box<vector<int32>>')+' v='+prefix+'borrow')
            for outcome in ('observe','expire'):
                app=work/('generic-'+library_mode+'-'+style+'-'+outcome)
                content=body if outcome=='observe' else body.replace('v.data[0] = 32;','other=null;v.data[0]=32;')
                source_file=app.with_suffix('.clyth')
                source_file.write_text('module-semantics: '+mode+'-by-default\nimport boxes\nint32 main()'+content)
                result=run(compiler,'build',source_file,'--module','boxes='+str(unit),'-o',app,
                           reject=None if outcome=='observe' else 'CLY2101')
                if outcome=='observe':
                    run(app);h=digest(native_text(app))
                    if generic_text is not None:assert h==generic_text
                    generic_text=h
                else:
                    assert 'Backing lifetime ended here' in result.stderr
                    app.with_suffix('.log').write_text(result.stderr)
                generic_results[app.name]=0 if outcome=='observe' else 'CLY2101'
    (work/'generics.json').write_text(json.dumps({'cases':generic_results,'native_text':generic_text},indent=2)+'\n')
    routines=qualify_routines(run,compiler,work/'routines',STYLES)
    (work/'routines.json').write_text(json.dumps(routines,indent=2)+'\n')
    tokens=qualify_compiler_tokens(run,compiler,work/"compiler-tokens")
    (work/"compiler-tokens.json").write_text(json.dumps(tokens,indent=2)+"\n")
    print("The published generic-token scanner passed six equivalent borrows, six stale calls and four plain assignments.")
    tables=qualify_table_key_borrows(run,compiler,work/"table-keys",STYLES)
    (work/"table-keys.json").write_text(json.dumps(tables,indent=2)+"\n")
    print(f"{len(tables['cases'])} borrowed key cases passed on the shipped Map and Set APIs.")
    observers=qualify_borrowed_visitors(run,compiler,work/"borrowed-visitors",STYLES)
    (work/"borrowed-visitors.json").write_text(json.dumps(observers,indent=2)+"\n")
    managed=qualify_managed_observers(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"managed-observers.json").write_text(json.dumps(managed,indent=2)+"\n")
    owned=qualify_owned_cleanup(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"owned-handler-cleanup.json").write_text(json.dumps(owned,indent=2)+"\n")
    print(f"{len(owned['cases'])} managed-owner decisions, {owned['audited_exits']} audited exits "
          f"and {owned['allocation_failures']} allocation failures passed.")
    nested=qualify_nested_cleanup(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"nested-handler-cleanup.json").write_text(json.dumps(nested,indent=2)+"\n")
    print(f"{len(nested['cases'])} nested-loop decisions, {nested['audited_programs']} audited runs, "
          f"{nested['audited_records']} observed record lifetimes and {nested['injected_exits']} injected exits passed.")
    branched=qualify_branch_cleanup(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"branch-handler-cleanup.json").write_text(json.dumps(branched,indent=2)+"\n")
    print(f"{len(branched['cases'])} enclosing-branch decisions, {branched['audited_lifetimes']} checked record lifetimes, "
          f"{branched['peer_lifetimes']} additional peer lifetimes and {branched['ordered_pairs']} verified destruction orders passed.")
    terminal=qualify_terminal_release(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"terminal-handler-release.json").write_text(json.dumps(terminal,indent=2)+"\n")
    print(f"{len(terminal['cases'])} nested-return decisions, {terminal['audited_lifetimes']} record lifetimes, "
          f"{terminal['additional_failed_allocations']} allocation failures and {len(terminal['simple_returns']['cases'])} boolean/void builds passed.")
    fields=qualify_captured_fields(run,compiler,sdk,work/"managed-observers",STYLES,[style[0] for style in STYLES])
    (work/"captured-fields.json").write_text(json.dumps(fields,indent=2)+"\n")
    origins=qualify_field_origins(run,compiler,sdk,work/"managed-observers",STYLES)
    guarded=qualify_guarded_fields(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"captured-origins.json").write_text(json.dumps(origins,indent=2)+"\n")
    access=qualify_field_code(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"captured-code.json").write_text(json.dumps(access,indent=2)+"\n")
    (work/"guarded-fields.json").write_text(json.dumps(guarded,indent=2)+"\n")
    extracted=qualify_extracted_fields(run,compiler,sdk,work/"managed-observers",STYLES)
    (work/"extracted-fields.json").write_text(json.dumps(extracted,indent=2)+"\n")
    print(f"{len(extracted['cases'])} wrapper release decisions, {extracted['audited_runs']} cleanup audits, "
          f"and {extracted['injected_failures']} injected allocation failures passed.")
    print(f"{len(origins['cases'])} two-argument decisions and {len(guarded['cases'])} guarded-field decisions passed.")
    print(f"{len(fields['cases'])} captured-field decisions and {fields['audited_runs']} cleanup audits passed.")
    print(f"{len(managed['cases'])} managed observer decisions and {managed['audited_runs']} cleanup audits passed.")
    print(f"{len(observers['cases'])} separately compiled borrowed-vector cases passed.")
    print(f"{len(generic_results)} generic cases and {len(routines['cases'])} native routine cases passed.")
    (work/'results.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(f'{len(evidence)} whole-program builds passed. Machine code matched within each workload.')
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sdk',type=Path);parser.add_argument('work',type=Path)
    args=parser.parse_args();qualify(args.sdk.resolve(),args.work.resolve())
