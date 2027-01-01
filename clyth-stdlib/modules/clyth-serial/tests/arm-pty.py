#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build this fixture for AArch64 musl and exercise it in a networkless Linux guest."""
import argparse,gzip,hashlib,json,os,re,subprocess
from pathlib import Path

def initrd(files):
    data=bytearray()
    for i,(name,contents,mode,major,minor) in enumerate(files):
        path=name.encode()+b'\0';fields=(i+1,mode,0,0,1,0,len(contents),0,0,major,minor,len(path),0)
        data.extend(b'070701'+b''.join(f'{v:08x}'.encode() for v in fields)+path)
        data.extend(b'\0'*(-len(data)%4));data.extend(contents);data.extend(b'\0'*(-len(data)%4))
    return gzip.compress(data,mtime=0)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--compiler',required=True,type=Path)
    p.add_argument('--client',type=Path,help='already built static ARM64 test client from the shipping SDK')
    p.add_argument('--target-sources',type=Path,help='expanded candidate target sources, including runtime/platform.c')
    p.add_argument('--compiler-repo',type=Path,help='checkout supplying the pinned musl/mimalloc bootstrap inputs')
    p.add_argument('--kernel',type=Path,required=True,help='uncompressed Linux AArch64 Image')
    p.add_argument('--qemu',default='qemu-system-aarch64');p.add_argument('--out',type=Path,required=True);args=p.parse_args()
    sdk=args.compiler.resolve().parents[1];src=Path(__file__).resolve().parents[1]
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    zig=subprocess.check_output([sdk/'libexec/resolve-zig.sh'],text=True).strip()
    cc=[zig,'cc','-target','aarch64-linux-musl','-static','-O2','-ffunction-sections','-fdata-sections','-Wno-override-module']
    env=dict(os.environ);env.setdefault('ZIG_GLOBAL_CACHE_DIR',str(out/'cache/zig-global'));env.setdefault('ZIG_LOCAL_CACHE_DIR',str(out/'cache/zig-local'))
    def build(*a):subprocess.run([*cc,*a],env=env,cwd=out,check=True)
    if args.client:
        (out/'client').write_bytes(args.client.read_bytes())
    else:
        if not args.target_sources or not args.compiler_repo:
            p.error("supply --client or both --target-sources and --compiler-repo")
        base=args.compiler_repo.resolve();runtime=args.target_sources.resolve()/'runtime'
        compiler=args.compiler.resolve()
        # Keep the two-module host build as the normal workflow. For this cross-target fixture,
        # compile the identical program with one unit, retaining the candidate's semantic lowering.
        body='\n'.join((src/f).read_text() for f in (src/'sources.txt').read_text().splitlines())
        (out/'main.clyth').write_text(body+'\n'+(src/'tests/client.clyth').read_text().replace('import clyth-serial\n',''))
        subprocess.run([compiler,'build',out/'main.clyth','--emit-llvm',out/'client.ll','-o',out/'host-control'],check=True)
        (out/'production.c').write_bytes((runtime/'platform.c').read_bytes()+b'\n'+(runtime/'routines.c').read_bytes())
        build('-DCLYTH_TYPED_EXCEPTIONS','-I',runtime,'-c',runtime/'seed-platform.c','-o','platform.o')
        build('-I',runtime,'-I',base/'third-party/rapidhash','-c','production.c','-o','standard.o')
        mi=base/'third-party/mimalloc';build('-DNDEBUG','-DMI_STATIC_LIB','-DMI_MALLOC_OVERRIDE','-I',mi/'include','-I',mi/'src','-c',runtime/'allocator.c','-o','allocator.o')
        build('client.ll','platform.o','standard.o','allocator.o','-pthread','-Wl,--gc-sections','-o','client')
    build(src/'tests/arm-init.c','-o','init')
    bits=subprocess.check_output(['readelf','-hW',out/'client'],text=True);assert 'AArch64' in bits
    assert 'INTERP' not in subprocess.check_output(['readelf','-lW',out/'client'],text=True)
    syms={s.split()[2]:s.split()[0] for s in subprocess.check_output(['nm','-n',out/'client'],text=True).splitlines() if len(s.split())==3}
    if not args.client or syms:
        assert syms['malloc']==syms['mi_malloc']
    entries=[('dev',b'',0o40755,0,0),('dev/console',b'',0o20600,5,1),('client',(out/'client').read_bytes(),0o100755,0,0),('init',(out/'init').read_bytes(),0o100755,0,0),('TRAILER!!!',b'',0,0,0)]
    image=out/'initrd.gz';image.write_bytes(initrd(entries));kernel=args.kernel.resolve()
    if kernel.read_bytes()[56:60]!=b'ARMd':raise ValueError('expected uncompressed ARM64 kernel Image')
    with (out/'guest.log').open('wb') as log:
        subprocess.run([args.qemu,'-machine','virt,accel=tcg','-cpu','cortex-a53','-m','256M','-smp','2','-nodefaults','-nic','none','-display','none','-serial','stdio','-monitor','none','-no-reboot','-kernel',kernel,'-initrd',image,'-append','console=ttyAMA0 rdinit=/init panic=-1'],stdout=log,stderr=subprocess.STDOUT,timeout=110,check=True)
    text=(out/'guest.log').read_text(errors='replace').replace('\r','');cases=re.findall(r'^SERIAL PASS (.+)$',text,re.M)
    assert 'SERIAL FINAL PASS' in text and len(cases)==8,(cases,out/'guest.log')
    result=dict(kernel=re.search(r'^SERIAL KERNEL (.+)$',text,re.M)[1],kernelSha256=hashlib.sha256(kernel.read_bytes()).hexdigest(),cases=cases,clientSha256=hashlib.sha256((out/'client').read_bytes()).hexdigest(),realHardware=False)
    (out/'qualification.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
