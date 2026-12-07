# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Offline bootstrap. The seed source and trusted platform adapter are roots of trust."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
from distribution import materialize, publish
from isolated_link import native_command
from convergence import compare

ROOT = Path(__file__).resolve().parents[2]
AREA = ROOT/'.build/clean-bootstrap'
SEAL = ROOT/'compiler/build/seal.py'
def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def run():
    candidate = None
    if len(sys.argv)==3 and sys.argv[1] in ('--verify-source-only','--verify-development-source-only'):
        import re
        candidate = sys.argv[2]
        if not re.fullmatch(r'clyth-v1\.0\.0-[a-f0-9]{64}',candidate):
            raise SystemExit('expected a content-addressed SDK name')
    if candidate or sys.argv[1:] in (['--verify-source-only'], ['--verify-development-source-only']):
        from source_only import verify
        AREA.mkdir(parents=True,exist_ok=True)
        verify(ROOT,AREA,development=sys.argv[1]=='--verify-development-source-only',candidate=candidate)
        return
    development = sys.argv[1:] in (['--development'], ['--validate-only'])
    select = not sys.argv[1:]
    if not select and not development and sys.argv[1:]!=['--candidate']:
        raise SystemExit('usage: ./build_bootstrapped_binary.sh [--verify-source-only | --verify-development-source-only | --candidate | --development]')
    AREA.mkdir(parents=True,exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='chain-',dir=AREA))
    print('Bootstrap evidence:',work,flush=True)
    records=[]
    env={'CLYTH_ZIG_TARGET':os.uname().machine+'-linux-musl','CLYTH_ZIG_STATIC':'1','PATH':'/usr/bin:/bin','LC_ALL':'C','GOENV':'off','GOFLAGS':'','GOWORK':'off',
         'GOTOOLCHAIN':'local','CGO_ENABLED':'0','GOPROXY':'off','GOSUMDB':'off',
         'GOTELEMETRY':'off','SOURCE_DATE_EPOCH':'0','TZ':'UTC'}
    seedwork=work/'go-work'
    for name,relative in [('HOME','home'),('TMPDIR','tmp'),('GOCACHE','cache'),
                          ('GOPATH','gopath'),('GOMODCACHE','modules')]:
        path=seedwork/relative;path.mkdir(parents=True);env[name]=str(path)
    for key,path in [('ZIG_GLOBAL_CACHE_DIR',work/'zig-global'),('ZIG_LOCAL_CACHE_DIR',work/'zig-local')]:
        path.mkdir(exist_ok=True);env[key]=str(path)
    def receipt():
        (work/'receipt.json').write_text(json.dumps(records,indent=2)+'\n')
    def command(label,args,*,cwd=work,stdin=None,stdout=None,expect=0,extra_env=None):
        args=list(map(str,args)); started=time.monotonic()
        with (work/(label+'.err')).open('wb') as err:
            with (stdout or work/(label+'.out')).open('wb') as out:
                with (stdin or Path(os.devnull)).open('rb') as src:
                    r=subprocess.run(args,cwd=cwd,env=env | (extra_env or {}),stdin=src,stdout=out,stderr=err)
        record=dict(step=label,argv=args,exit=r.returncode,seconds=round(time.monotonic()-started,4))
        records.append(record);receipt()
        if r.returncode!=expect:
            raise SystemExit(f'{label}: exit {r.returncode}, expected {expect}\n'+(work/(label+'.err')).read_text(errors='replace')[-2400:])
    def sealed(exe):
        if exe==seedexe:
            return [sys.executable,'-I','-B',SEAL,'--ro',exe,'--ro',bootstrap,'--',exe,bootstrap]
        return [sys.executable,'-I','-B',SEAL,'--ro',exe,'--',exe]
    allocator = None
    production_objects = []
    def stage(label,compiler,source,lib):
        src=work/(label+'.clyth');src.write_bytes(source.read_bytes())
        ir=work/(label+'.ll');command(label+'-emit',sealed(compiler),stdin=src,stdout=ir)
        exe=work/label
        if label=='stage1':
            isolated_native('first-link',[ir,nativeobj],['-g0','-s','-Wno-override-module','-Wl,--gc-sections',ir,nativeobj],exe)
        elif label in ('stage2','stage3'):
            cli=materialize(ROOT,work/(label+'-launcher'),compiler,nativeobj,standard,zig,standalone=False, allocator=allocator, development=development)
            cli_ir=work/(label+'-public.ll')
            command(label+'-public-build',[cli,'build',project,'-o',exe,'--emit-llvm',cli_ir])
            if sha(cli_ir)!=sha(ir): raise SystemExit('public CLI and sealed emitter disagree')
        else:
            command(label+'-link',[cc,'-g0','-s','-Wno-override-module','-Wl,--gc-sections',ir,nativeobj,*(production_objects if compiler!=seedexe else []),'-o',exe])
        command(label+'-abi',[audit,exe])
        records.append(dict(stage=label,launcher=str(cli if label in ('stage2','stage3') else compiler),
                            frontend=str(compiler),frontend_sha256=sha(compiler),link_inputs=[str(ir),str(nativeobj)]+(list(map(str,production_objects)) if compiler!=seedexe else []),
                            native_target=env['CLYTH_ZIG_TARGET'],flags=['-O2','-g0','-static','-s','-Wl,--gc-sections'],
                            source_sha256=sha(source),library_sha256=sha(lib),ir=sha(ir),binary=sha(exe)))
        receipt();return exe,ir
    inputs=work/'inputs';inputs.mkdir()
    seed=inputs/'seed';seed.mkdir()
    allowed=('go.mod','main.go','ownership.go','directory.go','pin.go','resources.go','foreign.tsv')
    if sorted(p.name for p in (ROOT/'compiler/seed-go').iterdir())!=sorted(allowed):
        raise SystemExit('review new seed input before adding it to the clean-room allowlist')
    for name in allowed:
        path=ROOT/'compiler/seed-go'/name
        if path.resolve()!=path or not path.is_file():
            raise SystemExit(f'seed input must be a versioned source file: {path}')
        shutil.copyfile(path,seed/name)
    header=inputs/'platform.h';shutil.copyfile(ROOT/'runtime/platform.h',header)
    adapter=inputs/'native.c';shutil.copyfile(ROOT/'runtime/seed-platform.c',adapter)
    bootstrap=inputs/'bootstrap.clyth';bootstrap.write_bytes(b'\n'.join((ROOT/'compiler/bootstrap-lib'/name).read_bytes() for name in ('core.clyth','cell.clyth')))
    stdlib=ROOT/'stdlib'
    library_sources=(stdlib/'sources.txt').read_text().splitlines()
    if (len(set(library_sources))!=len(library_sources) or
            sorted(library_sources)!=sorted(str(p.relative_to(stdlib)) for p in stdlib.rglob('*.clyth'))):
        raise SystemExit('invalid production standard library inventory')
    production=inputs/'production.clyth'
    production.write_bytes(b'\n'.join((stdlib/name).read_bytes() for name in library_sources))
    project=inputs/'canonical';project.mkdir()
    source_dir=ROOT/'compiler/selfhost'
    ordered=(source_dir/'sources.txt').read_text().splitlines()
    if len(set(ordered))!=len(ordered) or sorted(ordered)!=sorted(p.name for p in source_dir.glob('*.clyth')):
        raise SystemExit('invalid canonical source inventory')
    shutil.copyfile(source_dir/'sources.txt',project/'sources.txt')
    for name in ordered:shutil.copyfile(source_dir/name,project/name)
    canonical=inputs/'compiler.clyth'
    canonical.write_bytes(b''.join((project/name).read_bytes()+b'\n' for name in ordered))
    exception_inputs = []
    exception_flags = []
    exception_header = inputs/'exceptions.h'
    shutil.copyfile(ROOT/'runtime/exceptions.h',exception_header)
    exception_inputs.append(exception_header)
    exception_flags.append('-DCLYTH_TYPED_EXCEPTIONS')
    manifest={str(p.relative_to(inputs)):sha(p) for p in sorted(inputs.rglob('*')) if p.is_file()}
    (work/'inputs.json').write_text(json.dumps(manifest,indent=2)+'\n')
    cc=ROOT/'scripts/zig-c.sh';audit=ROOT/'scripts/audit_no_gnu_abi.sh'
    command('zig-resolve',[ROOT/'scripts/resolve-zig.sh'])
    zig=Path((work/'zig-resolve.out').read_text().strip()).resolve(); env['CLYTH_ZIG']=str(zig)
    command('zig-version',[zig,'version']);command('go-version',['/usr/bin/go','version'])
    # Both compilation of the Go binary and its subsequent Clyth parse run under
    # separate allowlists. Even absolute host paths cannot load a previous stage.
    seedexe=seedwork/'clyth-seed'
    args=[sys.executable,'-I','-B',SEAL]
    go=Path('/usr/bin/go').resolve()
    command('go-root',[go,'env','GOROOT'])
    goroot=(work/'go-root.out').read_text().strip()
    for p in (go,goroot,'/lib','/lib64','/sys/devices/system/cpu',seed):
        if Path(p).exists():args+=['--ro',p]
    args+=['--rw','/dev/null','--ro','/dev/urandom','--rw',seedwork]
    command('go-seed',args+['--',go,'build','-p','4','-mod=readonly','-trimpath',
                           '-buildvcs=false','-ldflags=-buildid=','-o',seedexe,'.'],cwd=seed)
    command('seed-abi',[audit,seedexe])
    # Only the sealed executable is consumed by subsequent stages.
    shutil.rmtree(seedwork/'cache',ignore_errors=True)
    tampered=work/'tampered-prelude';tampered.write_bytes(bootstrap.read_bytes()+b'// changed')
    command('seed-rejects-unpinned-library',[sys.executable,'-I','-B',SEAL,'--ro',seedexe,'--ro',tampered,'--',seedexe,tampered],expect=1)
    if 'bootstrap library digest mismatch' not in (work/'seed-rejects-unpinned-library.err').read_text():
        raise SystemExit('seed failed to validate its bootstrap library pin')
    sentinel=work/'unpublished-next-generation';sentinel.write_text('must be inaccessible')
    hidden=[sentinel,production,canonical]
    if (ROOT/'dist/clyth/clythc').exists():hidden.append(ROOT/'dist/clyth/clythc')
    command('deny-reverse-dependencies',[sys.executable,'-I','-B',ROOT/'compiler/build/check_isolation.py',bootstrap,*hidden])
    def conformance(label,compiler,lib):
        for name in ('control','recursive','text','borrow-call','value-view','consume-commit','failure-cleanup','native-ownership','native-insert'):
            exe,_=stage(label+'-'+name,compiler,ROOT/('tests/conformance/'+name+'.clyth'),lib)
            command(label+'-'+name+'-execute',sealed(exe),expect=1 if name=='failure-cleanup' else 0)
            expected={'control':b'ok\n','text':b'a\0b'}.get(name,b'')
            if (work/(label+'-'+name+'-execute.out')).read_bytes()!=expected:raise SystemExit(name+' output mismatch')
        for name in ('ordinary-pointer','ordinary-release','invalid-type','unknown-function','dead-view','moved-owner','view-transfer','native-copy','native-forgery','consume-view','dead-member','reserved-local','outer-transfer'):
            command(label+'-'+name,sealed(compiler),stdin=ROOT/('tests/conformance/'+name+'.clyth'),expect=1)
            categories={'ordinary-pointer':('expected identifier','unexpected token'),'ordinary-release':('compiler-reserved',),
                        'invalid-type':('expected value of type','type mismatch'),'unknown-function':('unknown function',),
                        'dead-view':('use after transfer or destruction',),'moved-owner':('use after transfer or destruction',),
                        'view-transfer':('transfer requires','type mismatch'),'native-copy':('does not implement Copyable',),
                        'native-forgery':('trusted declaration',),'consume-view':('push consumes','type mismatch'),
                        'dead-member':('use after transfer or destruction',),'reserved-local':('compiler-reserved',),
                        'outer-transfer':('transfer requires',)}
            diagnostic=(work/(label+'-'+name+'.err')).read_text()
            if not any(category in diagnostic for category in categories[name]):
                raise SystemExit(f'{name}: wrong rejection: {diagnostic}')
    embed=inputs/'embedded.c'
    # This packages source bytes; no Clyth compiler is executed to produce an input to the seed.
    libdata=production.read_bytes()
    embed.write_text('static const unsigned char prelude[] = {'+','.join(map(str,libdata))+'};\n'
                    +'int clyth_trustedLength(void) {return sizeof(prelude); }\n'
                    +'int clyth_trustedByte(int i) {return i >= 0 && i < (int)sizeof(prelude) ? prelude[i] : -1;}\n')
    pairs=[line.split() for line in (seed/'foreign.tsv').read_text().splitlines() if line and not line.startswith('#')]
    import re
    if not all(len(pair)==2 and all(re.fullmatch(r'[A-Za-z_]\w*',n) for n in pair) for pair in pairs):
        raise SystemExit('invalid native ABI manifest')
    with embed.open('a') as out:
        out.write('static const char *const names[][2]={'+','.join('{'+','.join(json.dumps(n) for n in pair)+'}' for pair in pairs)+'};\n')
        out.write('int clyth_contractCount(void){return sizeof names / sizeof names[0];}\n'
                  'int clyth_contractByte(int p,int role,int i){if(p<0||p>=clyth_contractCount()||role<0||role>1||i<0)return -1;'
                  'const char *s=names[p][role]; return (unsigned)i<__builtin_strlen(s)?(unsigned char)s[i]:-1;}\n')
    nativeobj=work/'platform.o' 
    def isolated_native(label, sources, args, output):
        sandbox=work/(label+'-sandbox');sandbox.mkdir()
        local_env={}
        for key in ('TMPDIR','ZIG_GLOBAL_CACHE_DIR','ZIG_LOCAL_CACHE_DIR','HOME'):
            folder=sandbox/key;folder.mkdir();local_env[key]=str(folder)
        product=sandbox/'result'
        invocation=native_command(SEAL,cc.parent,zig.parent,sandbox,sources,[*args,'-o',product])
        command(label,invocation,extra_env=local_env,cwd=sandbox)
        product.replace(output)
        shutil.rmtree(sandbox)
    isolated_native('adapter-compile',[embed,adapter,header,*exception_inputs],[*exception_flags,'-g0','-ffunction-sections','-fdata-sections','-include',embed,'-c',adapter],nativeobj)
    one,_=stage('stage1',seedexe,canonical,bootstrap)
    # Production native code is first built AFTER Stage 1 links. No producer
    # from this side of the boundary supplies any seed or Stage 1 link input.
    standard=work/'standard.o'
    source=inputs/'production.c';shutil.copy2(ROOT/'runtime/platform.c',source)
    with source.open('ab') as adapter:
        adapter.write(b'\n'+(ROOT/'runtime/routines.c').read_bytes())
    rapid=inputs/'rapidhash.h';shutil.copy2(ROOT/'third-party/rapidhash/rapidhash.h',rapid)
    isolated_native('standard-library',[source,header,rapid],['-g0','-ffunction-sections','-fdata-sections','-c',source],standard)
    production_objects.append(standard)
    upstream=ROOT/'third-party/mimalloc'
    allocator=work/'allocator.o'
    wrapper=ROOT/'runtime/allocator.c'
    isolated_native('static-mimalloc',[wrapper,upstream/'src',upstream/'include'],
                    ['-g0','-DNDEBUG','-DMI_STATIC_LIB','-DMI_MALLOC_OVERRIDE',
                     '-I'+str(upstream/'include'),'-I'+str(upstream/'src'),
                     '-ffunction-sections','-fdata-sections','-c',wrapper],allocator)
    production_objects.append(allocator)
    command('allocator-static-abi',[audit,allocator])
    probe=work/'allocator-abi'
    command('allocator-pair-link',[cc,'-g0','-fno-builtin','-pthread',
                                  ROOT/'tests/conformance/allocator-abi.c',allocator,'-o',probe])
    command('allocator-pair-run',[probe])
    records.append(dict(allocator='mimalloc-v3.7.1',object_sha256=sha(allocator),
                        wrapper_sha256=sha(wrapper),upstream_sources={str(p.relative_to(upstream)):sha(p)
                        for p in sorted(upstream.rglob('*')) if p.is_file()}))
    two,ir2=stage('stage2',one,canonical,production)
    three,ir3=stage('stage3',two,canonical,production)
    # The relocated distribution gate uses its own empty project and SDK caches.
    shutil.rmtree(work/'.build/clythc')
    for label,c,lib in [('seed',seedexe,bootstrap),('generation2',two,production),('generation3',three,production)]:
        conformance(label,c,lib)
    production_cases = ('lexical-slice', 'custom-copy', 'declared-copy', 'generic-copy', 'escaping-view',
                        'global-view', 'dynamic-order', 'view-container', 'dynamic-native',
                        'copy-resource', 'copy-unwind', 'index-unwind', 'grown-directory', 'directory-copy', 'captured-copy', 'copy-hook', 'loop-transfers', 'short-circuit-cleanup', 'dynamic-reinsert', 'field-adoption', 'integer-values','native-division','native-division-overflow','field-constructor-failure','empty-owner-extraction', 'detached-view',
                        'construct-placement', 'construct-failure', 'construct-argument-failure', 'literal-failure', 'array-global', 'array-wide-index', 'fixed-array','dense-append-growth','counted-growth-prefix','local-array-placement','frame-children','record-extent','record-extent-backedge-failure','record-extent-escaped-failure','record-extent-copy-failure','record-extent-projection-failure','directory-induction','directory-induction-failure', 'fixed-array-invalid-size', 'linked-list', 'vector-splice', 'vector-methods', 'table-relocation', 'statement-text', 'statement-text-failure', 'argument-text', 'argument-text-failure', 'bucket-copy-unwind', 'bucket-group-copy', 'projected-delegate', 'projected-delegate-failure', 'projected-hash', 'loop-global-extent', 'loop-global-invalidated', 'recursive-outcome', 'recursive-outcome-failure', 'loop-extent', 'loop-extent-failure', 'loop-changing-backing', 'place-access', 'access-effects', 'access-after-replacement', 'query-window-failure', 'scalar-effect-failure', 'append-independence', 'observed-string', 'text-compare-order', 'record-protocols', 'record-keys', 'record-list', 'record-map', 'record-map-resource', 'managed-array', 'record-array-field','string-window','repeated-append','counted-append','append-window','append-window-failure','managed-array-return','metadata-scan','hash-counted','collection-reduce','reduce-failure', 'thread-owner','thread-worker-error','worker-private-storage','private-string-input','string-methods','dynamic-string', 'associative', 'packed-bytes', 'byte-string', 'byte-string-bounds', 'construct-consume', 'construct-consume-failure')
    failure_programs = {'argument-text-failure','append-window-failure','statement-text-failure','projected-delegate-failure','empty-owner-extraction','field-constructor-failure','record-extent-backedge-failure','record-extent-escaped-failure','record-extent-copy-failure','record-extent-projection-failure','directory-induction-failure','native-division-overflow','recursive-outcome-failure','loop-global-invalidated','loop-extent-failure','loop-changing-backing','scalar-effect-failure','access-after-replacement','query-window-failure','reduce-failure','thread-worker-error','routine-worker-failure','routine-nested-failure','routine-replace-failure','routine-scope-failure','array-wide-index','fixed-array-invalid-size','copy-unwind','index-unwind','construct-failure','construct-argument-failure','literal-failure','byte-string-bounds','construct-consume-failure'}
    rejected = {'private-buckets':'compiler-private specialization', 'private-span':'compiler-reserved native storage operation', 'reserved-text-range':'compiler-reserved', 'place-consume-view':'cannot consume a projected view', 'socket-descriptor-access':'private field is inaccessible', 'worker-destructor-global':'worker reaches shared state', 'worker-field-constructor-global':'worker reaches shared state', 'missing-hash':'required Hashable or Equalable', 'missing-equality':'required Hashable or Equalable', 'returned-member-expired':'use after transfer or destruction','returned-borrow-directory':'element backing contract','thread-invalid-worker':'worker reaches shared state','thread-owner-copy':'does not implement requested Copyable', 'intrinsic-node-forgery':'compiler-reserved', 'fixed-member-remove':'fixed array length cannot change',
                'replaced-array-field-view':'use after transfer or destruction', 'fixed-member-expired':'use after transfer or destruction', 'shadow-collection':'compiler-owned type name',
                'fixed-array-growth':'fixed array length cannot change',
                'construct-consume-stale':'use after transfer or destruction',
                'construct-consume-duplicate':'constructor cannot consume an owner twice',
                'implicit-construction':'managed construction requires new',
                'unconstructed-read':'use after transfer or destruction',
                'primitive-construction':'new constructs a managed owner',
                'mixed-detached':'use after transfer or destruction',
                'detached-expired':'use after transfer or destruction',
                'invalid-narrow-value':'integer literal outside declared range',
                'escaped-local':'returned view outlives local backing',
                'dynamic-expired':'use after transfer or destruction',
                'expired-container':'container holds an expired view',
                'aliased-directory':'use after transfer or destruction',
                'invalid-copy-field':'does not implement Copyable',
                'captured-dangling':'use after transfer or destruction',
                'captured-local-result':'returned view outlives local backing',
                'uninitialized-view-field':'view field has no verified initialization',
                'uninitialized-record-view':'view requires an initialized referent',
                'unknown-specialization':'expected type',
                'expired-adopted-field':'use after transfer or destruction'}
    failure_programs.update(('routine-loan-scope-failure','routine-directory-repeat','routine-arguments-failure'))
    production_cases += ('routine-loan-scope','routine-loan-scope-failure','routine-void','routine-arguments-view','json-stream','json-model','routine-arguments','routine-arguments-failure','routine-directory','routine-directory-repeat','routine-native', 'routine-worker-failure', 'routine-nested', 'routine-nested-failure', 'routine-replace', 'routine-replace-failure', 'routine-lexical', 'routine-owned', 'routine-text', 'routine-view', 'routine-scope-failure', 'routine-owned-replace', 'routine-owned-discard', 'indexable-protocol')
    rejected.update({'routine-loan-call':'requires immediate join','exception-nonleaf':'requires a concrete exception leaf','routine-arguments-expired':'routine loan owner changed during argument evaluation','routine-directory-borrow':'join requires a local owning handle','indexable-invalid':'type mismatch','routine-unsafe-view':'requires immediate join','routine-outside-block':'requires a declared clythroutine','routine-replace-outside':'requires a routine execution context','routine-nested-shared':'worker reaches shared state','routine-rejoin':'routine handle already joined','routine-borrow-join':'join requires a local owning handle','routine-worker-effects':'worker reaches shared state'})
    production_cases += ('native-sort', 'native-sort-invalid', 'native-sort-fallible', 'native-sort-exception')
    rejected['native-sort-expired']='use after transfer or destruction'
    production_cases += ('literal-text-rows', 'literal-text-rows-bounds', 'grouped-custom-hash')
    failure_programs.update(('literal-text-rows-bounds', 'native-sort-invalid'))
    language_gates = ('exception-scope','exception-worker','json-iteration')
    def case_file(name):
        suite = 'tests/release/requirements' if name in language_gates else 'tests/conformance'
        return ROOT/suite/(name+'.clyth')
    production_cases += (*language_gates, 'exception-unwind', 'exception-alloc', 'exception-join-return',
                         'routine-loan-independent', 'routine-loan-record', 'iteration-protocol', 'membership-temporary')
    for label, compiler in [('stage2', two), ('stage3', three)]:
        for name in production_cases:
            exe, ir = stage(label+'-'+name,compiler,case_file(name),production)
            command(label+'-run-'+name,sealed(exe),expect=int(name in failure_programs))
            if name in ('record-extent-backedge-failure','record-extent-escaped-failure','record-extent-copy-failure','record-extent-projection-failure','directory-induction-failure','recursive-outcome-failure','loop-global-invalidated','scalar-effect-failure','access-after-replacement','query-window-failure','loop-extent-failure','loop-changing-backing'):
                step=work/(label+'-run-'+name)
                if step.with_suffix('.out').read_bytes() or step.with_suffix('.err').read_text().strip()!='string index out of range':
                    raise SystemExit('failed call must unwind before its caller resumes: '+name)
            if name=='routine-directory-repeat':
                if (work/(label+'-run-'+name+'.err')).read_text().strip()!='routine completion already consumed':
                    raise SystemExit('indexed routine result must be consumed exactly once')
            if label == 'stage3' and ir.read_bytes() != (work/('stage2-'+name+'.ll')).read_bytes():
                raise SystemExit('conformance LLVM changed across generations: '+name)
            exe.unlink()
            if label=='stage3':
                (work/('stage2-'+name+'.ll')).unlink()
        for name, category in rejected.items():
            step=label+'-reject-'+name
            command(step,sealed(compiler),stdin=ROOT/('tests/conformance/'+name+'.clyth'),expect=1)
            if category not in (work/(step+'.err')).read_text(): raise SystemExit('wrong diagnostic: '+name)
    append_ir=(work/'stage3-append-window.ll').read_text()
    copy_loop=append_ir.split('@k.result.appendBytes(',1)[1].split('\n}',1)[0]
    if 'call i32 @dense.append.window(' not in copy_loop or 'call i1 @dense.' not in copy_loop:
        raise SystemExit('range append lost its contiguous run or scalar growth path')
    if (work/'stage3-run-append-window-failure.err').read_text().strip()!='dense index out of range':
        raise SystemExit('range append changed the first invalid input diagnostic')
    place_ir=(work/'stage3-place-access.ll').read_text()
    def place_body(name):
        return place_ir.split('define internal {i32,i1} @k.result.'+name+'(',1)[1].split('\n}',1)[0]
    for name in ('fieldByte','arrayByte','vectorByte'):
        body=place_body(name)
        if '@text.bytes(' not in body or any(op in body for op in ('@text.clone(', '@malloc(', '@f.Row.deepCopy(')):
            raise SystemExit('direct place access materialized independent storage: '+name)
    for name,writer in [('fieldBeforeReplace','replaceLabel'),('stableBeforeReplace','replaceElement')]:
        body=place_body(name)
        ops=['@text.clone(', '@k.result.'+writer+'(', '@text.bytes(']
        if any(body.count(op)!=1 for op in ops) or list(map(body.index,ops))!=sorted(map(body.index,ops)):
            raise SystemExit('unstable receiver failed value/evaluation-order contract: '+name)
    extraction=(work/'stage3-empty-owner-extraction.ll').read_text()
    if 'call ptr @k.owner.List.' not in extraction or 'define internal ptr @k.owner.List.' not in extraction:
        raise SystemExit('native List.transfer did not hand the existing owner to its caller')
    compare_ir=(work/'stage3-text-compare-order.ll').read_text()
    for name,count in [('equalFields',0),('equalElements',0),('changedOnRight',1)]:
        body=compare_ir.split('define internal {i1,i1} @k.result.'+name+'(',1)[1].split('\n}',1)[0]
        if body.count('@text.clone(')!=count:
            raise SystemExit('incorrect comparison snapshot count: '+name)
    access_ir=(work/'stage3-access-effects.ll').read_text()
    for name in ('dynamicByte','wideElement'):
        body=access_ir.split('define internal {i32,i1} @k.result.'+name+'(',1)[1].split('\n}',1)[0]
        if '@clyth_failed(' in body or '@clyth_io_failed(' not in body:
            raise SystemExit('checked projection must have a direct exceptional edge: '+name)
    replace_ir=(work/'stage3-access-after-replacement.ll').read_text()
    post_call=replace_ir.split('call ptr @f.changedBacking()',1)[1].split('br i1',1)[0]
    if 'icmp ne ptr' not in post_call or '@clyth_failed(' in post_call:
        raise SystemExit('caller must branch on the exceptional string result')
    placement=(work/'stage3-construct-placement.ll').read_text().split('define internal {i32,i1} @k.result.placeBoth()',1)[1].split('\n}',1)[0]
    if placement.count(' = alloca %T.Point') != 1 or placement.count(' = call ptr @malloc(') != 1:
        raise SystemExit('local and adopted Point must use distinct placement decisions')
    if ir2.read_bytes()!=ir3.read_bytes():raise SystemExit('stage 2/3 generated LLVM differs')
    if sha(two)!=sha(three):raise SystemExit("qualified bootstrap requires byte-identical Stage 2 and Stage 3 executables")
    equivalence=compare(two,three)
    records.append(dict(converged=True,llvm=sha(ir3),executable=sha(three),comparison=equivalence))
    receipt()
    # Check cleanup with injected failures in builds that use the exact emitted IR.
    wrap=['malloc','free','calloc','realloc','clyth_acquire_cell','clyth_release_cell']
    # Rename only undefined references in the two caller objects. Keep the
    # original definitions and the audit interceptor's real allocator calls intact.
    def redirected(label,src,names,*,descriptors=False):
        dest=work/(label+'.o')
        args=[]
        for symbol in names:
            marker = '__wrap_descriptor_' if descriptors and symbol in ('malloc','calloc') else '__wrap_'
            args+=['--redefine-sym',symbol+'='+marker+symbol]
        command(label,['objcopy',*args,src,dest]);return dest
    audit_platform=redirected('platform-audit',nativeobj,wrap[:4])
    for name,cases in [('literal-text-rows',[(0,0,0,0)]), ('literal-text-rows-bounds',[(0,1,1,1)]), ('native-sort',[(0,0,8,8)]), ('native-sort-invalid',[(0,1,2,2)]), ('native-sort-exception',[(0,0,0,0)]), ('native-sort-fallible',[(0,0,3,3)]), ('counted-growth-prefix',[(0,0,0,0),*[(i,1,0,0) for i in range(1,5)]]), ('dense-append-growth',[(0,0,0,0), (1,1,0,0), (2,1,0,0), (3,1,0,0)]), ('native-division',[(0,0,0,0)]), ('native-division-overflow',[(0,1,1,1)]), ('field-constructor-failure',[(0,1,1,1)]), ('empty-owner-extraction',[(0,1,2,2)]), ('projected-hash',[(0,0,0,0)]), ('repeated-append',[(0,0,0,0),*[(i,1,0,0) for i in range(1,7)]]), ('counted-append',[(0,0,0,0)]), ('append-window',[(0,0,0,0)]), ('append-window-failure',[(0,1,0,0)]), ('string-window',[(0,0,0,0)]), ('recursive-outcome',[(0,0,0,0)]), ('recursive-outcome-failure',[(0,1,1,1)]), ('projected-delegate',[(0,0,0,0)]), ('projected-delegate-failure',[(0,1,1,1)]), ('statement-text',[(0,0,0,0)]), ('argument-text',[(0,0,0,0)]), ('argument-text-failure',[(0,1,0,0)]), ('statement-text-failure',[(0,1,0,0)]), ('bucket-group-copy',[(0,0,0,0)]), ('compact-copy-window',[(0,0,0,0)]), ('compact-result-missing',[(0,1,1,1)]), ('compact-copy-unwind',[(0,0,0,0)]), ('managed-map-publication',[(0,0,0,0)]), ('bucket-copy-unwind',[(0,0,16,16),*[(i,1,i-1,i) for i in range(1,17)]]), ('loop-global-extent',[(0,0,0,0)]), ('loop-global-invalidated',[(0,1,0,0)]), ('access-effects',[(0,0,0,0)]), ('access-after-replacement',[(0,1,1,1)]), ('query-window-failure',[(0,1,1,1)]), ('scalar-effect-failure',[(0,1,1,1)]), ('place-access',[(0,0,0,0)]), ('append-independence',[(0,0,0,0),(1,1,0,0)]), ('table-relocation',[(0,0,0,0)]), ('private-string-input',[(0,0,0,0)]), ('string-methods',[(0,0,0,0)]),('lexical-slice',[(0,0,0,0)]), ('worker-private-storage',[(0,0,0,0)]), ('vector-splice',[(0,0,0,0)]), ('vector-methods',[(0,0,0,0)]), ('observed-string',[(0,0,0,0)]), ('text-compare-order',[(0,0,0,0)]), ('record-keys',[(0,0,5,5),(3,1,2,3),(4,1,3,4)]), ('record-list',[(0,0,7,7),(4,1,3,4)]), ('record-map',[(0,0,0,0)]), ('record-map-resource',[(0,0,7,7),(5,1,4,5),(6,1,5,6)]), ('collection-reduce',[(0,0,0,0)]), ('reduce-failure',[(0,1,0,0)]), ('managed-array-return',[(0,0,4,4),(2,1,1,2)]), *([('routine-native',[(0,0,0,0)]), ('routine-worker-failure',[(0,1,0,0)]),('routine-owned',[(0,0,0,0)]),('routine-text',[(0,0,0,0)]),('routine-scope-failure',[(0,1,0,0)]),('routine-owned-replace',[(0,0,0,0)]),('routine-owned-discard',[(0,0,0,0)])]), ('thread-owner',[(0,0,0,0)]), ('thread-worker-error',[(0,1,0,0)]), ('dynamic-string',[(0,0,0,0)]), ('linked-list',[(0,0,0,0)]), ('record-array-field',[(0,0,5,5),(5,1,4,5)]), ('managed-array',[(0,0,8,8),(2,1,1,2),(5,1,4,5)]), ('array-global',[(0,0,0,0)]), ('fixed-array',[(0,0,0,0)]),('local-array-placement',[(0,0,0,0)]),('frame-children',[(0,0,0,0)]),('record-extent',[(0,0,0,0)]),('record-extent-backedge-failure',[(0,1,1,1)]),('record-extent-escaped-failure',[(0,1,1,1)]),('record-extent-copy-failure',[(0,1,1,1)]),('record-extent-projection-failure',[(0,1,1,1)]),('directory-induction',[(0,0,0,0)]),('directory-induction-failure',[(0,1,1,1)]), ('fixed-array-invalid-size',[(0,1,1,1)]), ('associative',[(0,0,0,0)]),
                       ('construct-consume',[(0,0,1,1)]), ('construct-consume-failure',[(0,1,3,3),(3,1,2,3)]),
                       ('byte-string-bounds',[(0,1,1,1)]), ('packed-bytes',[(0,0,0,0),(1,1,0,0),(2,1,0,0)]), ('construct-placement',[(0,0,0,0)]), ('construct-failure',[(0,1,2,2),(2,1,1,2)]),
                       ('construct-argument-failure',[(0,1,0,0)]), ('literal-failure',[(0,1,0,0)]), ('native-pair',[(0,0,4,4),(1,1,0,1),(2,1,1,2),(3,1,2,3),(4,1,3,4)]),
                       ('native-insert',[(0,0,1,1),(1,1,1,1),(2,1,1,1)]),('failure-cleanup',[(0,1,0,0)]),('value-view',[(0,0,0,0)]),('checked-division',[(0,1,1,1)]),
                       ('dynamic-native',[(0,0,3,3)]),('dynamic-reinsert',[(0,0,2,2),(2,1,2,2)]),('index-unwind',[(0,1,2,2)]),
                       ('copy-resource',[(0,0,2,2),(2,1,1,2)]),('copy-unwind',[(0,1,2,2)]),
                       ('custom-copy',[(0,0,0,0)]),('view-container',[(0,0,0,0)]),
                       ('short-circuit-cleanup',[(0,0,1,1)]),('loop-transfers',[(0,0,4,4)]),('grown-directory',[(0,0,0,0)]),('captured-copy',[(0,0,0,0)]),('field-adoption',[(0,0,0,0)]),('copy-hook',[(0,0,0,0)]),('directory-copy',[(0,0,6,6),(5,1,4,5)])]:
        plain,ll=stage('audit-'+name,three,ROOT/('tests/conformance/'+name+'.clyth'),production)
        binary=work/('instrumented-'+name)
        llobj=work/('instrument-'+name+'.o')
        command('compile-audit-'+name,[cc,'-g0','-Wno-override-module','-c',ll,'-o',llobj])
        observed=redirected('callers-'+name,llobj,wrap,descriptors=True)
        command('instrument-'+name,[cc,'-g0',observed,audit_platform,*production_objects,ROOT/'tests/conformance/audit.c','-o',binary])
        for fail,status,owns,attempts in cases:
            label=f'audit-{name}-fail{fail}'
            command(label,sealed(binary),expect=status,extra_env={('CLYTH_AUDIT_FAIL_REALLOC_AT' if name in ('counted-growth-prefix','dense-append-growth','native-insert','dynamic-reinsert','packed-bytes','append-independence','repeated-append') else 'CLYTH_AUDIT_FAIL_AT'):str(fail),**({'CLYTH_AUDIT_COUNTED_PREFIX':'1'} if name=='counted-growth-prefix' else {})})
            raw=(work/(label+'.err')).read_text()
            if f'CLEANUP live=0 acquired={owns} released={owns} attempts={attempts}\n' not in raw:
                raise SystemExit('unbalanced or missing allocation audit: '+raw)
            if name=='dense-append-growth' and fail and 'vector allocation failed\n' not in raw:
                raise SystemExit('scalar append lost its allocation diagnostic: '+raw)
            if name=='field-constructor-failure' and 'division by zero\n' not in raw:
                raise SystemExit('field constructor lost its callee failure')
            if name=='native-division-overflow' and 'integer division overflow\n' not in raw:
                raise SystemExit('wrong division diagnostic: '+raw)
            if name=='dynamic-reinsert' and 'release-order 1 2\n' not in raw:
                raise SystemExit('removed temporary was not destroyed before its former directory')
            if name=='dynamic-native' and 'release-order 2 3 1\n' not in raw:
                raise SystemExit('selected element or remaining destruction order is incorrect')
            if name=='native-pair':
                order={0:'1 3 2 4',1:'',2:'1',3:'2 1',4:'3 2 1'}[fail]
                if ('release-order'+(' '+order if order else '')+'\n') not in raw:
                    raise SystemExit('incorrect destruction order: '+raw)
        if name=='append-window':
            label=name+'-growth-count'
            command(label,sealed(binary),extra_env={'CLYTH_AUDIT_REPORT_REALLOCS':'1'})
            counts=[int(line.split()[1]) for line in (work/(label+'.err')).read_text().splitlines()
                    if line.startswith('growth-attempts ')]
            if len(counts)!=1 or counts[0]<3:
                raise SystemExit('range append did not exercise multiple capacity boundaries')
            for ordinal in range(1,counts[0]+1):
                label=f'{name}-growth-{ordinal}'
                command(label,sealed(binary),expect=1,extra_env={'CLYTH_AUDIT_FAIL_REALLOC_AT':str(ordinal)})
                if 'CLEANUP live=0 acquired=0 released=0' not in (work/(label+'.err')).read_text():
                    raise SystemExit('range append leaked at growth '+str(ordinal))
        if name in ('native-sort-fallible','managed-map-publication','compact-copy-unwind','bucket-copy-unwind', 'bucket-group-copy', 'statement-text', 'argument-text'):
            label = name + '-descriptor-count'
            command(label, sealed(binary), extra_env={'CLYTH_AUDIT_REPORT_DESCRIPTORS': '1'})
            counts = [line.split()[1] for line in (work/(label+'.err')).read_text().splitlines()
                      if line.startswith('descriptor-attempts ')]
            if len(counts) != 1 or int(counts[0]) <= 0:
                raise SystemExit('missing allocation-failure coverage for '+name)
            # Each allocation in the successful execution becomes the failing
            # site exactly once, including both sides of each key/value clone.
            for ordinal in range(1, int(counts[0])+1):
                label = f'{name}-descriptor-{ordinal}'
                command(label, sealed(binary), expect=1,
                        extra_env={'CLYTH_AUDIT_FAIL_DESCRIPTOR_AT': str(ordinal)})
                raw = (work/(label+'.err')).read_text()
                if 'CLEANUP live=0 ' not in raw:
                    raise SystemExit('unbalanced partial allocation in '+name+': '+raw)
        # The raw results and stage LLVM hashes are the reproduction record.
        # This fixture's native intermediates have had their final consumer.
        for scratch in (plain, ll, llobj, observed):
            scratch.unlink()
        if name!='directory-copy':
            binary.unlink()
    for ordinal in range(1,13):
        acquired = (ordinal-1)//2
        label='directory-copy-descriptor-failure-'+str(ordinal)
        command(label,sealed(work/'instrumented-directory-copy'),expect=1,
                extra_env={'CLYTH_AUDIT_FAIL_DESCRIPTOR_AT':str(ordinal)})
        raw=(work/(label+'.err')).read_text()
        if f'CLEANUP live=0 acquired={acquired} released={acquired} attempts={acquired}\n' not in raw:
            raise SystemExit('descriptor allocation rollback failed: '+raw)
    label = 'directory-copy-reserve-failure'
    command(label,sealed(work/'instrumented-directory-copy'),expect=1,
            extra_env={'CLYTH_AUDIT_FAIL_REALLOC_AT':'2'})
    if 'CLEANUP live=0 acquired=4 released=4 attempts=4\n' not in (work/(label+'.err')).read_text():
        raise SystemExit('first copied child escaped the directory reserve failure')
    (work/'instrumented-directory-copy').unlink()
    candidate=work/('clyth-v1.0.0-'+sha(three)[:16]+'-'+work.name.removeprefix('chain-'))
    cli=materialize(ROOT,candidate,three,nativeobj,standard,zig,standalone=True, allocator=allocator, development=development)
    standalone=work/'standalone';standalone.mkdir()
    proof=standalone/'changed.clyth';proof.write_text('int32 main() { emitText("distribution ok"); return 17; }\n')
    binary=standalone/'changed'
    # The shipped public driver sees only its installed files, system utilities,
    # and the user's fresh working tree. Build inputs and Go caches are absent.
    rules=[sys.executable,'-I','-B',SEAL]
    for path in ('/usr/bin','/usr/lib','/usr/lib64','/dev/urandom','/sys/devices/system/cpu','/usr/share/misc','/etc/magic',candidate):
        if Path(path).exists():rules+=['--ro',path]
    rules+=['--rw',standalone,'--rw','/dev/null','--',cli]
    expected_hash=work/'hash-reference'
    command('hash-reference-build',[cc,'-I',inputs,ROOT/'tests/conformance/hash-reference.c','-o',expected_hash])
    provider=standalone/'provider.o'
    command('dma-test-provider',[cc,'-g0','-c',ROOT/'tests/conformance/dma-provider.c','-o',provider])
    # The remaining compilations use the isolated public driver's own caches.
    for cache in (work/'zig-local',work/'zig-global'):
        if cache.is_dir(): shutil.rmtree(cache)
    command('relocated-public-identity',rules+['--print-identity'],cwd=standalone)
    identity=dict(line.split('=',1) for line in (work/'relocated-public-identity.out').read_text().splitlines())
    if identity['frontend_sha256']!=sha(three) or identity['native_sha256']!=sha(standard):
        raise SystemExit('relocated driver reported the wrong compiler identity')
    command('relocated-public-build',rules+['build',proof,'-o',binary],cwd=standalone)
    command('relocated-public-run',sealed(binary),expect=17)
    if (work/'relocated-public-run.out').read_bytes()!=b'distribution ok':raise SystemExit('relocated public build failed')
    for name,code in [('workers',0),('worker-failure',1),('unsafe-worker',1)]:
        case=standalone/(name+'.clyth');shutil.copyfile(ROOT/('tests/conformance/'+name+'.clyth'),case)
        target=standalone/name
        command('public-build-'+name,rules+['build',case,'-o',target],cwd=standalone,expect=code if name=='unsafe-worker' else 0)
        if name=='unsafe-worker':
            if 'worker reaches shared state' not in (work/('public-build-'+name+'.err')).read_text():
                raise SystemExit('incorrect unsafe-worker diagnostic')
        else:
            command('public-run-'+name,sealed(target),expect=code)
            if code and (work/('public-run-'+name+'.err')).read_text()!='division by zero\n':
                raise SystemExit('unexpected worker failure')
    hash_case=standalone/'file-hash.clyth'
    shutil.copyfile(ROOT/'tests/conformance/file-hash.clyth',hash_case)
    command('file-hash-public-build',rules+['build',hash_case,'-o',standalone/'file-hash'],cwd=standalone)
    command('file-hash-run',[sys.executable,'-I','-B',SEAL,'--rw',standalone,'--',standalone/'file-hash'],cwd=standalone)
    if (standalone/'roundtrip.bin').read_bytes()!=b'H2\0Clyth':raise SystemExit('binary file I/O mismatch')
    command('hash-reference-run',sealed(expected_hash))
    if (work/'file-hash-run.out').read_bytes()!=(work/'hash-reference-run.out').read_bytes():raise SystemExit('RapidHash mismatch')
    dma=standalone/'dma.clyth';shutil.copy2(ROOT/'tests/conformance/dma.clyth',dma)
    command('dma-requires-provider',rules+['build',dma,'-o',standalone/'dma'],cwd=standalone,expect=1)
    if 'acquireDMARegion' not in (work/'dma-requires-provider.err').read_text():raise SystemExit('unexpected DMA link failure')
    command('dma-public-adapter',rules+['build',dma,'--link-object',provider,'-o',standalone/'dma'],cwd=standalone)
    command('dma-public-run',sealed(standalone/'dma'))
    if (work/'dma-public-run.out').read_bytes()!=b'provider released original address\n':raise SystemExit('DMA adapter identity mismatch')
    for name in production_cases:
        source=standalone/(name+'.clyth')
        shutil.copy2(case_file(name),source)
        program=standalone/name
        llvm=standalone/(name+'.ll')
        command('public-conformance-'+name,rules+['build',source,'--emit-llvm',llvm,'-o',program],cwd=standalone)
        if sha(llvm)!=sha(work/('stage3-'+name+'.ll')):raise SystemExit('public compiler LLVM differs: '+name)
        command('public-execute-'+name,sealed(program),expect=int(name in failure_programs))
        # The other copy of this byte-identical IR is retained with its receipt.
        program.unlink()
        llvm.unlink()
    for name,category in rejected.items():
        source=standalone/(name+'.clyth')
        shutil.copy2(case_file(name),source)
        step='public-rejection-'+name
        command(step,rules+['emit-llvm',source,'-o',standalone/'rejected.ll'],cwd=standalone,expect=1)
        rejection=(work/(step+'.err')).read_text()
        public_code={'use after transfer or destruction':'error[CLY2101]', 'type mismatch':'error[CLY1101]', 'required Hashable or Equalable':'error[CLY1402]'}.get(category,category)
        if not (category in rejection or public_code in rejection) or (standalone/'rejected.ll').exists():
            raise SystemExit('wrong public compiler rejection: '+name)
    modules = ROOT/'tests/conformance/modules'
    for source in modules.glob('*.clyth'): shutil.copy2(source,standalone/source.name)
    boxes=standalone/'boxes.cmod'
    relay=standalone/'relay.cmod'
    def public_module(step,args,expect=0):
        command(step,rules+args,cwd=standalone,expect=expect)
    wire=standalone/'wire.cmod'
    client=standalone/'exception-client'
    public_module('exception-interface',['build-module',standalone/'exception-service.clyth','--name','wire','-o',wire])
    public_module('exception-module-build',['build',standalone/'exception-client.clyth','--module','wire='+str(wire),'-o',client])
    command('exception-module-run',sealed(client))
    team=standalone/'team.cmod'
    public_module('library-routine',['build-module',standalone/'routine-provider.clyth','--name','team','-o',team])
    public_module('library-routine-client',['build',standalone/'routine-client.clyth','--module','team='+str(team),'-o',standalone/'routine-client'])
    command('library-routine-run',sealed(standalone/'routine-client'))
    public_module('reject-unsafe-routine-provider',['build-module',standalone/'unsafe-routine.clyth','--name','unsafe','-o',standalone/'unsafe.cmod'],1)
    if 'worker reaches shared state' not in (work/'reject-unsafe-routine-provider.err').read_text():
        raise SystemExit('wrong diagnostic for unsafe routine export')
    public_module('library-boxes',['build-module',standalone/'boxes.clyth','--name','boxes','-o',boxes])
    boxes_arg='boxes='+str(boxes)
    public_module('library-relay',['build-module',standalone/'relay.clyth','--name','relay','--module',boxes_arg,'-o',relay])
    for name,bindings in [('client',[boxes_arg]),('transitive',[boxes_arg,'relay='+str(relay)])]:
        args=['build',standalone/(name+'.clyth'),'-o',standalone/name,'--emit-llvm',standalone/(name+'.ll')]
        for binding in bindings: args+=['--module',binding]
        public_module('consumer-'+name,args)
        command('consumer-run-'+name,sealed(standalone/name))
    client_ir=(standalone/'client.ll').read_text()
    if 'declare ptr @f.boxes.contents(' not in client_ir or 'define ptr @f.boxes.contents(' in client_ir:
        raise SystemExit('module client failed independent compilation check')
    outcome = standalone/'outcome-client'
    public_module('module-effect-build',['build',standalone/'outcome-client.clyth','--module',boxes_arg,'--emit-llvm',standalone/'outcome.ll','-o',outcome])
    ir = (standalone/'outcome.ll').read_text()
    if 'call {i32,i1} @k.result.boxes.readByte(' not in ir or 'call i1 @k.status.boxes.requireByte(' not in ir:
        raise SystemExit('module client discarded the direct exceptional result')
    command('module-effect-unwind',sealed(outcome),expect=1)
    if (work/'module-effect-unwind.out').read_bytes() or (work/'module-effect-unwind.err').read_bytes()!=b'string index out of range\n':
        raise SystemExit('module exception failed to unwind through client')
    public_module('expired-module-borrow',['build',standalone/'bad-client.clyth','--module',boxes_arg,'-o',standalone/'invalid'],1)
    if not any(reason in (work/'expired-module-borrow.err').read_text() for reason in ('error[CLY2101]', 'use after transfer or destruction')):
        raise SystemExit('wrong imported lifetime diagnostic')
    public_module('missing-module-binding',['build',standalone/'client.clyth','-o',standalone/'invalid'],1)
    if 'error[CLY1201]' not in (work/'missing-module-binding.err').read_text():
        raise SystemExit('wrong unbound import diagnostic')
    public_module('private-module-field',['build',standalone/'private-client.clyth','--module',boxes_arg,'-o',standalone/'invalid'],1)
    if 'private field is inaccessible' not in (work/'private-module-field.err').read_text():
        raise SystemExit('module visibility was not checked')
    device=standalone/'device-client'
    public_module('module-native-provider',['build',standalone/'device-client.clyth','--module',boxes_arg,'--link-object',provider,'-o',device])
    command('module-native-release',sealed(device))
    if (work/'module-native-release.out').read_bytes()!=b'provider released original address\n':
        raise SystemExit('module native transfer changed the release address')
    alternate=standalone/'boxes-revision.clyth'
    alternate.write_bytes((standalone/'boxes.clyth').read_bytes()+b'\n// new module revision\n')
    other=standalone/'boxes-revision.cmod'
    public_module('module-new-revision',['build-module',alternate,'--name','boxes','-o',other])
    public_module('reject-stale-module',['build',standalone/'transitive.clyth','--module','boxes='+str(other),
                  '--module','relay='+str(relay),'-o',standalone/'invalid'],1)
    if 'mismatched dependency' not in (work/'reject-stale-module.err').read_text():
        raise SystemExit('module input revision was not checked')
    original=sha(binary);proof.write_text('int32 main() { return false; }\n')
    command('invalid-public-build',rules+['build',proof,'-o',binary],cwd=standalone,expect=1)
    if sha(binary)!=original:raise SystemExit('failed build overwrote previous executable')
    command('distribution-frontend-abi',[audit,candidate/'libexec/frontend'])
    command('distribution-sdk-abi',[audit,candidate/'zig'/f'{os.uname().machine}-linux'/f'zig-{os.uname().machine}-linux-0.16.0/zig'])
    records.append(dict(profile='Clyth V1.0.0 bootstrap',public_cli=True,standalone=True,
                        sdk_version=(work/'zig-version.out').read_text().strip(),sdk_binary=sha(zig),host_sdk_archive_sha256=sha(next((ROOT/'compiler-support/zig'/f'{os.uname().machine}-linux').glob('*.tar.xz'))),
                        native_adapter=sha(nativeobj),production_native=sha(standard),rapidhash_header=sha(rapid),seed_inputs=manifest))
    receipt()
    def verify_placement(release,sdk):
        if select and release.name != (ROOT/'compiler/production-release.txt').read_text().strip():
            raise SystemExit('release identity differs from the qualified production pin')
        index=rules.index(candidate)
        pinned=rules[:index]+[release,'--ro',sdk]+rules[index+1:-1]+[release/'bin/clythc']
        command('public-placement',pinned+['build',hash_case,'-o',standalone/'placed'],cwd=standalone)
        if sha(standalone/'file-hash')!=sha(standalone/'placed'):
            raise SystemExit('final installation changed generated native output')
    public=publish(ROOT,candidate,work/'receipt.json',verify_placement,select=select)
    print('Validated bootstrap-profile compiler:',public,flush=True)
    # Keep the three generations, source and receipts. Fresh runs always recreate
    # their own native and Go caches.
    for path in [seedwork/'cache',work/'zig-global',work/'zig-local',work/'.build',standalone/'.build']:
        if path.is_dir():shutil.rmtree(path)

if __name__=='__main__':run()
