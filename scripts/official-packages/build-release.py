#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Create a per-package source release locally; produces no network traffic."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=shutil.which("clythp"))
    parser.add_argument("--out",required=True,type=Path,help="new release directory")
    args=parser.parse_args()
    if not args.cli:
        parser.error("install the Clyth SDK or pass --cli")
    cli=Path(args.cli).resolve(strict=True)
    repo=Path(__file__).resolve().parent
    target=args.out.resolve()
    cfg=json.loads((repo/"official-package.json").read_bytes())
    if target.exists():
        parser.error("choose a new output directory")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        work=Path(scratch)
        catalog=work/"catalog"
        subprocess.run([cli,"--registry",catalog,"publish",repo],check=True)
        subprocess.run([cli,"--registry",catalog,"export","."],check=True)
        row,=json.loads((catalog/"clyth-repo-store.json").read_bytes())["packages"]
        stem=row["name"]+"-"+row["version"]
        version="v"+row["version"]
        stage=work/"release";stage.mkdir()
        for field,suffix in (("source",".zip"),("notices",".licenses.json")):
            name=stem+suffix
            contents=(catalog/row[field]).read_bytes()
            (stage/name).write_bytes(contents)
            row[field+"Sha256"]=hashlib.sha256(contents).hexdigest()
            row[field]=cfg["repository"]+"/releases/download/"+version+"/"+name if cfg.get("repository") else name
        row.update(repositoryName=cfg["repositoryName"],status=cfg["status"],scope=cfg["scope"])
        if cfg.get("repository"): row["repository"]=cfg["repository"]
        (stage/"release.json").write_text(json.dumps(row,sort_keys=True,indent=2)+"\n")
        (stage/"SHA256SUMS").write_text("".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.name+"\n" for p in sorted(stage.iterdir())))
        stage.rename(target)


if __name__=="__main__":
    main()
