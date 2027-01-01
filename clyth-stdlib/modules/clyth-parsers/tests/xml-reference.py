# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
from xml.etree import ElementTree as ET
def expected(src):
    rows=[]
    def visit(e):
        rows.append('start\t'+e.tag+'\n')
        for k,v in e.attrib.items():rows.append(k+'\t'+v+'\n')
        if e.text:rows.append('text\t'+e.text+'\n')
        for child in e:
            visit(child)
            if child.tail:rows.append('text\t'+child.tail+'\n')
        rows.append('end\t'+e.tag+'\n')
    visit(ET.fromstring(src))
    return ''.join(rows)
good=["<?xml version='1.0'?><a><b/>text<x k='&quot;'/>tail</a>","<a><![CDATA[a<>b&]]></a>","<!--a--><doc>&#x1F331;&#65;&amp;é</doc>"]
good+=['<root>'+''.join(f'<record id="{i}">x &lt; {i+1}</record>' for i in range(n))+'</root>' for n in range(1,33)]
good+=['<x:r x:a="a" xmlns:x="urn:one"><x:b xmlns:x="urn:two"/><x:c/></x:r>', '<a xmlns="urn:a" id="42" xml:lang="en"><b xmlns=""><c/></b><d/></a>', '<x xmlns:p="urn:p" xmlns:q="urn:q" p:a="1" q:a="2"/>']
bad=['<x:a/>','<x xmlns:y="u" xmlns:z="u" y:id="1" z:id="2"/>','<a xmlns:x=""/>','<a xmlns:xml="wrong"/>','<a xmlns:p="u"><p:x/></a><p:x/>','<a><x xmlns:p="x"/><p:y/></a>','<a:b:c/>','<a>', '<a></b>','<a x="1" x="2"/>','<a/><b/>','<!DOCTYPE x><x/>','<x>&foo;</x>','<x>&#xD800;</x>','<x>&#0;</x>','<x><![CDATA[','<a x=1/>','<a/>oops','<a>]]></a>','<a>'*257+'</a>'*257]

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
