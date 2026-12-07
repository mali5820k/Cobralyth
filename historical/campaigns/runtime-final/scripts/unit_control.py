#!/usr/bin/env python3
"""Reproduce the single-LLVM-unit oracle without altering production sources."""
import argparse,os,shutil,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];o=a.out.resolve();o.mkdir(parents=True,exist_ok=False);home=o/'overlay';home.mkdir()
for n in ['module-src','scripts','third-party']:shutil.copytree(r/n,home/n)
d=home/'module-src/runtime/yyjson_clyth/src';entry=d/'yyjson.clyth';text=entry.read_text()
for f in sorted(d.glob('*.clyth')):
 if f.name in ['yyjson.clyth','number_tables.clyth']:continue
 text+='\n// Native algorithm family: '+f.name+'\n'+f.read_text();f.unlink()
entry.write_text(text)
bench=o/'numeric-benchmark.clyth';bench.write_text((r/'ecosystem/tests/yyjson_bench.clyth').read_text().replace(',32)',',0)').replace('JSON.parse(input,','JSON.parse(&input,').replace('text=yy_write(d);sum+=text.length','yy_write_into(d,&text);sum+=text.length'))
e=dict(os.environ,CLYTH_HOME=str(home),CLYTH_DISTRIBUTION_ROOT=str(home),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off')
with (o/'build.log').open('w') as log:subprocess.run([a.compiler.resolve(),'build',bench,'--mecc=true','-j4','-o',o/'benchmark'],env=e,stdout=log,stderr=subprocess.STDOUT,check=True)
