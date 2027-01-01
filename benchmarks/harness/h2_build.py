# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build the HTTP/2 Clyth application; optionally rebuild both native C controls from pinned source."""
import argparse
import json
import os
import shutil
import subprocess
import tarfile
from pathlib import Path
from common import COMPILER, bundled_http_inputs, adapt_http_imports, BENCH, ROOT, WORK, digest, environment


def write_receipt(out,cli,outputs):
    files=[BENCH/'clyth/h2o/plaintext.clyth']
    release=cli.resolve().parents[1]
    flags=['-O2','linux-musl','LTO off']
    provenance={digest(out/'clyth-server'):dict(language='clyth',implementation='h2o-clyth',release=release.name,
              frontend_sha256=digest(release/'libexec/frontend'),flags=flags,version=subprocess.check_output([cli,'--version'],text=True).strip()+' / Zig 0.16.0',
              source_sha256={str(f.relative_to(ROOT)):digest(f) for f in files})}
    provenance[digest(out/'clyth-server')]['source_sha256'].update(bundled_http_inputs(), adapted=digest(out/'plaintext.clyth'))
    if 'c-file' in outputs:
        vendor=ROOT/'third-party/h2o-bench'
        for name,kind in [('c-file','h2o-c-file'),('c-inline','h2o-c-inline')]:
            inputs={line.split()[1]:line.split()[0] for line in (vendor/'SHA256SUMS').read_text().splitlines()}
            if name=='c-inline':
                app=BENCH/'c/h2o/inline-response.c';inputs[str(app.relative_to(ROOT))]=digest(app)
            provenance[digest(out/name)]=dict(language='c',implementation=kind,flags=flags,source_sha256=inputs,
                         version='H2O 8c95f0682c3ff573c8ab6451ed3587b82eb15a4d / Zig 0.16.0')
    (out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    (out/'binaries.json').write_text(json.dumps({n:digest(out/n) for n in outputs},indent=2)+'\n')


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--native',action='store_true');ap.add_argument('--keep-build',action='store_true')
    ap.add_argument('--out',type=Path,default=WORK/'h2');ap.add_argument('-j',type=int,default=4)
    ap.add_argument('--compiler',type=Path,default=COMPILER)
    args=ap.parse_args();out=args.out.resolve()
    if out.exists() and any(out.iterdir()):ap.error('use a fresh output directory for a source build')
    if args.j<1:ap.error('job count must be positive')
    out.mkdir(parents=True,exist_ok=True)
    env=environment();log=out/'build.log';steps=[]
    def run(*cmd,cwd=out):
        step=list(map(str,cmd));steps.append(step)
        (out/'commands.json').write_text(json.dumps(steps,indent=2))
        with log.open('a') as stream:
            subprocess.run(step,env=env,cwd=cwd,stdout=stream,stderr=subprocess.STDOUT,check=True)
    cli=args.compiler.resolve(strict=True)
    if cli != COMPILER.resolve(strict=True):
        raise ValueError('different SDK selected for HTTP and collections')
    adapted=adapt_http_imports(BENCH/'clyth/h2o/plaintext.clyth',out)
    run(cli,'build',adapted,'--emit-llvm',out/'server.ll','-o',out/'clyth-server')
    outputs=['plaintext.clyth','server.ll','clyth-server']
    if args.native:
        vendor=ROOT/'third-party/h2o-bench';sources={}
        for line in (vendor/'SHA256SUMS').read_text().splitlines():
            expected,name=line.split();archive=vendor/name
            if digest(archive)!=expected:raise ValueError(f'wrong source digest for {name}')
            with tarfile.open(archive) as tar:
                prefix=tar.getmembers()[0].name.split('/')[0]
                tar.extractall(out/'sources',filter='data')
            sources[name.split('-')[0]]=out/'sources'/prefix
        cc=ROOT/'scripts/zig-release.sh';cxx=ROOT/'scripts/zig-release-cxx.sh'
        env.update(CC=str(cc),CXX=str(cxx),AR=str(ROOT/'scripts/zig-ar.sh'),CFLAGS='-O2 -g0',LDFLAGS='-static')
        z=out/'zlib';ssl=out/'openssl';jobs='-j'+str(args.j)
        run('./configure','--static','--prefix='+str(z),cwd=sources['zlib'])
        run('make',jobs,'install',cwd=sources['zlib'])
        run('./Configure','linux-x86_64','no-shared','no-tests','--prefix='+str(ssl),'--libdir=lib',cwd=sources['openssl'])
        run('make',jobs,'build_libs',cwd=sources['openssl']);run('make',jobs,'install_dev',cwd=sources['openssl'])
        h=sources['h2o'];b=out/'native-build'
        switches=('AEGIS','BROTLI','CCACHE','DTRACE','FUSION','IO_URING','KTLS','MPTCP','MRUBY','ZSTD')
        # The pinned Zig linker can crash writing CMake's optional link depfile.
        # This is always a fresh native control build; Ninja still tracks compile inputs.
        run('cmake','-G','Ninja','-S',h,'-B',b,'-DCMAKE_BUILD_TYPE=Release','-DCMAKE_LINK_DEPENDS_USE_LINKER=OFF',
            '-DCMAKE_C_COMPILER='+str(cc),'-DCMAKE_CXX_COMPILER='+str(cxx),'-DCMAKE_C_FLAGS_RELEASE=-O2 -g0 -DNDEBUG',
            '-DOPENSSL_USE_STATIC_LIBS=ON','-DOPENSSL_ROOT_DIR='+str(ssl),'-DOPENSSL_INCLUDE_DIR='+str(ssl/'include'),
            '-DOPENSSL_CRYPTO_LIBRARY='+str(ssl/'lib/libcrypto.a'),'-DOPENSSL_SSL_LIBRARY='+str(ssl/'lib/libssl.a'),
            '-DZLIB_INCLUDE_DIR='+str(z/'include'),'-DZLIB_LIBRARY='+str(z/'lib/libz.a'),*['-DWITH_'+x+'=OFF' for x in switches])
        run('cmake','--build',b,'--target','h2o','libh2o-evloop','--parallel',args.j)
        includes=['include','deps/picotls/include','deps/quicly/include','deps/yaml/include','deps/yoml','deps/cloexec']
        run(cc,'-std=c99','-D_GNU_SOURCE','-DH2O_USE_LIBUV=0','-pthread',*['-I'+str(h/i) for i in includes],
            '-I'+str(ssl/'include'),'-I'+str(z/'include'),BENCH/'c/h2o/inline-response.c',b/'libh2o-evloop.a',
            z/'lib/libz.a',ssl/'lib/libssl.a',ssl/'lib/libcrypto.a',z/'lib/libz.a','-lm','-ldl','-o',out/'c-inline')
        shutil.copy2(b/'h2o',out/'c-file');outputs+=['c-file','c-inline']
    for server in ('clyth-server','c-inline','c-file'):
        if server in outputs:
            run(ROOT/'scripts/audit_no_gnu_abi.sh',out/server)
    write_receipt(out,cli,outputs)
    if args.native and not args.keep_build:
        for name in ('sources','native-build','openssl','zlib'):
            shutil.rmtree(out/name)
    print(out/'binaries.json')
if __name__=='__main__':main()
