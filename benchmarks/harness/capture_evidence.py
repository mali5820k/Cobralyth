# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Attach an immutable host/toolchain inventory and optional diagnostic receipts to measured runs."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import shutil
import subprocess
from pathlib import Path
from common import ROOT,RESULTS,host,encode,environment


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',action='append',required=True,help='raw measurement SHA-256')
    p.add_argument('--diagnostic',type=Path,action='append',default=[]);args=p.parse_args()
    for key in args.run:
        if len(key)!=64 or not all(c in '0123456789abcdef' for c in key) or not (RESULTS/'raw'/(key+'.json.gz')).is_file():p.error('unknown raw run')
    tools={};env=environment()
    for name,cmd in {'gcc':['gcc','--version'],'g++':['g++','--version'],'go':['go','version'],'rust':['rustc','-vV'],
        'java':['java','--version'],'maven':['mvn','--version'],'dotnet':['dotnet','--list-runtimes'],
        'dotnet-sdk':['dotnet','--list-sdks'],'node':['node','-p','JSON.stringify(process.versions)'],
        'zig':[str(ROOT/'scripts/resolve-zig.sh')]}.items():
        if not shutil.which(cmd[0]):tools[name]={'status':'unavailable','reason':cmd[0]+' missing from PATH'};continue
        stdout=subprocess.check_output(cmd,env=env,text=True,stderr=subprocess.STDOUT).strip()
        if name=='zig':stdout=subprocess.check_output([stdout,'version'],text=True).strip()
        tools[name]={'status':'available','version':stdout}
    files={f.name:json.loads(f.read_text()) if f.suffix=='.json' else f.read_text() for f in args.diagnostic}
    info=dict(kind='post-run-environment-and-diagnostics',schema_version=1,captured_at=datetime.now(timezone.utc).isoformat(),
              runs=sorted(set(args.run)),host=host(),tools=tools,native_dependency_lock=(ROOT/'third-party.lock').read_text(),diagnostics=files)
    data=encode(info);sha=hashlib.sha256(data).hexdigest();out=RESULTS/'raw/evidence'/(sha+'.json');out.parent.mkdir(parents=True,exist_ok=True)
    if not out.exists():out.write_bytes(data)
    elif out.read_bytes()!=data:raise ValueError('evidence collision')
    print(out)
if __name__=='__main__':main()
