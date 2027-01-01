# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
import yaml
def expected(src):
    rows=[]
    def visit(x,parent,key):
        i=len(rows)
        kind='mapping' if isinstance(x,dict) else 'sequence' if isinstance(x,list) else 'scalar'
        rows.append(f'{parent}\t{key}\t{kind}'+('\t'+x if kind=='scalar' else '')+'\n')
        if isinstance(x,dict):
            for k,v in x.items():visit(v,i,k)
        elif isinstance(x,list):
            for v in x:visit(v,i,'')
    visit(yaml.load(src,Loader=yaml.BaseLoader),-1,'')
    return ''.join(rows)
good=["name: 'can''t'\nurl: https://site/#fragment # ok\nother: \"red # green\"\n","- alpha\n- β\n- ''\n","db:\r\n  hosts:\r\n    - one\r\n    - two\r\n"]
good+=['project:\n  servers:\n'+''.join(f'    - name: n{i}\n      port: {8080+i}\n' for i in range(n))+'ready: true\n' for n in range(1,33)]
good+=['a: [1, 2]', 'scalar', '[one, {two: [3, 4]}, {}]', 'app: {host: localhost, ports: [80, 443,], labels: []}', '- [red, blue]', '{"x":"a, # b","y":[1,2]}']
bad=['a: [1, 2','[1,,2]','{x: 1, x: 2}','a: [{x: 1}] trailing','[1, 2}','[1]\n[2]','a: &name text','a: *missing','a: one\na: two','a:\n  x: 1\n y: 2','a: |\n  text','a: "open','- x\nkey: x','a: #empty','x:\n\tbad: a']

good+=['name: "\\x41\\u00e9\\U0001f331"', '["\\u03b2", β, {word: "🌱"}]', '"host: port"', 'servers: [{host: local, ports: [80, 443]}]']
bad+=['a: "\\xG0"', '"\\uD800"', '"\\U00110000"', 'x: "\\u1"']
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
