# SPDX-FileCopyrightText: 2026 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Prepare sources whose clythp representation includes native build inputs."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import tarfile
import zipfile


def write(path, data):
    path.write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")


def stage_crypto(root, work, name):
    source=root/"experimental/native-tls"/{"aesgcm":"record","p256":"p256"}[name]
    dest=work/name
    dest.mkdir()
    manifest=source/"sources.txt"
    for f in [manifest,*[source/n for n in manifest.read_text().splitlines()]]:
        shutil.copyfile(f,dest/f.name)
        side=f.with_name(f.name+".licenses.json")
        if side.exists():
            shutil.copyfile(side,dest/side.name)
    shutil.copyfile(root/"LICENSE",dest/"LICENSE")
    if name=="aesgcm":
        resources=["notices/BearSSL-LICENSE.txt","notices/cifra-COPYING"]
    else:
        resources=["LICENSE.BearSSL","README.md"]
    for n in resources:
        (dest/n).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(source/n,dest/n)
    write(dest/"package.json",dict(name=name,version="0.1.0",compiler="1.0.0",license="MIT",
          credits=["Muhammad H. Ali (mali5820k)"],dependencies=[],resources=resources))
    return dest


def stage_graphics(root, work, renderer):
    base=root/"packages/incubator/gui"
    dest=work/"graphics"
    dest.mkdir()
    with tarfile.open(renderer) as tar:
        def data(name):
            return tar.extractfile(renderer.name.removesuffix(".tar.gz")+"/"+name).read()
        bundle=data("share/notices/graphics.notices.zip")
        if hashlib.sha256(data("libexec/graphics")).hexdigest() != json.loads(zip_read(bundle,"registry.json"))["binarySha256"]:
            raise ValueError("renderer executable differs from notices")
    (dest/"graphics.notices.zip").write_bytes(bundle)
    with zipfile.ZipFile(BytesIO(bundle)) as archive:
        registry=json.loads(archive.read("registry.json"))
        for n,digest in registry["hashes"].items():
            if hashlib.sha256(archive.read(n)).hexdigest()!=digest:
                raise ValueError("renderer source or notice mismatch: "+n)
        if "build/compile.sh" in registry["hashes"] and archive.read("build/compile.sh")!=(base/"adapter/compile.sh").read_bytes():
            raise ValueError("renderer compile recipe differs from maintained source")
        source_notices=[]
        for component in registry["components"]:
            row={k:v for k,v in component.items() if k in ("id","upstream","revision","spdx","credits","pinnedSourceUrl")}
            row["licenseFiles"]=[]
            for notice in component["licenseFiles"]:
                possibilities=(notice["path"],"notices/"+notice["path"],"resources/fonts/"+Path(notice["path"]).name)
                n=next((path for path in possibilities if path in registry["hashes"]),None)
                if n is None:
                    raise ValueError("missing original notice: "+notice["path"])
                original=archive.read(n)
                if hashlib.sha256(original).hexdigest()!=notice["sha256"]:
                    raise ValueError("invalid upstream license for "+component["id"])
                row["licenseFiles"].append({**notice,"text":original.decode("utf-8")})
            source_notices.append(row)
    write(dest/"graphics.notices.zip.licenses.json",dict(schemaVersion=1,components=source_notices))
    shutil.copyfile(base/"examples/counter.clyth",dest/"main.clyth")
    (dest/"sources.txt").write_text("main.clyth\n")
    shutil.copyfile(root/"LICENSE",dest/"LICENSE")
    shutil.copyfile(base/"adapter/compile.sh",dest/"compile.sh")
    for n in ("README.md","build-presenter.py"):
        shutil.copyfile(root/"packages/incubator/graphics"/n,dest/n)
    write(dest/"inputs.json",dict(qualifiedRenderer=renderer.name,qualifiedRendererSha256=hashlib.sha256(renderer.read_bytes()).hexdigest(),
          sourceBundleSha256=hashlib.sha256(bundle).hexdigest(),sdlLinkInput="Alpine 3.22 x86_64 sdl2 2.32.8 libSDL2-2.0.so.0",
          sdlLinkInputSha256="233ea9a0016aad1e7a193a0a5bb7d4fc0130f12ddf6ce2e61005317edbd1e4b6"))
    gui=json.loads((base/"package.json").read_bytes())
    write(dest/"package.json",dict(name="graphics",version="0.1.0",compiler="1.0.0",license="MIT",credits=["Muhammad H. Ali (mali5820k)"],
          dependencies=["gui@"+gui["version"]],resources=["README.md","compile.sh","build-presenter.py","graphics.notices.zip","inputs.json"]))
    return dest


def zip_read(data, member):
    with zipfile.ZipFile(BytesIO(data)) as z:
        return z.read(member)
