# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
import tomllib
def expected(src):
    rows=[]
    def visit(x,key):
        if isinstance(x,dict):
            for k,v in x.items():visit(v,key+'.'+k if key else k)
        elif isinstance(x,list):
            for i,v in enumerate(x):visit(v,f'{key}[{i}]')
        else:
            kind={str:'string',bool:'boolean',int:'integer'}[type(x)]
            rows.append(f'{key}\t{kind}\t{str(x).lower() if kind=="boolean" else x}\n')
    visit(tomllib.loads(src),'')
    return ''.join(rows)
good=['min=-9223372036854775808\nmax=9223372036854775807','[app]\nready=true\nports=[1, # next\n 2,3,]\n',"a.b = ['hi',[\"hé\",2]]\na.c = false"]
good+=['[app.network]\nactive=true\nports=['+','.join(str(x) for x in range(n))+']\n' for n in range(1,33)]
bad=['a=1\na=2','a=01','a=1__2','a=9223372036854775808','a=-9223372036854775809','[a]\n[a]','a=3\n[a]','a=[1 2]','a=unquoted','x="unterminated','a=','a=1\rxx=1','a=['*40]

good+=['user={name="Ada", id=0x7f_ff, flags=[true,false]}', 'values=[0o755,0b11_00,0x7fff_ffff_ffff_ffff]', 'word="\\u00e9\\U0001F331"', '[[rows]]\nid=1\n[rows.opts]\nkeep=true\n[[rows]]\nid=2', '[[a]]\n[[a.b]]\nx=1\n[[a.b]]\nx=2\n[[a]]\n[[a.b]]\nx=3','x=[{v=1},{v={n=2}}]']
bad+=['a=0x8000000000000000','a=0b_1','a=0o8','a=0x','a="\\uD800"','a="\\U00110000"','a={k=1,}','a={x=1}\na.y=2','a=[]\n[[a]]','[[a]]\n[a]','[[a]','a={k=1,k=2}']
good+=['s="""\nhello\nworld"""', "s='''\nraw\\t#literal\ntext'''", 'x="""a\\  \n   \n   b"""', 'x="""a""b""""', 's="""\r\nfoo\r\nbar"""', 'x=["",\'\',"""a\nb"""]', "s='''end'''''"]
bad+=['s="""no end', 's="bad\nline"', 's="""a\\ q"""', 's="""bad\rlines"""', "s='''open'"]
if __name__=='__main__':
    from pathlib import Path
    import subprocess,sys,tempfile
    exe=Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as work:
        def run(data):
            Path(work,'input.txt').write_bytes(data)
            return subprocess.run([exe],cwd=work,capture_output=True,timeout=5)
        for src in good:
            result=run(src.encode())
            assert result.returncode==0 and result.stdout.decode()==expected(src),(src[:120],result.returncode,result.stdout[:100],expected(src)[:100])
        for data in [x.encode() for x in bad]+[b'\xff',b'\xc0\x80',b'\0']:
            result=run(data)
            assert result.returncode==2,(data[:80],result)
    print(len(good),'reference documents and',len(bad)+3,'rejections passed')
