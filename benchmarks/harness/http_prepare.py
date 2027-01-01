# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build versioned concurrent-server adapters outside the sequential benchmark output tree."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from common import COMPILER, SDK, bundled_http_inputs, adapt_http_imports, active, ROOT, BENCH, WORK, digest, environment
import http1

AREA=ROOT/'.build/http-portfolio'
DEPS=AREA/'deps'
SPEC={
 'cpp-beast':('cpp','Boost.Beast / Asio','Boost 1.90.0','cpp/beast/server.cpp',['http1']),
 'rust-hyper':('rust','Hyper / Tokio','Hyper 1.6.0, Tokio 1.44.2','rust/hyper',['http1','h2']),
 'go-fiber':('go','Fiber / fasthttp','Fiber 2.52.9, fasthttp 1.51.0','go/fiber',['http1'])}
def version(args):return subprocess.check_output(args,text=True,stderr=subprocess.STDOUT).splitlines()[0]
def build_h2(folder,native,env):
    folder.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=folder.parent,prefix='pending-h2-') as scratch:
        out=Path(scratch)/'products'
        try:
            subprocess.run([sys.executable,'-B',str(BENCH/'harness/h2_build.py'),'--out',str(out),
                '--compiler',str(COMPILER),*(['--native'] if native else [])],env=env,check=True)
        except subprocess.CalledProcessError:
            if (out/'build.log').is_file():
                log=folder.with_name(folder.name+'.failed.log')
                shutil.copyfile(out/'build.log',log)
                print(f'H2O build diagnostics: {log}',file=sys.stderr,flush=True)
            raise
        # Keep actual historical commands and their build paths in the receipt.
        if folder.exists():
            raise ValueError('incomplete pre-existing H2 products: '+str(folder))
        out.rename(folder)

def build_web_http1(cli, out, env):
    """Build the actual web package and its benchmark application with one SDK."""
    out.mkdir(parents=True,exist_ok=True)
    web=SDK/'share/clyth/stdlib/modules/clyth-http'
    source=BENCH/'clyth/web/inline.clyth'
    adapted=adapt_http_imports(source,out)
    commands=[[cli,'build',adapted,'-o',out/'server']]
    files=[source]
    release=cli.resolve(strict=True).parents[1]
    rec=dict(language='clyth',framework='Clyth web',version=json.loads((web/'package.json').read_text())['version'],
             implementation='clyth-web-http1',protocols=['http1'],release=release.name,
             frontend_sha256=digest(release/'libexec/frontend'),flags=['optimized SDK default','linux-musl'],
             commands=[list(map(str,cmd)) for cmd in commands],
             source_sha256={str(f.relative_to(ROOT)):digest(f) for f in files})
    rec['source_sha256'].update(bundled_http_inputs(), adapted=digest(adapted))
    log=out/'build.log'
    try:
        with log.open('w') as output:
            for cmd in commands:
                subprocess.run(cmd,cwd=out,env=env,check=True,stdout=output,stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError:
        return rec|dict(status='failed',reason=log.read_text(errors='replace')[-2000:],build_log=str(log))
    return rec|dict(status='built',executable_sha256=digest(out/'server'),run=[str(out/'server')])

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--maven',type=Path);ap.add_argument('--fetch',action='store_true')
    ap.add_argument('--campaign-products',type=Path)
    ap.add_argument('--lanes')
    args=ap.parse_args()
    selected=set(args.lanes.split(',')) if args.lanes else set(http1.LANES)|set(SPEC)|{'c-h2o','clyth-h2o','clyth-web-http1'}
    for p in (AREA,DEPS,AREA/'tmp'):p.mkdir(exist_ok=True,parents=True)
    env=environment();env.update(TMPDIR=str(AREA/'tmp'),GOCACHE=str(DEPS/'gocache'),GOPATH=str(DEPS/'gopath'),
        CARGO_TARGET_DIR=str(DEPS/'hyper-target'),CARGO_HOME=str(DEPS/'cargo'),GOMAXPROCS='4')
    if args.fetch:env['GOPROXY']='https://proxy.golang.org'
    env['MAVEN_OPTS']='-Djava.io.tmpdir='+env['TMPDIR']
    # A Clyth-only run has no Java cache. Reuse an existing link even
    # before Maven has populated it, and leave other lanes independent.
    if any(name.startswith('java-') for name in selected):
        cache = WORK/'maven'
        cache.mkdir(exist_ok=True, parents=True)
        link = AREA/'maven'
        if link.is_symlink() and link.resolve() != cache.resolve():
            raise ValueError('unexpected Maven cache link: '+str(link))
        if not link.exists():
            link.symlink_to(cache, target_is_directory=True)
    http1.WORK=AREA
    lanes=json.loads((AREA/'servers.json').read_text()) if (AREA/'servers.json').exists() else {};mvn=str(args.maven.resolve()) if args.maven else shutil.which('mvn')
    for k in http1.LANES:
        if k not in selected:continue
        active('building '+k+' HTTP');rec=http1.build(k,env,mvn);lanes[k]=rec
        rec['protocols']=['http1'] if k in ('cpp-posix','rust-tcp') else ['http1','h2']
        rec['framework']={'cpp-posix':'POSIX synchronous TCP control','rust-tcp':'Rust std::net synchronous TCP control',
            'go-net-http':'Go net/http','node-http':'Node node:http or node:http2 (nghttp2)',
            'kestrel':'ASP.NET Core Kestrel tiered JIT','kestrel-native-aot':'ASP.NET Core Kestrel Native AOT',
            'java-netty':'Netty 4.1.118.Final NIO','java-spring':'Spring Boot 3.4.3 / embedded Tomcat'}[k]
        if rec['status']!='built':continue
        if k=='node-http':rec['libraries']=json.loads(subprocess.check_output(['node','-p','JSON.stringify(process.versions)']))
        if k.startswith('kestrel'):rec['source_sha256']['benchmarks/harness/http/RuntimeStats.cs']=digest(BENCH/'harness/http/RuntimeStats.cs')
    if 'clyth-web-http1' in selected:
        active('building Clyth web HTTP/1.1')
        lanes['clyth-web-http1']=build_web_http1(COMPILER,AREA/'web-http1',env)
    cargo=shutil.which('cargo') or str(DEPS/'usr/bin/cargo')
    cmds={'cpp-beast':['g++','-std=c++20','-O2','-DNDEBUG','-pthread','-I'+str(DEPS/'usr/include'),str(BENCH/'cpp/beast/server.cpp'),'-o',str(DEPS/'beast')],
        'rust-hyper':[cargo,'build','--locked',*(() if args.fetch else ('--offline',)),'--release','-j4','--manifest-path',str(BENCH/'rust/hyper/Cargo.toml')],
        'go-fiber':['go','build','-p','4','-trimpath','-buildvcs=false','-o',str(DEPS/'fiber'),'.']}
    for k,(lang,framework,ver,source,protocols) in SPEC.items():
        if k not in selected:continue
        active('building '+k+' HTTP');cmd=cmds[k]; p=BENCH/source
        files=([p] if p.is_file() else sorted(x for x in p.rglob('*') if x.is_file()))
        rec=dict(language=lang,framework=framework,version=ver,commands=[cmd],protocols=protocols,source_sha256={str(f.relative_to(ROOT)):digest(f) for f in files})
        lanes[k]=rec
        try:
            build_log=DEPS/(k+'-build.log')
            with build_log.open('w') as log:
                subprocess.run(cmd,cwd=BENCH/'go/fiber' if k=='go-fiber' else ROOT,env=env,
                               stdout=log,stderr=subprocess.STDOUT,check=True)
            if k=='rust-hyper':shutil.copyfile(DEPS/'hyper-target/release/clyth-bench-hyper',DEPS/'hyper');(DEPS/'hyper').chmod(0o755)
            exe=DEPS/{'rust-hyper':'hyper','cpp-beast':'beast','go-fiber':'fiber'}[k]
            rec.update(status='built',run=[str(exe)],executable_sha256=digest(exe),runtime_version=version({'cpp':'g++ --version','go':'go version','rust':'rustc --version'}[lang].split()))
        except (OSError,subprocess.CalledProcessError) as err:
            diagnostic=build_log.read_text(errors='replace').strip() if build_log.is_file() else ''
            rec.update(status='unavailable',reason=diagnostic[-2000:] or str(err),build_log=str(build_log))
    if args.campaign_products and selected & {'c-h2o','clyth-h2o'}:
        active('building H2O applications and linking pinned native dependencies')
        if not args.campaign_products.exists():
            build_h2(args.campaign_products,'c-h2o' in selected,env)
        products=json.loads((args.campaign_products/'binaries.json').read_bytes())
        required={'server.ll','clyth-server', 'plaintext.clyth'}
        if 'c-h2o' in selected:required.update(('c-file','c-inline'))
        if not required <= products.keys() or any(digest(args.campaign_products/name)!=sha for name,sha in products.items()):
            raise ValueError('campaign H2O products differ from their committed hashes')
    for k,folder,file,lang,protos in [('c-h2o',WORK/'h2','c-inline','c',['http1','h2']),('clyth-h2o',AREA/'h2-qualified','clyth-server','clyth',['h2'])]:
        if k not in selected:continue
        if args.campaign_products:folder=args.campaign_products
        if k=='c-h2o' and not (folder/file).exists():
            build_h2(folder,True,env)
        if k=='clyth-h2o':
            # Keep historical products; a promoted frontend gets a fresh build tree.
            release=COMPILER.resolve().parents[1]
            if (folder/file).exists() and json.loads((folder/'provenance.json').read_text())[digest(folder/file)]['frontend_sha256']!=digest(release/'libexec/frontend'):
                folder=AREA/('h2-'+release.name)
        if k=='clyth-h2o' and not (folder/file).exists():
            build_h2(folder,False,env)
        exe=folder/file;sha=digest(exe);rec=json.loads((folder/'provenance.json').read_text())[sha]
        lanes[k]=rec|dict(framework='H2O inline / '+('native C' if lang=='c' else 'native Clyth translation'),protocols=protos,executable_sha256=sha,run=[str(exe)],status='built')
    subprocess.run(['go','build','-trimpath','-o',str(DEPS/'load'),str(BENCH/'harness/http/load.go')],env=env,check=True)
    (AREA/'servers.json').write_text(json.dumps(lanes,indent=2)+'\n')
    for k,v in lanes.items():print(k,v['status'],v.get('reason',''),flush=True)
if __name__=='__main__':main()
