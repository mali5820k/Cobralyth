#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Publish the incubating native TLS source closure and rebuild it offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "packages/incubator"
def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity(package):
    manifest = json.loads((package/"package.json").read_text())
    return manifest["name"] + "@" + manifest["version"]


def dependencies(package):
    manifest = json.loads((package/"package.json").read_text())
    return manifest["dependencies"]


def closure(package_root, installed, target_key):
    paths = {}
    order = []

    def visit(key):
        name = key.split("@",1)[0]
        package = package_root / (key if installed else name)
        assert identity(package) == key, (package, key)
        if name in paths:
            assert paths[name] == package and name in order
            return
        paths[name] = package
        for dep in dependencies(package):
            visit(dep)
        order.append(name)

    visit(target_key)
    target = target_key.split("@")[0]
    assert set(order) == {"tlsclient","tlskeys","tlsrecords","x25519","x509","sha256",target}
    return order, paths.__getitem__


def build(compiler, root, installed, build_dir, target_key):
    order, path = closure(root, installed, target_key)
    target = target_key.split("@")[0]
    build_dir.mkdir()
    modules = {}
    required = {}
    objects = {}
    interfaces = {}
    for name in order:
        module = build_dir / f"{name}.cmod"
        needed = set()
        for requirement in dependencies(path(name)):
            direct = requirement.split("@")[0]
            needed.add(direct)
            needed.update(required[direct])
        required[name] = needed
        module_args = [part for dep, target in modules.items() if dep in needed
                       for part in ("--module",f"{dep}={target}")]
        subprocess.run([compiler,"build-module",path(name),"--name",name,*module_args,"-o",module],check=True,cwd=build_dir)
        objects[name] = sha(subprocess.check_output(["ar","p",module,"unit.o"]))
        interfaces[name] = sha(module.read_bytes())
        modules[name] = module
    args = [part for dep,target in modules.items() for part in ("--module",f"{dep}={target}")]
    app = build_dir/"get"
    source = path("tlsclient")/"examples/get.clyth" if target == "tlsclient" else SOURCE/"tlsio/tests/attach.clyth"
    subprocess.run([compiler,"build",source,*args,"-o",app],cwd=build_dir,check=True)
    if target == "tlsio":
        (build_dir/"root.der").write_bytes(b"")
    assert subprocess.run([app],cwd=build_dir,timeout=10).returncode == (2 if target=="tlsclient" else 8)
    assert "INTERP" not in subprocess.check_output(["readelf","-l",app],text=True)
    notices=json.loads((build_dir/"get.licenses.json").read_text())["components"]
    by_id={row["id"]:row for row in notices}
    assert len(by_id)==len(notices)
    upstream=set()
    for name in order:
        p = SOURCE/name/"sources.txt.licenses.json"
        if p.is_file():
            for row in json.loads(p.read_text())["components"]:
                assert by_id[row["id"]] == row
                upstream.add(row["id"])
        if installed:
            component=identity(path(name))
            assert by_id[component]["licenseFiles"][0]["text"]==(path(name)/"LICENSE").read_text()
    return dict(objects=objects, archives=interfaces, executable=sha(app.read_bytes()), upstream=sorted(upstream))


def check(cli, compiler, out, https, target):
    out.mkdir(parents=True,exist_ok=True)
    target_key=identity(SOURCE/target)
    order,_=closure(SOURCE,False,target_key)
    with TemporaryDirectory(dir=out) as tmp:
        tmp=Path(tmp)
        # Share the public compiler's normal build cache; no previously installed
        # package, registry object, module, or executable supplies source here.
        registry=tmp/"registry"; installed=tmp/"installed"; lock=tmp/"clyth.lock"
        env={**os.environ,"PATH":"","CLYTHP_REGISTRY":str(registry)}
        def package(*args):
            subprocess.run([cli,*args],cwd=tmp,env=env,check=True,stdout=subprocess.DEVNULL)
        for name in order:
            package("publish",SOURCE/name)
        package("lock",target_key,"-o",lock)
        package("sync",lock,"--dest",installed)
        assert len(lock.read_text().splitlines()) == len(order)+1
        original=build(compiler,SOURCE,False,tmp/"original",target_key)
        shutil.rmtree(registry)
        package("sync",lock,"--dest",installed)
        rebuilt=build(compiler,installed/"current",True,tmp/"rebuilt",target_key)
        assert original==rebuilt, (original,rebuilt)
        wire = None
        if https:
            subprocess.run([sys.executable,"-B",SOURCE/"tlsclient/tests/https.py","--compiler",compiler,
                            "--program",tmp/"rebuilt/get","--out",out/"installed-https"],check=True)
            wire = json.loads((out/"installed-https/https.json").read_text())
            assert wire["executableSha256"] == rebuilt["executable"]
        (out/(target+".lock")).write_bytes(lock.read_bytes())
        (out/(target+"-application.licenses.json")).write_bytes((tmp/"rebuilt/get.licenses.json").read_bytes())
        receipt=dict(sdk=compiler.resolve().parents[1].name,packages=order,
                     lockSha256=sha(lock.read_bytes()), registryAbsentOnResync=True,offlineRebuild=True,
                     equalNativeObjects=rebuilt["objects"],equalModuleArchives=rebuilt["archives"],
                     equalExampleElf=rebuilt["executable"],installedWireChecks=wire["checks"] if wire else None,
                     app="examples/get.clyth" if target=="tlsclient" else "downstream tlsio/tests/attach.clyth",
                     exampleUsageExit=2 if target=="tlsclient" else 8,
                     staticMusl=True,retainedUpstreamNotices=rebuilt["upstream"],
                     propagatedPackageIds=[row.split("\t")[0] for row in lock.read_text().splitlines()[1:]])
        (out/"tls-package-closure.json").write_text(json.dumps(receipt,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cli",required=True,type=Path)
    p.add_argument("--compiler",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--https",action="store_true",help="also run the installed example against a local TLS server")
    p.add_argument("--package",choices=["tlsclient","tlsio"],default="tlsclient")
    options=p.parse_args()
    if options.https and options.package != "tlsclient":
        p.error("--https runs the tlsclient HTTPS example")
    check(options.cli.resolve(),options.compiler.resolve(),options.out.resolve(),options.https,options.package)
