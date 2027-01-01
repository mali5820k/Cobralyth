#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise allocation failure in the compiled native trust-store path."""
import argparse, hashlib, json, os, random, re, subprocess, tempfile
from pathlib import Path

P=Path(__file__).resolve().parents[1]
def check(work,out,cli):
    sdk=cli.parent.parent;cc=sdk/'libexec/zig-c.sh'
    env=os.environ|{'ZIG_GLOBAL_CACHE_DIR':str(out/'zig-cache'),'ZIG_LOCAL_CACHE_DIR':str(out/'zig-local')}
    def run(*args,**opts): return subprocess.run(args,check=True,cwd=work,env=env,**opts)
    ca='basicConstraints=critical,CA:true\nkeyUsage=critical,keyCertSign,cRLSign\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n'
    for name,issuer in [('root',None),('issuer','root'),('leaf','issuer')]:
        run('openssl','req','-new','-newkey','rsa:2048','-noenc','-subj','/CN='+name,'-keyout',name+'.key','-out',name+'.csr',capture_output=True)
        (work/'ext').write_text((ca if name!='leaf' else 'subjectAltName=DNS:service.example.test\nkeyUsage=critical,digitalSignature\n')+'certificatePolicies=1.2.3.4\n')
        opts=['-signkey',name+'.key'] if issuer is None else ['-CAkey',issuer+'.key','-CA',issuer+'.pem']
        run('openssl','x509','-req','-in',name+'.csr',*opts,'-set_serial',str(len(name)),'-not_before','260101000000Z','-not_after','280101000000Z','-extfile','ext','-out',name+'.pem',capture_output=True)
        run('openssl','x509','-in',name+'.pem','-outform','DER','-out',name+'.der')
    for name in ('root','issuer'):
        (work/(name+'.db')).write_text(''); (work/(name+'.num')).write_text('01\n')
        (work/(name+'.cnf')).write_text('[ca]\ndefault_ca=issuer\n[issuer]\ncertificate='+name+'.pem\nprivate_key='+name+
            '.key\ndatabase='+name+'.db\ncrlnumber='+name+'.num\ndefault_md=sha256\ndefault_crl_days=2\ncrl_extensions=opts\n[opts]\nauthorityKeyIdentifier=keyid:always\n')
        run('openssl','ca','-batch','-config',name+'.cnf','-gencrl','-crl_lastupdate','20260101000000Z',
            '-crl_nextupdate','20280101000000Z','-out',name+'.crlpem',capture_output=True)
        run('openssl','crl','-in',name+'.crlpem','-outform','DER','-out',name+'.crl')
    (work/'crls.der').write_bytes((work/'issuer.crl').read_bytes()+(work/'root.crl').read_bytes())
    run(cli,'build-module',P,'--name','clyth-tls','-o','clyth-tls.cmod')
    run(cli,'build',P/'tests/cleanup.clyth','--module','clyth-tls=clyth-tls.cmod','--emit-llvm','app.ll','-o','app')
    run('./app')
    objects=[]
    for n in ('clyth-tls',):
        with (work/(n+'.o')).open('wb') as f:run('ar','p',n+'.cmod','unit.o',stdout=f)
        run('objcopy',*[x for sym in ('free','malloc','calloc','realloc') for x in ('--redefine-sym',f'{sym}=observed_{sym}')],n+'.o')
        objects.append(n+'.o')
    run(cc,'-O2','-Wno-override-module','-c','app.ll','-o','app.o')
    for n in ('platform.o','standard.o'):run('objcopy',sdk/'lib'/n,n)
    for n in ('app.o','platform.o','standard.o'):run('objcopy','--redefine-sym','free=observed_free','--redefine-sym','realloc=consumer_realloc',n)
    run(cc,'-O2','-Wl,--gc-sections',*objects,'app.o','platform.o','standard.o',sdk/'lib/allocator.o',P/'tests/module-allocator.c','-pthread','-o','observed')
    def observe(i):
        r=subprocess.run([work/'observed'],cwd=work,env=env|{'CLYTH_FAIL_MODULE_ALLOCATION':str(i)},capture_output=True,timeout=20)
        m=re.search(rb'module allocations=(\d+) injected=(\d+) live=(\d+)',r.stderr)
        if not m or r.returncode!=(9 if i else 0) or int(m[2])!=bool(i) or m[3]!=b'0':
            raise AssertionError((i,r.returncode,r.stderr,r.stdout))
        return int(m[1])
    count=observe(0)
    if count<=600: cases=range(1,count+1)
    else:
        rng=random.Random(20261206)
        cases=sorted(set(range(1,97))|set(range(count-63,count+1))|set(rng.sample(range(1,count+1),192)))
    for i in cases:observe(i)
    return {'moduleSha256':hashlib.sha256((work/'clyth-tls.cmod').read_bytes()).hexdigest(),'visitedOrdinals':count,
            'injectedOrdinals':list(cases),'successfulTypedRejections':len(cases),'liveObservedAllocationsAtExit':0,
            'scope':'malloc/calloc/realloc in the clyth-tls module during a three-certificate RSA path with explicit user policy and two signed direct CRLs'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument("--compiler",required=True,type=Path);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=a.out.resolve()) as tmp:r=check(Path(tmp),a.out.resolve(),a.compiler.resolve())
    (a.out/'cleanup.json').write_text(json.dumps(r,indent=2)+'\n');print(len(r['injectedOrdinals']),r['visitedOrdinals'])
