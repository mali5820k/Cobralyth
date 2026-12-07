#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
import argparse,hashlib,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--revision',required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
subprocess.run(['git','clone','--quiet','https://github.com/ibireme/yyjson.git',str(a.out/'upstream')],check=True)
subprocess.run(['git','-C',str(a.out/'upstream'),'checkout','--quiet',a.revision],check=True)
revision=subprocess.check_output(['git','-C',str(a.out/'upstream'),'rev-parse','HEAD'],text=True).strip()
license=a.out/'upstream/LICENSE';assert license.is_file()
(a.out/'source.json').write_text(json.dumps({'origin':'https://github.com/ibireme/yyjson','revision':revision,'license':'MIT','notice_sha256':hashlib.sha256(license.read_bytes()).hexdigest(),'role':'optional external comparator, never native std.json'},indent=2))
print(revision)
