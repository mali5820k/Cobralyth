#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build real applications through the compiler driver. Check bits and x86 operations."""
import os, random, struct, subprocess as sp, sys, tempfile
from pathlib import Path
compiler=Path(sys.argv[1]).resolve()
def run(*argv,success=True):
    result=sp.run(argv,text=True,capture_output=True,timeout=120)
    if success!=(result.returncode==0):
        raise AssertionError((argv,result.returncode,result.stdout[-800:],result.stderr[-1000:]))
    return result.stdout+result.stderr
def word(text,width):
    return int.from_bytes(struct.pack('>d' if width==64 else '>f',float(text)),'big')
def check_literals():
    rng=random.Random(110)
    cases=[]
    for width in (32,64):
        for s in ['0.0','-0.0','0.1','-2.75','1e3','3.125e-3','1e-999','1.25E+2']+[
          f'{rng.randrange(10000000)}.{rng.randrange(1000000):06}e{rng.randrange(-45,31) if width==32 else rng.randrange(-322,301)}'
          for i in range(80)]:
            cases.append((s,width,word(s,width)))
    # Hard-coded midpoint expectations. Parsing via double would round the
    # second value down before conversion to binary32.
    cases += [('1.000000059604644775390625',32,1065353216),
              ('1.000000059604644775390626',32,1065353217),
              ('1.000000178813934326171875',32,1065353218),
              ('1.401298464324817e-45',32,1),('5e-324',64,1),
              ('1.7976931348623157e308',64,0x7fefffffffffffff),
              ('3.4028234663852886e38',32,0x7f7fffff)]
    for start in range(0,len(cases),32):
        body='int32 main() {\n'
        for i,(s,width,n) in enumerate(cases[start:start+32]):
            body+=f'    if (floatBits({s}f{width}) != {n}) {{ return {i+1}; }}\n'
        Path('literal.clyth').write_text(body+'    return 0;\n}\n')
        run(compiler,'build','literal.clyth','-o','literal')
        run('./literal')
    print(len(cases),'literal bit patterns passed')
with tempfile.TemporaryDirectory(dir=Path.cwd()) as tmp:
    os.chdir(tmp)
    Path('scale.clyth').write_text('''float64 scale64(float64 x, float64 y) {
    return (x + y) * (x - y) / y;
}
float32 scale32(float32 x, float32 y) {
    return (x + y) * (x - y) / y;
}
float64 root64(float64 x) { return floatSqrt(x); }
''')
    run(compiler,'build-module','scale.clyth','--name','scale','-o','scale.cmod')
    Path('test.clyth').write_text('''import scale
struct Point { float32 x; float64 y; }
int32 main() {
    Point p=new Point();
    p.x=scale32(6.0f32,2.0f32);
    p.y=scale64(6.0,2.0);
    if (p.x!=16.0f32 || p.y!=16.0) { return 1; }
    Vector<float64> values=[p.y,1e-5];
    values.push(root64(p.y));
    if (values[2]!=4.0 || values[1]!=0.00001) { return 2; }
    float32[] xs=[p.x,1.0f32];
    if (xs[0]!=16.0f32 || xs[1]!=1.0f32) { return 3; }
    float64 z=-0.0;
    if (floatBits(z)!=9223372036854775808 || z!=0.0) { return 4; }
    float64 inf=1.0/0.0;
    float64 nan=inf-inf;
    if (nan==nan || nan<=inf || nan>0.0 || !(nan!=nan)) { return 5; }
    if (floatFromBits(floatBits(p.y))!=p.y || cast<int32>(-3.5)!= -3) { return 6; }
    if (cast<float32>(p.y)!=p.x || cast<float64>(p.x)!=p.y) { return 7; }
    if (cast<float64>(cast<int32>(p.x))!=16.0) { return 8; }
    emitNumber(cast<int32>(values[2]));
    return 0;
}
''')
    for mode in ('copy','share'):
        Path('project.json').write_text('{"Build":{"ModuleSemantics":"'+mode+'-by-default"}}')
        run(compiler,'build','test.clyth','--module','scale=scale.cmod','-o','test')
        assert run('./test')=='4'
    Path('lower.clyth').write_text(Path('scale.clyth').read_text()+'int32 main() { return cast<int32>(scale64(6.0,2.0)+cast<float64>(scale32(6.0f32,2.0f32))); }\n')
    run(compiler,'emit-llvm','lower.clyth','-o','scale.ll')
    ir=Path('scale.ll').read_text()
    for typ in ['float','double']:
        for op in ['fadd','fsub','fmul','fdiv']:
            assert op+' '+typ+' ' in ir
    asm=run('objdump','-d','test')
    for name in ['addss','subss','mulss','divss','addsd','subsd','mulsd','divsd','sqrtsd']:
        assert name in asm,name
    print('Both modes, modules, records, arrays, vectors, comparisons, casts, signed zero, NaN and nine x86-64 operations passed')
    for i,expression in enumerate(['1.0%2.0','1.0+false','1.0e+','1e400','4e38f32','1.0f32+1.0','1.0foo']):
        Path('bad.clyth').write_text('int32 main() { float64 bad = '+expression+'; return 0; }\n')
        result=run(compiler,'check','bad.clyth',success=False)
        assert 'CLY' in result and 'program.ll:' not in result,result
    for expr in ['1.0/0.0','0.0/0.0','2147483648.0','-2147483649.0']:
        Path('bad.clyth').write_text('int32 main() { return cast<int32>('+expr+'); }\n')
        run(compiler,'build','bad.clyth','-o','bad')
        out=run('./bad',success=False)
        assert 'overflow' in out.lower(),out
    print('Seven diagnostics and four exceptional conversion cases passed')
    check_literals()
