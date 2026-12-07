# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Independently execute a mixed byte/tag/unaligned-word regression in production Kite."""
import argparse
import json
import re
import subprocess
from pathlib import Path
from build import ROOT,HERE,sha
from measure import toolchain

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('chain',type=Path)
    ap.add_argument('out',type=Path)
    args=ap.parse_args()
    chain=args.chain.resolve()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    cc=chain/'stage3-launcher/libexec/zig-c.sh'
    env=toolchain()
    def run(*args,**kw):
        return subprocess.run(args,cwd=out,env=env,check=True,capture_output=True,**kw)
    fixture=(HERE/'tests/raw-alias-prelude.clyth').read_bytes()
    blob=(chain/'inputs/embedded.c').read_text()
    at=blob.index('};')
    (out/'extended.c').write_text(blob[:at]+','+','.join(map(str,b'\n'+fixture))+blob[at:])
    flags=['-O2','-g0','-Wno-override-module','-ffunction-sections','-fdata-sections']
    run(cc,*flags,'-include','extended.c','-c',chain/'inputs/native.c','-o','platform.o')
    run(cc,*flags,'-Wl,--gc-sections',chain/'stage3.ll','platform.o',chain/'standard.o','-o','frontend')
    source=(HERE/'tests/raw-alias-main.clyth').read_bytes()+b'\n'
    frame=b'\0A1\napplication '+str(len(source)).encode()+b'\n'+source
    raw=run(out/'frontend',input=frame).stdout.decode()
    match=re.search(r'define [^\n]+ @[^\n]*AliasTestStorage.exercise\([^\n]+\n(.*?)\n}',raw,re.S)
    if not match or not re.search(r'store i64 [^\n]+, align 1\n',match[1]):
        raise ValueError('unaligned word write missing from compiler output')
    controls={}
    for label,ir in [('production',raw),('incorrect-disjoint-byte',raw.replace(match[1],re.sub(r'(store i8 [^\n]+), align 1\n',r'\1, align 1, !tbaa !5\n',match[1])))]:
        path=out/(label+'.ll');path.write_text(ir)
        run(cc,*flags,'-Wl,--gc-sections',path,'platform.o',chain/'standard.o','-o',label)
        rc=subprocess.run([out/label],cwd=out).returncode
        controls[label]={'exit':rc,'llvm':sha(path),'binary':sha(out/label)}
    if controls['production']['exit']!=0 or controls['incorrect-disjoint-byte']['exit']==0:
        raise ValueError(controls)
    (out/'receipt.json').write_text(json.dumps(controls,indent=2)+'\n')

if __name__=='__main__': main()
