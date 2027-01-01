#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise the native PKIX candidate against ephemeral local certificate chains."""
import argparse
import datetime
import hashlib
import ipaddress
import random
import json
from pathlib import Path
import subprocess
import tempfile

PACKAGE=Path(__file__).resolve().parents[1]

CA={'basicConstraints':'critical,CA:TRUE','keyUsage':'critical,keyCertSign,cRLSign','subjectKeyIdentifier':'hash','authorityKeyIdentifier':'keyid:always'}
HOST='service.example.test'
SERVER={'basicConstraints':'critical,CA:FALSE','keyUsage':'critical,digitalSignature','subjectAltName':'DNS:'+HOST,'extendedKeyUsage':'serverAuth','subjectKeyIdentifier':'hash','authorityKeyIdentifier':'keyid:always'}

def qualify(work,sdk):
    def run(*argv,check=True):
        p=subprocess.run(argv,cwd=work,capture_output=True,timeout=60)
        if check and p.returncode: raise RuntimeError(f'{argv}: {p.stdout.decode(errors="replace")} {p.stderr.decode(errors="replace")}')
        return p
    def ssl(*argv): return run('openssl',*argv).stdout
    run(sdk,'build-module',PACKAGE,'--name','clyth-tls','-o','clyth-tls.cmod')
    run(sdk,'build',PACKAGE/'tests/client.clyth','--module','clyth-tls=clyth-tls.cmod','-o','client')
    keys={}
    results=[]
    def key(name,cn=None,ec=None):
        alg=['-newkey','rsa:2048'] if not ec else ['-newkey','ec','-pkeyopt','ec_paramgen_curve:'+ec]
        ssl('req','-new','-noenc',*alg,'-subj','/CN='+(cn or name),'-keyout',name+'.key','-out',name+'.csr')
    def issue(name,key,parent=None,ext=CA,opts=()):
        keys[name]=key
        (work/'ext').write_text(''.join(f'{k}={v}\n' for k,v in ext.items()))
        issuer=['-signkey',key+'.key'] if parent is None else ['-CA',parent+'.pem','-CAkey',keys[parent]+'.key']
        ssl('x509','-req','-in',key+'.csr',*issuer,'-days','3',*(() if any(x in ('-sha256','-sha384','-sha512') for x in opts) else ('-sha256',)),'-set_serial',str(len(keys)+100),'-extfile','ext',*opts,'-out',name+'.pem')
        ssl('x509','-in',name+'.pem','-outform','DER','-out',name+'.crt')
    def bundle(names,suffix):return b''.join((work/(n+suffix)).read_bytes() for n in names)
    def case(label,leaf='leaf',pool=('int',),roots=('root',),host=HOST,goal=True,oracle=None,attime=None,mode='path'):
        now=attime or datetime.datetime.now(datetime.timezone.utc)
        for dst,names in [('leaf',[leaf]),('pool',pool),('root',roots)]:
            (work/(dst+'.der')).write_bytes(bundle(names,'.crt'))
            (work/(dst+'-bundle.pem')).write_bytes(bundle(names,'.pem'))
        if mode=='ip': (work/'address.bin').write_bytes(ipaddress.ip_address(host).packed)
        args=['verify','-partial_chain','-no-CApath','-no-CAstore','-CAfile','root-bundle.pem','-purpose','sslserver',('-verify_ip' if mode=='ip' else '-verify_hostname'),host,'-attime',str(int(now.timestamp()))]
        if pool:args+=['-untrusted','pool-bundle.pem']
        ref=run('openssl',*args,'leaf-bundle.pem',check=False)
        native=run(work/'client',host,now.strftime('%Y%m%d%H%M%SZ'),mode,check=False)
        assert native.returncode in (0,1) and (native.returncode==0)==goal,(label,native.returncode,native.stdout)
        if oracle is not None: assert (ref.returncode==0)==oracle,(label,ref.stderr)
        if goal and mode=='path':
            n=ssl('x509','-in',leaf+'.pem','-noout','-modulus').strip().split(b'=')[1]
            assert (work/'authenticated.bin').read_bytes()==bytes.fromhex(n.decode()),label
        results.append({'case':label,'accepted':goal,'opensslAccepted':ref.returncode==0,'diagnostic':native.stdout.decode().strip()})
    for n in ('root','other','int','alt','leafkey'):key(n)
    key('wrong','int')
    issue('root','root');issue('other','other');issue('int','int','root');issue('alt','alt','root')
    issue('cross','int','other');issue('wrong','wrong','root')
    issue('leaf','leafkey','int',SERVER)
    case('valid',oracle=True);case('missing-anchor',roots=('other',),goal=False,oracle=False)
    case('multiple-anchors',roots=('other','root'),oracle=True);case('peer-root-cannot-establish-trust',pool=('root','int'),roots=('other',),goal=False,oracle=False)
    case('configured-intermediate-anchor',roots=('int',),pool=(),oracle=True)
    case('alternate-cross-signed-path',pool=('cross','int'));case('unrelated-peer-cert',pool=('alt','int'),oracle=True)
    case('different-key-same-subject',pool=('wrong','int'),oracle=True)
    case('path-time-future',goal=False,attime=datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=5),oracle=False)
    case('wrong-dns',host='other.test',goal=False,oracle=False)
    issue('wild','leafkey','int',{**SERVER,'subjectAltName':'DNS:*.example.test'})
    case('single-label-wildcard','wild',host='API.Example.Test',oracle=True)
    case('wildcard-multilabel','wild',host='a.b.example.test',goal=False,oracle=False)
    case('wildcard-bare-parent','wild',host='example.test',goal=False,oracle=False)
    issue('subtree','int','root',{**CA,'nameConstraints':'critical,permitted;DNS:.example.test,excluded;DNS:private.example.test'})
    case('permitted-subtree',pool=('subtree',),oracle=True)
    issue('other-san','leafkey','int',{**SERVER,'subjectAltName':'DNS:'+HOST+',DNS:outside.test'})
    case('second-san-outside-subtree','other-san',pool=('subtree',),goal=False,oracle=False)
    issue('excluded','leafkey','int',{**SERVER,'subjectAltName':'DNS:'+HOST+',DNS:private.example.test'})
    case('excluded-second-san','excluded',pool=('subtree',),goal=False,oracle=False)
    case('wildcard-overlaps-excluded-subtree','wild',pool=('subtree',),goal=False)
    issue('root-bound','root',ext={**CA,'basicConstraints':'critical,CA:TRUE,pathlen:0'})
    case('root-path-limit',roots=('root-bound',),goal=False,oracle=False)
    issue('unknown','leafkey','int',{**SERVER,'1.2.3.4':'DER:05:00'})
    issue('critical','leafkey','int',{**SERVER,'1.2.3.4':'critical,DER:05:00'})
    case('noncritical-extension','unknown',oracle=True);case('unknown-critical-extension','critical',goal=False,oracle=False)
    issue('multi-eku','leafkey','int',{**SERVER,'extendedKeyUsage':'serverAuth,clientAuth'})
    case('multiple-eku','multi-eku',oracle=True)
    issue('clientonly','leafkey','int',{**SERVER,'extendedKeyUsage':'clientAuth'})
    case('wrong-eku','clientonly',goal=False,oracle=False)
    pss=['-sigopt','rsa_padding_mode:pss','-sigopt','rsa_pss_saltlen:32']
    issue('pss','leafkey','int',SERVER,pss);case('pss-signature','pss',oracle=True)
    issue('psscert','int','root',CA,pss);case('pss-intermediate',pool=('psscert',),oracle=True)
    for width in (48,64):
        for length in (0,1,31,32,111,112,127,128,129,239,240,255,256,65536):
            data=bytes((i*17+length)%256 for i in range(length)); (work/'leaf.der').write_bytes(data)
            run(work/'client',HOST,'20260101000000Z','hash'+str(width*8))
            assert (work/'hash.bin').read_bytes()==hashlib.new('sha'+str(width*8),data).digest()
    for width,curve in [(256,'prime256v1'),(384,'secp384r1')]:
        cn='ec'+str(width); key(cn,ec=curve); issue(cn,cn)
        ec='ecleaf'+str(width);key(ec,ec=curve); issue(ec,ec,cn,SERVER,['-sha'+str(width)])
        issue('ec-issues-rsa'+str(width),'leafkey',cn,SERVER,['-sha'+str(width)])
        case('ECDSA-CA-RSA-leaf-'+str(width),'ec-issues-rsa'+str(width),pool=(),roots=(cn,),oracle=True)
        case('ECDSA-path-'+str(width),ec,pool=(),roots=(cn,),oracle=True,mode='key')
        happy=work/'input.bin'; signature=work/'signature.bin'
        happy.write_bytes(b' '*64+b'TLS 1.3, server CertificateVerify\0'+bytes(range(32)))
        ssl('dgst','-sha'+str(width),'-sign',ec+'.key','-out',str(signature),str(happy))
        case('ECDSA-CertificateVerify-'+str(width),ec,pool=(),roots=(cn,),oracle=True,mode='proof'+str(width))
        raw=bytearray(signature.read_bytes());raw[-1]^=1;signature.write_bytes(raw)
        case('ECDSA-rejected-proof-'+str(width),ec,pool=(),roots=(cn,),goal=False,oracle=True,mode='proof'+str(width))
        case('legacy-RSA-return-refuses-EC-'+str(width),ec,pool=(),roots=(cn,),goal=False,oracle=True)
    for h in [384,512]:
        issue('rsa-sha'+str(h),'leafkey','int',SERVER,['-sha'+str(h)])
        case('PKCS1v15-sha'+str(h),'rsa-sha'+str(h),oracle=True)
        issue('pss-sha'+str(h),'leafkey','int',SERVER,['-sha'+str(h),'-sigopt','rsa_padding_mode:pss','-sigopt','rsa_pss_saltlen:'+str(h//8)])
        case('RSA-PSS-sha'+str(h),'pss-sha'+str(h),oracle=True)
    issue('ip','leafkey','int',{**SERVER,'subjectAltName':'DNS:'+HOST+',IP:192.0.2.10,IP:2001:db8::1'})
    issue('ipca','int','root',{**CA,'nameConstraints':'critical,permitted;IP:192.0.2.0/255.255.255.0,permitted;IP:2001:db8::/ffff:ffff::,permitted;DNS:example.test'})
    case('ipv4-san','ip',pool=('ipca',),host='192.0.2.10',mode='ip',oracle=True)
    case('ipv6-san','ip',pool=('ipca',),host='2001:db8::1',mode='ip',oracle=True)
    case('wrong-ipv4','ip',host='192.0.2.99',mode='ip',goal=False,oracle=False)
    case('wrong-ipv6','ip',host='2001:db8::3',mode='ip',goal=False,oracle=False)
    issue('excludedip','int','root',{**CA,'nameConstraints':'critical,excluded;IP:2001:db8::/ffff:ffff::'})
    case('dns-match-cannot-bypass-excluded-ip','ip',pool=('excludedip',),goal=False,oracle=False)
    case('absent-ip-names-allowed',pool=('excludedip',),oracle=True)
    issue('dn-int','int','root')
    ssl('req','-new','-key','int.key','-out','newdn.csr','-subj','/CN= INT ')
    (work/'newdn.key').write_bytes((work/'int.key').read_bytes())
    issue('int-normalized','newdn','root')
    case('issuer-ascii-case-normalization',pool=('int-normalized',),oracle=True)
    # Permit an empty leaf subject exclusively when the SAN is present and critical.
    ssl('req','-new','-key','leafkey.key','-out','empty.csr','-subj','/')
    (work/'empty.key').write_bytes((work/'leafkey.key').read_bytes())
    issue('empty-ok','empty','int',{**SERVER,'subjectAltName':'critical,DNS:'+HOST})
    issue('empty-no','empty','int',SERVER)
    case('critical-san-empty-subject','empty-ok',oracle=True)
    case('empty-subject-noncritical-san','empty-no',goal=False)
    # Local enterprise policy, enforced against the selected issuer path.
    oid="1.2.3.4"; raw_oid="2a0304";other="1.2.3.5"
    issue("policyca","int","root",{**CA,"certificatePolicies":oid})
    issue("policyalt","int","root",{**CA,"certificatePolicies":other})
    issue("require","int","root",{**CA,"certificatePolicies":oid,"policyConstraints":"critical,requireExplicitPolicy:0"})
    issue("inhibit","int","root",{**CA,"certificatePolicies":oid,"inhibitAnyPolicy":"critical,0"})
    issue("mapping","int","root",{**CA,"certificatePolicies":oid,"policyMappings":oid+":"+other})
    issue("policy","leafkey","int",{**SERVER,"certificatePolicies":oid})
    issue("different","leafkey","int",{**SERVER,"certificatePolicies":other})
    issue("any","leafkey","int",{**SERVER,"certificatePolicies":"2.5.29.32.0"})
    def policy_case(label, terminal, authorities, asked=raw_oid, goal=True, openssl_goal=None):
        (work/"leaf.der").write_bytes(bundle([terminal],".crt")); (work/"pool.der").write_bytes(bundle(authorities,".crt"))
        (work/"root.der").write_bytes(bundle(["root"],".crt")); (work/"crls.der").write_bytes(b"")
        (work/"policy-chain.pem").write_bytes(bundle(authorities,".pem"))
        utc=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%SZ")
        res=run(work/"client",HOST,utc,"policy",asked,check=False)
        assert res.returncode in (0,1) and (res.returncode==0)==goal,(label,res.returncode,res.stdout,res.stderr)
        oracle=None
        if openssl_goal is not None:
            o=run("openssl","verify","-CAfile","root.pem","-untrusted","policy-chain.pem","-no-CApath","-no-CAstore",
                  "-purpose","sslserver","-verify_hostname",HOST,"-policy",oid,"-explicit_policy",terminal+".pem",check=False)
            oracle=o.returncode==0
            assert oracle==openssl_goal,(label,o.stdout,o.stderr)
        results.append({"case":label,"accepted":goal,"opensslAccepted":oracle,"diagnostic":res.stdout.decode().strip()})
    policy_case("concrete-policy-path","policy",["policyca"],openssl_goal=True)
    policy_case("alternate-issuer-same-key-path","policy",["policyalt","policyca"])
    policy_case("policy-missing-from-leaf","leaf",["policyca"],goal=False,openssl_goal=False)
    policy_case("policy-missing-from-intermediate","policy",["int"],goal=False,openssl_goal=False)
    policy_case("wrong-terminal-policy","different",["policyca"],goal=False,openssl_goal=False)
    policy_case("explicit-policy-required-by-issuer","policy",["require"],openssl_goal=True)
    policy_case("any-policy-inhibited-with-concrete-chain","policy",["inhibit"],openssl_goal=True)
    policy_case("explicit-policy-offered-through-anyPolicy","any",["policyca"],openssl_goal=True)
    policy_case("inhibited-anyPolicy-rejected","any",["inhibit"],goal=False,openssl_goal=False)
    policy_case("mapped-policy-domain","different",["mapping"],openssl_goal=True)
    policy_case("mapped-domain-cannot-use-issuer-policy","policy",["mapping"],goal=False,openssl_goal=False)
    issue("blockmap","int","root",{**CA,"certificatePolicies":oid,"policyConstraints":"critical,inhibitPolicyMapping:0"})
    issue("allowmap","int","root",{**CA,"certificatePolicies":oid,"policyConstraints":"critical,inhibitPolicyMapping:1"})
    issue("lower","alt","int",{**CA,"certificatePolicies":oid,"policyMappings":oid+":"+other})
    issue("mapped-leaf","leafkey","alt",{**SERVER,"certificatePolicies":other})
    issue("unmapped-leaf","leafkey","alt",{**SERVER,"certificatePolicies":oid})
    policy_case("inherited-mapping-inhibition","mapped-leaf",["blockmap","lower"],goal=False,openssl_goal=False)
    policy_case("inherited-mapping-allowed-once","mapped-leaf",["allowmap","lower"],openssl_goal=True)
    policy_case("mapped-issuer-policy-no-fallback","unmapped-leaf",["allowmap","lower"],goal=False,openssl_goal=False)
    issue("many","int","root",{**CA,"certificatePolicies":oid,"policyMappings":oid+":"+other+","+oid+":1.2.3.6"})
    issue("third-policy","leafkey","int",{**SERVER,"certificatePolicies":"1.2.3.6"})
    policy_case("one-issuer-policy-several-subject-policies","third-policy",["many"],openssl_goal=True)
    issue("nosuch","int","root",{**CA,"certificatePolicies":other,"policyMappings":oid+":1.2.3.6"})
    policy_case("mapping-unasserted-issuer-policy","third-policy",["nosuch"],goal=False,openssl_goal=False)
    for bad in ("","551d2000","8080","8f","g1","123"):
        policy_case("invalid-requested-policy-"+bad,"policy",["policyca"],asked=bad,goal=False)
    # Bounded, deterministic conformance fuzzing of a disposable certificate.
    (work/'root.der').write_bytes(bundle(['root'],'.crt'));(work/'pool.der').write_bytes(bundle(['int'],'.crt'))
    original=bundle(['leaf'],'.crt'); rng=random.Random(20261206); utc=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d%H%M%SZ')
    samples=set()
    for _ in range(160):
        mutated=bytearray(original); pos=rng.randrange(len(mutated));mutated[pos]^=1<<rng.randrange(8);samples.add(bytes(mutated))
    for _ in range(64):
        samples.add(original[:rng.randrange(len(original))]);samples.add(rng.randbytes(rng.randrange(1,1024)))
    for data in sorted(samples):
        (work/'leaf.der').write_bytes(data)
        rejected=run(work/'client',HOST,utc,'path',check=False)
        assert rejected.returncode==1 and rejected.stdout,(data[:6],rejected.returncode)
    return {'qualifiedModule':hashlib.sha256((work/'clyth-tls.cmod').read_bytes()).hexdigest(),'sdk':json.loads(run(sdk,'--metadata').stdout)['release'],'openssl':ssl('version').decode().strip(),'derFuzz':{'seed':20261206,'uniqueInputs':len(samples),'typedRejections':len(samples)},'digestDifferentials':28,'cases':results}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);p.add_argument('--compiler',type=Path,required=True)
    
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.out.resolve()) as tmp: result=qualify(Path(tmp),a.compiler.resolve())
    (a.out/'qualification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f"{len(result['cases'])} native X.509 cases passed.")
