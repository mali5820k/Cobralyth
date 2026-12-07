# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build offline benchmark applications into .build and record every release input."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
from common import active, BENCH, ROOT, WORK, digest, environment, languages

PROGRAM = {'clyth':'collections.clyth','c':'collections.c','cpp':'collections.cpp','go':'collections.go',
           'rust':'collections.rs','csharp':'Collections.csproj','java':'CollectionsBench.java','javascript':'collections.mjs'}


def build(selection):
    env=environment()
    release=(ROOT/'dist/clythc').resolve(strict=True).parents[1]
    if release.name!=(ROOT/'compiler/production-release.txt').read_text().strip():
        raise ValueError('public release differs from the qualified compiler')
    result={}
    for lane in selection:
        active('building '+lane+' collections')
        aot = lane == "csharp-aot"
        lang = "csharp" if aot else lane
        src=BENCH/lang/PROGRAM[lang]
        out=WORK/'apps'/lane
        out.mkdir(parents=True,exist_ok=True)
        exe=out/'app'
        sdk=next(release.glob('zig/*/*/zig'))
        builder={'clyth':str(release/'bin/clythc'),'c':str(release/'libexec/zig-c.sh'),'cpp':'g++','go':'go',
                 'rust':'rustc','java':'javac','csharp':'dotnet','javascript':'node'}[lang]
        rec=result[lane]={'language':lang,'source_sha256':{str(src.relative_to(ROOT)):digest(src)}}
        javac_module = lang=='java' and not shutil.which(builder) and shutil.which('java') and 'jdk.compiler@' in subprocess.check_output(['java','--list-modules'],text=True)
        if javac_module: builder='java'
        if not shutil.which(builder):
            rec.update(status='unavailable',reason=f'{builder} missing from PATH');continue
        cmd={
            'clyth':[builder,'build',src,'-o',exe],
            'c':[builder,'-O2','-g0','-I'+str(ROOT/'third-party/cc'),'-I'+str(ROOT/'third-party/rapidhash'),src,'-o',exe],
            'cpp':[builder,'-std=c++20','-O2','-DNDEBUG',src,'-o',exe],
            'rust':[builder,'-C','opt-level=2','--edition','2021',src,'-o',exe],
            'go':[builder,'build','-trimpath','-buildvcs=false','-o',exe,src],
            'java':[builder,*(['-m','jdk.compiler/com.sun.tools.javac.Main'] if javac_module else []),'-g:none','-d',out,src],
            'javascript':[builder,'--check',src],
            'csharp':[builder,'build',src,'-c','Release','-o',out,'--artifacts-path',out/'intermediate',
                      '-p:NuGetAudit=false','-p:UseSharedCompilation=false','--disable-build-servers'],
        }[lang]
        if lang=='csharp':
            config = out/'NuGet.Config'
            config.write_text('<configuration><packageSources><clear/></packageSources></configuration>')
            cmd += ['--configfile', config]
            info = subprocess.check_output([builder,'--info'], env=env, text=True)
            rid = re.search(r'^\s*RID:\s*(\S+)',info,re.M)
            runtime = re.search(r'^\s*Microsoft.NETCore.App (11\.\S+) \[',info,re.M)
            if not runtime:
                rec.update(status='unavailable',reason='Microsoft.NETCore.App 11 runtime missing')
                continue
            rec.update(runtime_version=runtime[1],target_framework='net11.0',
                       implementation='dotnet-native-aot' if aot else 'dotnet-tiered-jit')
            if aot:
                if not rid:
                    raise RuntimeError('dotnet --info did not identify the host runtime identifier')
                cmd[1]='publish'
                cmd += ['-r',rid[1],'-p:PublishAot=true','-p:StripSymbols=true','--self-contained','true']
                local_feed=Path(shutil.which(builder)).resolve().parent/'library-packs'
                if local_feed.is_dir():
                    cmd += ['--source',local_feed]
            rec['source_sha256']['benchmarks/csharp/Collections.cs']=digest(src.with_suffix('.cs'))
        if lang=='c':
            for name in ['third-party/cc/cc.h','third-party/rapidhash/rapidhash.h']:
                rec['source_sha256'][name]=digest(ROOT/name)
        runargs={'java':['java','-cp',out,'CollectionsBench'],'javascript':[builder,src],
                 'csharp':[builder,out/'Collections.dll']}.get(lang,[exe])
        if aot:
            runargs=[out/'Collections']
        flags={'clyth':['-O2','-g0','linux-musl','LTO off'],'c':['-O2','linux-musl','LTO off'],
               'cpp':['-std=c++20','-O2','-DNDEBUG'],'rust':['opt-level=2'],'go':['default optimized','CGO_ENABLED=0'],
               'java':['default tiered JVM'],'csharp':['Release','default tiered .NET'],'javascript':['default V8 JIT']}[lang]
        if aot:
            flags=['Release','Native AOT',rid[1]]
        if lang=='rust':
            rec['rustc_verbose']=subprocess.check_output([builder,'-Vv'],env=env,text=True).strip()
        version=([sdk,'version'] if lang in ('c','clyth') else [builder,'version' if lang=='go' else '--version'])
        ver=subprocess.run(version,capture_output=True,text=True,env=env,check=True)
        rec.update(flags=flags,version=(ver.stdout or ver.stderr).splitlines()[0],command=list(map(str,cmd)),
                   tool_sha256=digest(shutil.which(builder)))
        if lang=='clyth':
            rec.update(release=release.name,frontend_sha256=digest(release/'libexec/frontend'))
        if lang=='csharp':
            rec['version'] += ' / '+rec['runtime_version']
        proc=subprocess.run(cmd,cwd=out,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        (out/'build.log').write_text(proc.stdout)
        if proc.returncode:
            missing=aot and any(token in proc.stdout.lower() for token in ('nu1101','nu1301','unable to find package','platform linker','no native toolchain'))
            rec.update(status='unavailable' if missing else 'failed',reason=proc.stdout[-1500:]);continue
        product={'javascript':src,'csharp':out/'Collections.dll','java':out/'CollectionsBench.class'}.get(lang,exe)
        if aot:
            product=out/'Collections'
            if product.read_bytes()[:4] != b'\x7fELF':
                raise ValueError('Native AOT output is not an ELF executable')
        if lang=='javascript':
            snapshot=out/src.name
            shutil.copyfile(src,snapshot)
            if digest(snapshot)!=rec['source_sha256'][str(src.relative_to(ROOT))]:
                raise ValueError('Node source changed during build')
            runargs=[builder,snapshot];product=snapshot
        artifacts=[product]
        if lang=='java':artifacts=sorted(out.glob('CollectionsBench*.class'))
        if lang=='csharp' and not aot:artifacts.extend([out/'Collections.deps.json',out/'Collections.runtimeconfig.json'])
        rec.update(status='built',executable_sha256=digest(product),artifacts_sha256={f.name:digest(f) for f in artifacts},run=list(map(str,runargs)))
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--languages')
    args=ap.parse_args(); result=build(languages(args.languages))
    print(json.dumps(result,indent=2));raise SystemExit(any(r['status']=='failed' for r in result.values()))
