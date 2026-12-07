#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise package resolution, offline installation, tamper rejection and native builds."""
import shutil
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import threading
import tempfile

ROOT=Path(__file__).resolve().parents[3]
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('cli',type=Path);ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--compiler',type=Path,default=ROOT/'dist/clythc')
    ap.add_argument('--https',action='store_true',help='exercise a real local HTTPS registry with a test CA')
    args=ap.parse_args(); sdk=args.compiler.resolve(); cli=args.cli.resolve(); out=args.out.resolve(); out.mkdir(parents=True,exist_ok=True)
    checks=[]
    with tempfile.TemporaryDirectory(dir=out) as td:
        w=Path(td); registry=w/'release registry'; lock=w/'lock'; dest=w/'packages with spaces'
        def run(*argv,ok=True):
            result=subprocess.run(argv,cwd=w,capture_output=True)
            assert (result.returncode==0)==ok,(argv,result.stdout,result.stderr)
            return result
        def pkg(*argv,ok=True):
            return run(cli,'--registry',registry,*argv,ok=ok)
        def publish(name,version,source,deps=(),ok=True):
            path=w/(name+'-'+version);path.mkdir(exist_ok=True)
            (path/'module.clyth').write_text(source+'\n')
            (path/'nested').mkdir(exist_ok=True)
            (path/'nested/header.clyth').write_bytes(b'// a second source, preserving exact bytes')
            (path/'sources.txt').write_text('nested/header.clyth\nmodule.clyth\n')
            (path/'LICENSE').write_bytes((ROOT/'LICENSE').read_bytes())
            (path/'package.json').write_text(json.dumps(dict(name=name,version=version,dependencies=deps,license='MIT',credits=['Clyth project'])))
            return pkg('publish',path,ok=ok)
        publish('base','1.0.0','int32 number() { return 41; }')
        publish('app','1.1.0','import base\nint32 answer() { return number()+1; }',['base@1.0.0'])
        resources=w/'companion';resources.mkdir()
        (resources/'sources.txt').write_text('module.clyth\n')
        (resources/'module.clyth').write_text('int32 result() { return 42; }\n')
        (resources/'LICENSE').write_bytes((ROOT/'LICENSE').read_bytes())
        (resources/'data').mkdir()
        script=resources/'data/setup.sh'
        script.write_text('exit 17\n')
        script.chmod(0o755)
        (resources/'data/link').symlink_to(script)
        (resources/'alias').symlink_to(resources/'data',target_is_directory=True)
        large=resources/'data/large'
        with large.open('wb') as f:
            f.truncate(4*1024*1024+1)
        meta=dict(name='companion',version='1.0.0',dependencies=[],license='MIT',credits=['Clyth project'])
        for invalid in [
            ['../elsewhere'], ['/etc/passwd'], ['sources.zip'], ['sources.txt.licenses.json'],
            ['module.clyth.licenses.json'], ['package.json'], ['LICENSE'], ['notices.json'],
            ['module.clyth'], ['module.clyth/child'], ['data/setup.sh','data/setup.sh'],
            ['data','data/setup.sh'], ['data/link'], ['alias/setup.sh'], ['data/large'],
        ]:
            (resources/'package.json').write_text(json.dumps(dict(meta,resources=invalid)))
            pkg('publish',resources,ok=False)
        checks.append('resource path, duplicate, source/metadata overlap, symlink and size rejection')
        (resources/'package.json').write_text(json.dumps(dict(meta,resources=['data/setup.sh'])))
        before=script.read_bytes()
        pkg('publish',resources)
        rl=w/'companion.lock'; package_dest=w/'companion install'
        pkg('lock','companion@1.0.0','-o',rl)
        def verify_resource(ok=True):
            pkg('sync',rl,'--dest',package_dest,ok=ok)
        verify_resource()
        installed=package_dest/'current/companion@1.0.0/data/setup.sh'
        assert installed.read_bytes()==before and not os.access(installed,os.X_OK)
        installed.write_bytes(b'edited')
        verify_resource(False)
        installed.write_bytes(before)
        installed.chmod(0o755)
        verify_resource(False)
        installed.unlink();installed.symlink_to(script)
        verify_resource(False)
        installed.unlink();installed.write_bytes(before)
        verify_resource()
        checks.append('inert resource installation and offline byte, file type and mode verification')
        # Real SDK sidecars carry the pinned upstream implementation notice.
        # Publication must retain it even if a package declares only its own MIT license.
        original_sha=ROOT/'packages/incubator/sha256'
        adapted=w/'adapted';adapted.mkdir()
        for filename in ['sha256.clyth','sources.txt','sha256.clyth.licenses.json','sources.txt.licenses.json']:
            shutil.copyfile(original_sha/filename,adapted/filename)
        shutil.copyfile(ROOT/'LICENSE',adapted/'LICENSE')
        (adapted/'package.json').write_text(json.dumps(dict(name='publicsha',version='0.1.0',
                                                      license='MIT',credits=['Clyth project'])))
        upstream=json.loads((adapted/'sources.txt.licenses.json').read_text())['components'][0]
        conflicting=dict(upstream,revision='inconsistent copy')
        sidecar=adapted/'sha256.clyth.licenses.json'
        sidecar.write_text(json.dumps(dict(schemaVersion=1,components=[conflicting])))
        rejected=pkg('publish',adapted,ok=False)
        assert b'inconsistent license records' in rejected.stderr
        shutil.copyfile(original_sha/sidecar.name,sidecar)
        pkg('publish',adapted)
        delivery=w/'sha install'
        pkg('install','publicsha@0.1.0','--dest',delivery)
        sha=delivery/'current/publicsha@0.1.0'
        run(sdk,'build-module',sha,'--name','sha256','-o',w/'sha256.cmod')
        compiled=json.loads((w/'sha256.cmod.licenses.json').read_text())['components']
        assert [row for row in compiled if row['id']==upstream['id']]==[upstream]
        assert any(row['id']=='publicsha@0.1.0' for row in compiled)
        checks.append('derived package notice union, conflict rejection and compiled module attribution')
        assert pkg('search','bas').stdout==b'base@1.0.0\n';checks.append('prefix discovery')
        pkg('lock','app@1.1.0','-o',lock)
        original=lock.read_bytes(); assert original.startswith(b'clythp-index-v1\nbase@1.0.0\t')
        pkg('lock','app@1.1.0','-o',lock);assert lock.read_bytes()==original
        checks.append('reproducible dependency-first lock')
        pkg('install','app@1.1.0','--dest',w/'one command')
        assert (w/'one command/current/lock').read_bytes()==original
        checks.append('one-command installation preserves the lock')
        sync=lambda:pkg('sync',lock,'--dest',dest)
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _:sync(),range(2)))
        current=dest/'current';assert current.is_symlink()
        assert hashlib.blake2b(original,digest_size=32).hexdigest()==current.resolve().name
        checks.append('concurrent atomic installation')
        base=current/'base@1.0.0/module.clyth';app=current/'app@1.1.0/module.clyth'
        assert (base.parent/'nested/header.clyth').read_bytes()==b'// a second source, preserving exact bytes'
        run(sdk,'build-module',base.parent,'--name','base','-o','base.cmod')
        run(sdk,'build-module',app.parent,'--module','base=base.cmod','--name','app','-o','app.cmod')
        (w/'main.clyth').write_text('import app\nint32 main() { return answer()-42; }')
        run(sdk,'build','main.clyth','--module','base=base.cmod','--module','app=app.cmod','-o','run')
        run(w/'run'); notices=json.loads((w/'run.licenses.json').read_bytes())['components']
        assert {r['id'] for r in notices}>={'base@1.0.0','app@1.1.0'}
        checks.append('offline native module compilation and transitive license notices')
        pkg('publish',w/'base-1.0.0',ok=False);checks.append('immutable package version')
        publish('base','2.0.0','int32 number() { return 0; }')
        publish('conflict','1.0.0','int32 other() {return 0;}',['app@1.1.0','base@2.0.0'])
        assert b'conflicting' in pkg('lock','conflict@1.0.0','-o',lock,ok=False).stderr
        assert lock.read_bytes()==original
        publish('cycle','1.0.0','int32 cycle() {return 0;}',['cycle@1.0.0'])
        assert b'cycle' in pkg('lock','cycle@1.0.0','-o',lock,ok=False).stderr
        publish('missing','1.0.0','int32 missing() {return 0;}',['absent@1.0.0'])
        assert b'missing dependency' in pkg('lock','missing@1.0.0','-o',lock,ok=False).stderr
        checks.append('cycle, conflicting versions and missing dependency reject without replacing lock')
        if args.https:
            cert=w/'cert.pem'; key=w/'key.pem'
            run('openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost','-keyout',key,'-out',cert)
            class QuietHandler(SimpleHTTPRequestHandler):
                def log_message(self,*args): pass
            with ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=registry)) as server:
                tls=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);tls.load_cert_chain(cert,key)
                server.socket=tls.wrap_socket(server.socket,server_side=True)
                worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
                try:
                    url=f'https://localhost:{server.server_port}'
                    env=dict(os.environ,CURL_CA_BUNDLE=str(cert),NO_PROXY='localhost')
                    subprocess.run([cli,'--registry',url,'sync',lock,'--dest',w/'remote'],cwd=w,env=env,check=True,capture_output=True)
                    assert (w/'remote/current/lock').read_bytes()==original
                    bad=subprocess.run([cli,'--registry',url,'search','base'],cwd=w,env=dict(env,CURL_CA_BUNDLE=str(w/'missing-ca')),capture_output=True)
                    assert bad.returncode!=0
                finally:
                    server.shutdown();worker.join()
            checks.append('local HTTPS registry, verified CA and failure with missing trust root')
        srcid=original.decode().splitlines()[1].split('\t')[1]
        (registry/'objects'/srcid).write_bytes(b'corrupt')
        pkg('sync',lock,'--dest',w/'fresh',ok=False); assert not (w/'fresh/current').exists()
        checks.append('corrupt downloaded content rejected atomically')
        registry.rename(w/'gone');sync();checks.append('installed closure reverified offline')
        base.write_text('altered');pkg('sync',lock,'--dest',dest,ok=False);checks.append('corrupt installed source rejected')
    (out/'receipt.json').write_text(json.dumps(dict(checks=checks,release=json.loads(subprocess.check_output([sdk,'--metadata']))['release']),indent=2)+'\n')
if __name__=='__main__':
    main()
