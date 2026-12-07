#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build local GitHub publication trees and validate them with the installed package manager."""
import argparse
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
import tarfile
import sys
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

HERE=Path(__file__).resolve().parent
loader=SourceFileLoader("package_registry",str(HERE/"package-registry.py"))
spec=spec_from_loader(loader.name,loader)
registry=module_from_spec(spec)
loader.exec_module(registry)
from publication_plan import prepare as prepare_publication
NAME={"h2wire":"clyth-h2o", "web":"clyth-http"}


def planned_repo(row):
    return NAME.get(row["name"],"clyth-"+row["name"].replace("_","-"))


def stage(store, out, cli, owner, scratch, central_name=None):
    rows=registry.verify_assets(store)
    repos=out/"repositories"
    repos.mkdir(parents=True)
    configured = central_name is not None
    central_name = central_name or "clyth-repo-store"
    names = {planned_repo(row).lower() for row in rows}
    names.update(asset["repositoryName"].lower() for asset in registry.document(store/registry.INDEX)["supplementalArtifacts"])
    if central_name.lower() in names:
        raise ValueError("the central registry name conflicts with a package repository")
    central=repos/central_name
    central.mkdir()
    assets=out/"release-assets"; assets.mkdir()
    (central/"locks").mkdir()
    (central/"release-metadata").mkdir()
    check_env={"HOME":str(scratch/"home"), "PATH":"", "LC_ALL":"C"}
    (scratch/"home").mkdir()
    public_index={"schemaVersion":1,"packages":[]}
    for entry in sorted(rows,key=lambda r:r["name"]):
        row=dict(entry)
        name=row["name"]
        key=name+"@"+row["version"]
        repo_name=planned_repo(row)
        repository=f"https://github.com/{owner}/{repo_name}" if owner else None
        repo=repos/repo_name
        repo.mkdir()
        with zipfile.ZipFile(store/row["source"]) as z:
            for member in z.infolist():
                dest=repo/member.filename
                if dest.resolve()==repo or not dest.resolve().is_relative_to(repo):
                    raise ValueError("invalid ZIP member path")
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(z.read(member))
        # clythp merges all source sidecars and publishes one authoritatively checksummed
        # notice object. Give direct file and multi-file SDK compilation the same closure.
        notices=store/row["notices"]
        for path in ["sources.txt",*(repo/"sources.txt").read_text().splitlines()]:
            shutil.copyfile(notices,repo/(path+".licenses.json"))
        cfg={"repository":repository,"repositoryName":repo_name, "status":row["status"], "scope":row["scope"]}
        registry.write_json(repo/"official-package.json",cfg)
        shutil.copyfile(HERE/"official-packages/build-release.py",repo/"build-release.py")
        if not (repo/"README.md").is_file():
            (repo/"README.md").write_text(f"# {name}\n\n{row['scope']}\n")
        (repo/"RELEASING.md").write_text(
            f"# {name} release\n\nThis package is independently versioned and targets Clyth {row['compiler']}. "
            "Its source manifest specifies compile order. Install the versioned dependencies from "
            "the official registry or supply their source manually. The compiler accepts explicit --module bindings.\n\n"
            "Run `python3 build-release.py --out /path/to/new-release` with the installed SDK on PATH. "
            "Compare the named source ZIP and its notice companion with a second local build. "
            "Create the release tag matching vVERSION and attach the assets. Submit release.json "
            "to the official registry through a reviewed pull request. Never replace published release bytes.\n")
        dep_lock=store/row["portableLock"]
        shutil.copyfile(dep_lock,repo/"release.lock")
        shutil.copyfile(dep_lock,central/"locks"/dep_lock.name)
        # Build from this repository in isolation, then compare its own assets with the frozen offline release.
        release=assets/repo_name/("v"+row["version"])
        subprocess.run([sys.executable,"-B",repo/"build-release.py","--cli",cli,"--out",release],
                       cwd=scratch,check=True,stdout=subprocess.PIPE,env=check_env)
        authored=registry.document(release/"release.json")
        for field in ("source","notices"):
            basename=Path(row[field]).name
            registry.check(registry.sha(release/basename)==row[field+"Sha256"]==authored[field+"Sha256"],
                           "independent source republication differs: "+key+" "+field)
            if owner:
                row[field]=authored[field]
        if "repository" in row: row["upstreamSourceRepository"]=row.pop("repository")
        row["repositoryName"]=repo_name
        if owner: row["repository"]=repository
        row["upstreamSourceDirectory"]=row.pop("sourceDirectory")
        meta=central/"release-metadata"/name/(row["version"]+".json")
        meta.parent.mkdir()
        registry.write_json(meta,row)
        public_index["packages"].append(row)
    exported=[]
    supplemental = registry.document(store/registry.INDEX)["supplementalArtifacts"]
    current = {}
    for asset in supplemental:
        version = tuple(int(n) for n in asset["version"].split("."))
        current[asset["id"]] = max(current.get(asset["id"], ()), version)
    for asset in supplemental:
        src=store/asset["archive"]
        repo_name=asset["repositoryName"]
        repo=repos/repo_name
        repository=f"https://github.com/{owner}/{repo_name}" if owner else None
        release=assets/repo_name/("v"+asset["version"])
        release.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(src,release/src.name)
        hosted_asset=dict(asset)
        if owner:
            hosted_asset.update(repository=repository,archive=repository+"/releases/download/v"+asset["version"]+"/"+src.name)
        exported.append(hosted_asset)
        version = tuple(int(n) for n in asset["version"].split("."))
        if version == current[asset["id"]] and asset["id"] in ("native-service-tools", "native-tls-preview"):
            # This review-only closure is independently versioned. Preserve its exact
            # source layout, even where the qualified profiles require different ABIs.
            repo.mkdir()
            with tarfile.open(src) as archive:
                for member in archive:
                    _, relative=member.name.split("/",1)
                    if asset["id"] == "native-service-tools" and relative.endswith("/openssl-3.5.9.tar.gz"):
                        # This original pinned dependency is already in the downloadable release.
                        continue
                    if relative.split("/")[0] in ("source","reproduction") or relative in ("README.md","LICENSE","ExternalLicenses.experimental.json","manifest.json"):
                        dest=repo/relative
                        if not member.isfile() or not dest.resolve().is_relative_to(repo):
                            raise ValueError("invalid supplemental source member")
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        dest.write_bytes(archive.extractfile(member).read())
            if asset["id"] == "native-service-tools":
                (repo/"UPSTREAM.md").write_text(
                    "The full release includes the pinned OpenSSL source for offline builds. "
                    "For a source checkout, restore the exact original archive listed under "
                    "source/third-party/h2o-bench/ in manifest.json from that release. "
                    "The source/ExternalLicenses.json OpenSSL record includes the upstream "
                    "download URL, complete license and SHA-256 pin.\n")
            registry.write_json(repo/"qualification-scope.json",hosted_asset)
        sums=[p for p in sorted(release.iterdir()) if p.name!="SHA256SUMS"]
        (release/"SHA256SUMS").write_text("".join(registry.sha(p)+"  "+p.name+"\n" for p in sums))
    public_index["supplementalArtifacts"]=exported
    public_index["githubOwner"]=owner
    index_name=registry.INDEX if owner else "clyth-repo-store.template.json"
    registry.write_json(central/index_name,public_index)
    if configured:
        # An established public registry may already have its own license and introduction.
        for target in (out/"README.md",central/"REGISTRY.md"):
            shutil.copyfile(HERE/"official-packages/PUBLICATION.md",target)
    else:
        shutil.copyfile(store/"LICENSE",central/"LICENSE")
        for target in (central/"README.md", out/"README.md"):
            shutil.copyfile(HERE/"official-packages/PUBLICATION-r5.md",target)
    if owner:
        raw=f"https://raw.githubusercontent.com/{owner}/{central_name}/main/{registry.INDEX}"
        registry.write_json(central/"clythp.config.example.json",{"schemaVersion":1,"sources":[{"index":raw}]})
    matrix=registry.document(store/"qualified-packages.json")
    matrix["supplementalArtifacts"]=exported
    hosted={r["name"]:r for r in public_index["packages"]}
    for r in matrix["packages"]:
        published=hosted[r["name"]]
        r.update(repositoryName=published["repositoryName"], source=published["source"], notices=published["notices"])
        if owner: r["repository"]=published["repository"]
    registry.write_json(central/"qualified-packages.json",matrix)
    # Read hosted URLs through the real resolver, without attempting to contact
    # unpublished repositories. Install those exact locks from the offline mirror.
    validation_index=central/index_name
    if not owner:
        validation_index=store/index_name
        shutil.copyfile(central/index_name,validation_index)
    registry.write_json(scratch/"home/.clythp.json",{"schemaVersion":1,"sources":[{"index":str(validation_index)}]})
    cli_logs=[]
    for row in public_index["packages"]:
        key=row["name"]+"@"+row["version"]
        lock=scratch/(key+".remote.lock")
        subprocess.run([cli,"lock",key,"-o",lock],check=True,env=check_env,stdout=subprocess.PIPE)
        portable=(store/row["portableLock"]).read_text().splitlines()[1:]
        resolved=lock.read_text().splitlines()
        registry.check(resolved[0]=="clythp-lock-v3" and ["\t".join(x.split("\t")[:4]) for x in resolved[1:]]==portable,
                       f"published index and offline lock disagree for {key}")
        for entry in resolved[1:]:
            fields=entry.split("\t"); pkg=fields[0].split("@")[0]
            locations=[hosted[pkg][field] for field in ("source","notices")]
            if not owner: locations=[str(store/location) for location in locations]
            registry.check(fields[4:6]==locations,"incorrect resolved source or notice location")
        downloaded=scratch/"sync"/key
        subprocess.run([cli,"--offline","--registry",store,"sync",lock,"--dest",downloaded],check=True,env=check_env,stdout=subprocess.PIPE)
        registry.check((downloaded/"current"/key/"package.json").is_file(),f"missing selected release {key}")
        cli_logs.append(key)
    registry.write_json(out/"qualification.json",dict(schemaVersion=1,owner=owner,networkPublication=False,
        compilerVersion="1.0.0",cliSha256=registry.sha(cli),offlineIndexSha256=registry.sha(store/registry.INDEX),
        proposedPublicIndexSha256=registry.sha(central/index_name),packages=cli_logs,
        checks=["clean standalone republication matches both original release digests for each package",
                "isolated user-level configuration loads staged index and matches every portable closure",
                "real offline sync installs every located lock using the local object mirror"]))
    if configured:
        prepare_publication(out,owner,central_name,public_index,registry.sha)
    inventory=[p for p in sorted(out.rglob("*")) if p.is_file()]
    (out/"SHA256SUMS").write_text("".join(f"{registry.sha(p)}  {p.relative_to(out).as_posix()}\n" for p in inventory))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--owner",help="bind to an explicit GitHub owner; the default prepares owner-neutral repository trees")
    p.add_argument("--registry-repo","--registry-name",dest="central_name",
                   help="central GitHub repository name; use with --owner to prepare a reviewable publication handoff")
    p.add_argument("--archive",type=Path,required=True,help="qualified offline source package tar.gz")
    p.add_argument("--cli",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True,help="a new staging directory")
    p.add_argument("--bundle",type=Path,help="also create a deterministic tar.gz for the prepared source repositories and release assets")
    args=p.parse_args()
    if args.owner and (not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,37}[a-zA-Z0-9])?",args.owner) or "--" in args.owner):
        p.error("invalid GitHub owner")
    if args.central_name and (not args.owner or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}",args.central_name)
                              or args.central_name.endswith((".", ".git"))):
        p.error("--registry-repo requires --owner and a valid GitHub repository name")
    dest=args.out.resolve()
    if dest.exists():p.error("choose a new staging directory")
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temporary:
        work=Path(temporary)
        store=registry.unpack(args.archive.resolve(strict=True),work/"mirror")
        stage(store,work/"staged",args.cli.resolve(strict=True),args.owner,work,args.central_name)
        (work/"staged").rename(dest)
    if args.bundle:
        bundle=args.bundle.resolve()
        if bundle.is_relative_to(dest):
            p.error("--bundle must be outside --out")
        bundle.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=bundle.parent) as td:
            scratch=Path(td)/"bundle.tar.gz"
            registry.archive_store(dest,scratch,bundle.name.removesuffix(".tar.gz"))
            if bundle.exists() and registry.sha(bundle)!=registry.sha(scratch):
                raise ValueError("different archive already exists at "+str(bundle))
            if not bundle.exists(): scratch.rename(bundle)
        bundle.with_name(bundle.name+".sha256").write_text(registry.sha(bundle)+"  "+bundle.name+"\n")
    print(dest/"repositories"/(args.central_name or "clyth-repo-store")/(registry.INDEX if args.owner else "clyth-repo-store.template.json"))


if __name__=="__main__":
    main()
