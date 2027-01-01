#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Make a private Linux x86-64 musl graphics sysroot using the qualified Alpine archive digests."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
from urllib.request import urlopen
from urllib.parse import quote

ROOT=Path(__file__).resolve().parent
PREFIXES=("usr/lib/","usr/include/","usr/share/wayland-protocols/","usr/share/X11/xkb/","lib/")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--directory",type=Path,required=True,help="new private sysroot")
    ap.add_argument("--cache",type=Path,required=True,help="directory for the pinned APK files")
    ap.add_argument("--offline",action="store_true")
    ap.add_argument("--apk",type=Path,help="trusted local apk binary to also verify original distribution signatures")
    ap.add_argument("--keys",type=Path,help="trusted Alpine public key directory for --apk")
    args=ap.parse_args()
    if bool(args.apk)!=bool(args.keys):ap.error("--apk and --keys must be provided together")
    out=args.directory.resolve();cache=args.cache.resolve()
    if out.exists():ap.error("choose a new directory")
    out.parent.mkdir(exist_ok=True,parents=True);cache.mkdir(exist_ok=True,parents=True)
    archives=[]
    for name,record in json.loads((ROOT/"sysroot.json").read_bytes())["archives"].items():
        if Path(name).name!=name or not name.endswith(".apk"):raise ValueError("invalid lock record")
        archive=cache/name
        if not archive.is_file():
            if args.offline:raise SystemExit("Missing pinned APK: "+name)
            url="https://dl-cdn.alpinelinux.org/alpine/v3.22/main/x86_64/"+quote(name)
            with tempfile.TemporaryDirectory(dir=cache) as download_dir:
                temporary=Path(download_dir)/name
                with urlopen(url,timeout=120) as remote, temporary.open("wb") as tmp:
                    shutil.copyfileobj(remote,tmp)
                with temporary.open("rb") as tmp:
                    if hashlib.file_digest(tmp,"sha256").hexdigest()!=record["sha256"]:
                        raise SystemExit("Downloaded APK checksum mismatch: "+name)
                temporary.replace(archive)
        with archive.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest()!=record["sha256"]:
                raise SystemExit("Pinned APK checksum mismatch: "+name)
        archives.append(archive)
    if args.apk: subprocess.run([args.apk.resolve(),"--keys-dir",args.keys.resolve(),"verify",*archives],check=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root=Path(tmp)/"root";root.mkdir()
        for archive in archives:
            with tarfile.open(archive) as t:
                for m in t:
                    if not m.name.startswith(PREFIXES) or (m.issym() and m.linkname.startswith("/")):continue
                    if not(m.isfile() or m.islnk() or m.issym()):continue
                    m=tarfile.data_filter(m,root)
                    dest=root/m.name
                    if dest.exists() or dest.is_symlink():continue
                    if m.islnk():
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        with t.extractfile(m) as src,dest.open("wb") as dst:shutil.copyfileobj(src,dst)
                        dest.chmod(m.mode)
                    else:t.extract(m,root,filter="data")
        if not (root/"lib/ld-musl-x86_64.so.1").is_file():raise SystemExit("Missing musl loader")
        root.rename(out)
    print("Verified",len(archives),"pinned packages and prepared",out)

if __name__=="__main__":main()
