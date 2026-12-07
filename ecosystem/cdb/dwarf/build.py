#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build a native debug companion with verified statement-boundary source locations."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import shutil
import tempfile

here=Path(__file__).resolve()
checkout=next((p/'dist/clythc' for p in here.parents if (p/'compiler/selfhost/sources.txt').is_file()),None)
default_compiler=next((p for p in [here.with_name('clythc'),checkout] if p and p.is_file()),shutil.which('clythc') or 'clythc')
MARK=re.compile(r'^  %r\d+ = add i32 0, (\d+)$')
FUNCTION=re.compile(r'^define .*?@([-\w.]+)\(.*\) [^{]*\{$')
PRIVATE_SITE=re.compile(rb'^(@lit\d+)(?= = private constant )|^(@(?:init|drop)\.site\.\d+\.\d+)(?= = private alias )', re.M)
IR_TOKEN=re.compile(rb'"[^"]*"|;[^\n]*|@[-$._a-zA-Z0-9]+')
def canonical(module):
    # llvm-as checks types, dominance and terminators. Compare the entire
    # normalized program, accounting for token indices in compiler-private names.
    bc=subprocess.run(['llvm-as','-o','-','-'],input=module.encode(),capture_output=True,check=True).stdout
    verified=subprocess.run(['opt','-S','-passes=verify','-discard-value-names','-o','-','-'],
                            input=bc,capture_output=True,check=True).stdout
    names={m[0]: b'\x00'+str(i).encode()+b'\x00' for i,m in enumerate(PRIVATE_SITE.finditer(verified))}
    # LLVM escapes embedded quotes. Match complete quoted strings and comments
    # before symbols so an application's literal bytes always compare verbatim.
    return IR_TOKEN.sub(lambda token: names.get(token[0],token[0]),verified)

def llvm_string(text):
    return ''.join(chr(x) if 32<=x<127 and x not in (34,92) else f'\\{x:02X}' for x in os.fsencode(text))

def decorate(probe_ir, original_ir, markers, source):
    stripped=[]; sites={}; functions={}; labels=set(); current=None
    lines=probe_ir.splitlines()
    ignored=set()
    locals_seen={}
    for i,line in enumerate(lines):
        if line.startswith('define '):
            current=i
            locals_seen={}
        slot=re.fullmatch(r'  (%\w+) = alloca i(1|8|16|32|64)',line)
        if slot:
            locals_seen[slot[1]]=int(slot[2])
        if i in ignored:
            continue
        marker=MARK.fullmatch(line)
        if marker and int(marker[1]) in markers:
            number,names,end=markers[int(marker[1])]
            if current is None or number in labels:raise ValueError('ambiguous source probe')
            witnesses=[]
            for offset,name in enumerate(names,1):
                load=re.fullmatch(r'  %r\d+ = load i(1|8|16|32|64),\s*ptr (%\w+)',lines[i+offset])
                if not load or locals_seen.get(load[2])!=int(load[1]):
                    raise ValueError(f'{name} at line {number} has no verified local integer storage')
                witnesses.append((name,int(load[1]),load[2]))
                ignored.add(i+offset)
            if names:
                last=i+len(names)+1
                closing=MARK.fullmatch(lines[last])
                if not closing or int(closing[1])!=end:
                    raise ValueError(f'line {number} produced extra instructions while reading watches')
                ignored.add(last)
            sites[i]=(number,witnesses);labels.add(number)
            aliases=functions.setdefault(current,[])
            aliases.extend(f"%cdb_watch_{i}_{j}" for j in range(len(witnesses)))
        else:
            stripped.append(line)
        if line=='}':current=None
    if labels!={item[0] for item in markers.values()}:
        raise ValueError('at least one location did not emit exactly one statement marker')
    reference=canonical(original_ir)
    if canonical('\n'.join(stripped)+'\n')!=reference:
        raise ValueError('Kite changed program IR around these probes; select fewer or different statement lines')
    if '!llvm.dbg.cu' in probe_ir or '!llvm.module.flags' in probe_ir:
        raise ValueError('this SDK already emits compilation-unit metadata; review the adapter')
    next_id=max([0]+[int(x) for x in re.findall(r'^!(\d+) = ',probe_ir,re.M)])+1
    definitions=[]
    def node(expression):
        nonlocal next_id
        result=f'!{next_id}';next_id+=1;definitions.append(result+' = '+expression);return result
    file=node(f'!DIFile(filename: "{llvm_string(source.name)}", directory: "{llvm_string(source.parent)}")')
    # Private language code identifies this producer without labeling Clyth as C.
    emission='FullDebug' if any(item[1] for item in markers.values()) else 'LineTablesOnly'
    cu=node(f'distinct !DICompileUnit(language: 32768, file: {file}, producer: "Clyth CDB statement probes", isOptimized: false, runtimeVersion: 0, emissionKind: {emission})')
    types=node('!{}');signature=node(f'!DISubroutineType(types: {types})')
    flags=[node('!{i32 2, !"Dwarf Version", i32 4}'),node('!{i32 2, !"Debug Info Version", i32 3}')]
    # Local assembler labels identify native activation boundaries without
    # relying on stack addresses, GDB frame formatting or guessed source lines.
    controls=[]
    site_functions={}
    def control_marker(action):
        symbol=f'__cdb_activation_{len(controls)}'
        controls.append(dict(symbol=symbol,function=sym,action=action))
        return f'  call void asm sideeffect ".local {symbol}\\0A{symbol}:\\0Anop", ""(), !dbg {unknown}'
    scope=None;unknown=None
    for i,line in enumerate(lines):
        if i in functions:
            m=FUNCTION.match(line)
            if not m:raise ValueError('unrecognized LLVM function declaration at a selected location')
            sym=m[1]
            scope=node(f'distinct !DISubprogram(name: "{sym}", linkageName: "{sym}", scope: {file}, file: {file}, line: 0, type: {signature}, scopeLine: 0, spFlags: DISPFlagDefinition, unit: {cu})')
            unknown=node(f'!DILocation(line: 0, scope: {scope})')
            lines[i]=line[:-1]+f'!dbg {scope} {{'
            if lines[i+1]!='entry:':
                raise ValueError('debug observations require a known function entry block')
            lines[i+1]+='\n'+control_marker('enter')
            if functions[i]:
                lines[i+1]+='\n'+'\n'.join(f'  {slot} = alloca ptr' for slot in functions[i])
        elif i in sites:
            number,witnesses=sites[i]
            site_functions[number]=sym
            region=scope
            if witnesses:
                region=node(f'distinct !DILexicalBlock(scope: {scope}, file: {file}, line: {number}, column: 1)')
            loc=node(f'!DILocation(line: {number}, column: 1, scope: {region})')
            marker=f'  call void asm sideeffect "nop", ""(), !dbg {loc}'
            for j,(name,bits,address) in enumerate(witnesses):
                datatype=node(f'!DIBasicType(name: "raw{bits}", size: {bits}, encoding: DW_ATE_unsigned)')
                variable=node(f'!DILocalVariable(name: "{name}", scope: {region}, file: {file}, line: {number}, type: {datatype})')
                alias=f'%cdb_watch_{i}_{j}'
                # Kite may allocate the source slot dynamically. Give DWARF a
                # fixed frame-relative pointer to the real slot at this stop.
                marker=(f'  store volatile ptr {address}, ptr {alias}\n'
                        f'    #dbg_declare(ptr {alias}, {variable}, !DIExpression(DW_OP_deref), {loc})\n'+marker)
            lines[i]=marker
        elif i in ignored:
            lines[i]=''
        elif scope and line.lstrip().startswith('ret '):
            lines[i]=control_marker('leave')+'\n'+line
        elif scope and re.search(r'\b(musttail|invoke|resume|callbr|catchswitch|cleanupret)\b',line):
            raise ValueError(f'unsupported native activation boundary in {sym}')
        elif line=='}': scope=None
        elif scope and 'call ' in line:
            lines[i]=f'{line}, !dbg {unknown}'
    lines.extend([f'!llvm.dbg.cu = !{{{cu}}}',f'!llvm.module.flags = !{{{", ".join(flags)}}}',*definitions])
    return '\n'.join(lines)+'\n',hashlib.sha256(reference).hexdigest(),controls,site_functions

def build(args):
    source=args.source.resolve(strict=True);exe=args.output.resolve();src=source.read_bytes()
    if source.suffix!='.clyth' or not source.is_file(): raise ValueError('select one Clyth source file')
    lines=src.splitlines(keepends=True); selected=sorted(set(args.line))
    watches={}
    for request in args.watch:
        match=re.fullmatch(r'([1-9][0-9]*):([A-Za-z_][A-Za-z0-9_]*)',request)
        if not match or int(match[1]) not in selected:
            raise ValueError('each --watch LINE:NAME needs a selected line')
        names=watches.setdefault(int(match[1]),[])
        if match[2] in names or len(names)>=32:
            raise ValueError('each selected line allows up to 32 distinct watches')
        names.append(match[2])
    for n in selected:
        if not 1<=n<=len(lines) or not lines[n-1].strip() or lines[n-1].lstrip().startswith((b'//',b'/*',b'}',b'#')):
            raise ValueError(f'line {n} must begin an executable statement')
    notice=Path(str(exe)+'.licenses.json');receipt=Path(str(exe)+'.cdb.json')
    if any(p.exists() or p.is_symlink() for p in (exe,notice,receipt)):
        raise ValueError('choose a new output name for this debug companion')
    bindings=[];modules=[]
    for binding in args.module:
        name,sep,path=binding.partition('=')
        if not sep:raise ValueError('module bindings require NAME=ARCHIVE')
        archive=Path(path).resolve(strict=True);modules.append(archive);bindings+=['--module',name+'='+str(archive)]
    cli=args.compiler.resolve(strict=True);sdk=cli.parents[1]
    with tempfile.TemporaryDirectory(dir=exe.parent) as td:
        d=Path(td)
        def run(*cmd,**kw):return subprocess.run(cmd,cwd=d,check=True,**kw)
        # The qualification and third-party notice are derived from the public
        # compiler accepting the real source and all the exact module archives.
        run(cli,'build',source,'--emit-llvm','original.ll','-o','reference',*bindings)
        original=(d/'original.ll').read_text()
        numbers={};value=1900000000
        occupied=set(re.findall(r'\b\d{10}\b',original))
        def fresh():
            nonlocal value
            while str(value) in occupied: value+=1
            if value>=2147483647:raise ValueError('no unused integer probe available')
            current=value;value+=1
            return current
        for n in selected:
            marker=fresh();names=watches.get(n,[]);end=fresh() if names else None
            numbers[marker]=(n,names,end)
            probe='; '.join([str(marker), *names, str(end)])+';' if names else f'{marker};'
            lines[n-1]=(probe+'\n').encode()+lines[n-1]
        modified=d/'instrumented.clyth';modified.write_bytes(b''.join(lines))
        run(cli,'emit-llvm',modified,'-o','marked.ll',*bindings)
        annotated,proof,controls,site_functions=decorate((d/'marked.ll').read_text(),original,numbers,source)
        (d/'debug.ll').write_text(annotated)
        run('llvm-as','debug.ll','-o','verified.bc')
        objects=[]
        for i,archive in enumerate(modules):
            obj=d/f'module-{i}.o'
            with obj.open('wb') as f:run('ar','p',archive,'unit.o',stdout=f)
            objects.append(obj)
        zig=run(sdk/'libexec/resolve-zig.sh',capture_output=True,text=True).stdout.strip()
        env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(d/'zig-global'),ZIG_LOCAL_CACHE_DIR=str(d/'zig-local'))
        run(zig,'cc','-target','x86_64-linux-musl','-static','-O0','-g','-ffunction-sections','-fdata-sections','-Wl,--gc-sections','-Wno-override-module',
            'debug.ll',sdk/'lib/platform.o',sdk/'lib/standard.o',*objects,sdk/'lib/allocator.o','-o','debug',env=env)
        run(sdk/'libexec/audit_no_gnu_abi.sh',d/'debug',stdout=subprocess.DEVNULL)
        decoded=run('readelf','--debug-dump=decodedline','--wide',d/'debug',capture_output=True,text=True).stdout
        mapped={int(n) for n in re.findall(r'^'+re.escape(source.name)+r'\s+(\d+)\s+0x[0-9a-f]+',decoded,re.M)}
        if not set(selected)<=mapped:raise ValueError('native line table lost a requested stop')
        metadata=json.loads(run(cli,'--metadata',capture_output=True).stdout)
        (d/'receipt.json').write_text(json.dumps(dict(sdk=metadata['release'],source=str(source),
            sourceSha256=hashlib.sha256(src).hexdigest(),lines=selected,
            activationSites=controls,lineFunctions=site_functions,watches=watches,canonicalIrSha256=proof,
            debugElfSha256=hashlib.sha256((d/'debug').read_bytes()).hexdigest()),indent=2)+'\n')
        published=[]
        try:
            for item,target in [(d/'reference.licenses.json',notice),(d/'receipt.json',receipt),(d/'debug',exe)]:
                os.link(item,target)
                published.append(target)
        except OSError:
            for target in published:
                target.unlink()
            raise
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path)
    p.add_argument('--line',type=int,action='append',required=True)
    p.add_argument('--watch',action='append',default=[],metavar='LINE:NAME',help='expose a local integer storage word at the selected stop')
    p.add_argument('-o','--output',type=Path,required=True);p.add_argument('--module',action='append',default=[])
    p.add_argument('--compiler',type=Path,default=Path(os.environ.get('CLYTHC') or default_compiler))
    try:build(p.parse_args())
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        sys.exit(f'cdb debug build: {exc}')
