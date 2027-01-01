# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare raw Q16.16 values with a local checkout of the pinned C reference."""
import ctypes, pathlib, subprocess, sys, tempfile
P=pathlib.Path
repo=P(sys.argv[1]).resolve()
exe=P(sys.argv[2]).resolve()
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()=='eb9220c57e477e822357e28f86c909f381a5e751'
with tempfile.TemporaryDirectory(dir=P.cwd()) as temp:
    lib=P(temp)/'original.so'
    subprocess.run(['cc','-O2','-DFIXMATH_NO_CACHE','-shared','-fPIC','fix16.c','fix16_sqrt.c','fix16_exp.c','fix16_trig.c','-o',lib],cwd=repo/'libfixmath',check=True)
    f=ctypes.CDLL(str(lib))
    values=[]
    x=1
    for n in range(4096):
        x=x*48271%2147483647
        values.extend([x,-x])
    values.extend([0,65536,205887,102944,681390,-681390])
    lines=subprocess.check_output([exe],text=True).splitlines()
    assert len(lines)==len(values)
    errors=[0]*5
    for x,line in zip(values,lines):
        a=abs(x)
        ref=[f.fix16_sin(x),f.fix16_cos(x),f.fix16_sqrt(a),f.fix16_log(a+1),f.fix16_exp((a%681391)*(-1 if x<0 else 1))]
        got=list(map(int,line.split()))
        assert len(got)==5
        for j,(before,after) in enumerate(zip(ref,got)):
            if before!=after:
                if errors[j]<2: print('mismatch',x,j,before,after)
                errors[j]+=1
    print(len(values)*5,'results. Mismatches by operation',errors)
    assert not any(errors)
