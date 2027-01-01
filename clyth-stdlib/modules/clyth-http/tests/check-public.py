# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare a public registry and its named GitHub Release asset with the independent system HTTPS client."""
import argparse,hashlib,http.client,json,ssl,subprocess,urllib.parse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--app',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
p.add_argument('--pem',type=Path,default=Path('/etc/ssl/certs/ca-certificates.crt'));args=p.parse_args()
app=args.app.resolve(strict=True);out=args.out.resolve();out.mkdir(parents=True,exist_ok=True);pem=args.pem.resolve(strict=True)
context=ssl.create_default_context(cafile=str(pem))
def reference(url):
    trail=[]
    for hop in range(6):
        u=urllib.parse.urlsplit(url);assert u.scheme=='https' and not u.username and not u.password and not u.fragment
        target=u.path or '/';target+=('?'+u.query) if u.query else ''
        conn=http.client.HTTPSConnection(u.hostname,u.port or 443,timeout=12,context=context)
        try:
            conn.request('GET',target,headers={'Accept-Encoding':'identity','User-Agent':'Clyth-native-qualification'})
            r=conn.getresponse();trail.append(dict(host=u.hostname,status=r.status))
            if r.status==200:
                body=r.read(8388609);assert len(body)<=8388608;return body,trail
            assert r.status in (301,302,303,307,308)
            url=urllib.parse.urljoin(url,r.getheader('Location'))
        finally:conn.close()
    raise RuntimeError('too many redirects')
def check(label,url,sha=None,blake=None):
    data,trail=reference(url);dest=out/(label+'.bin');result=subprocess.run([app,pem,url,dest],capture_output=True,timeout=150)
    digest=hashlib.sha256(data).hexdigest();b2=hashlib.blake2b(data,digest_size=32).hexdigest()
    match=result.returncode==0 and dest.read_bytes()==data
    row={'url':url,'nativeExit':result.returncode,'referenceHops':trail,'bytes':len(data),'sha256':digest,'blake2b256':b2,'identical':match}
    if result.returncode:row['nativeDiagnostic']=(result.stdout+result.stderr).decode(errors='replace')[:240]
    print(json.dumps(row),flush=True);(out/(label+'.json')).write_text(json.dumps(row,indent=2)+'\n')
    assert match and (not sha or sha==digest) and (not blake or blake==b2)
    return data
index=check('index','https://raw.githubusercontent.com/mali5820k/clythp-public-registry/main/clyth-repo-store.json')
item=next(row for row in json.loads(index)['packages'] if row['name']=='clyth-http' and row['version']==json.loads((Path(__file__).resolve().parents[1]/'package.json').read_text())['version'])
check('archive',item['source'],item.get('sourceSha256'),item['sourceBlake2b256'])
check('notices',item['notices'],item.get('noticesSha256'),item['noticesBlake2b256'])
