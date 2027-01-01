# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the SDK's private tools offline from the exact source objects in the reviewed index."""
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile


def unpack(store, dest, selected):
    packages = {}
    rows = json.loads((store / "clyth-repo-store.json").read_bytes())["packages"]
    for row in rows:
        name = row["name"]
        if name not in selected:
            continue
        if name in packages:
            raise ValueError("expected one active release for " + name)
        directory = dest / name
        directory.mkdir(parents=True)

        def blob(field):
            pin = row[field + "Blake2b256"]
            if not re.fullmatch("[a-f0-9]{64}", pin):
                raise ValueError("malformed object pin")
            data = (store / "objects" / pin).read_bytes()
            if hashlib.blake2b(data, digest_size=32).hexdigest() != pin:
                raise ValueError("changed package object for " + name)
            return data

        notices = blob("notices")
        with ZipFile(io.BytesIO(blob("source"))) as z:
            if len(z.namelist()) != len(set(z.namelist())):
                raise ValueError("duplicate archive member")
            metadata = json.loads(z.read("package.json"))
            for key in ("name", "version", "dependencies"):
                if metadata[key] != row[key]:
                    raise ValueError("metadata mismatch for " + name)
            for path in z.namelist():
                if path.startswith("/") or any(c.isspace() for c in path) or any(x in ("", ".", "..") for x in path.split("/")):
                    raise ValueError("invalid package path")
                target = directory / path
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(z.read(path))
                if path.endswith(".clyth"):
                    Path(str(target) + ".licenses.json").write_bytes(notices)
        (directory / "sources.txt.licenses.json").write_bytes(notices)
        packages[name] = directory
    if packages.keys() != set(selected):
        raise ValueError("incomplete SDK source package set")
    return packages


def build_tools(compiler, store, overlay, share, work):
    libs = unpack(store, work / "official", {"clyth-cdb", "clyth-gui", "clyth-tls", "clyth-cli"})
    gui, cdb = libs["clyth-gui"], libs["clyth-cdb"]
    commands = work / "commands"
    commands.mkdir()
    modules = {}

    def compile_unit(source, output, *deps, name=None, adapter=False):
        flags = [item for dep in deps for item in ("--module", dep + "=" + str(modules[dep]))]
        action = "build"
        if name:
            action = "build-module"
            flags.extend(["--name", name])
            modules[name] = output
        if adapter:
            ir = work / "cdb-console.ll"
            flags.extend(["--emit-llvm", ir])
        subprocess.run([compiler, action, source, "--no-packages", *flags, "-o", output], cwd=work, check=True)

        if adapter:
            subprocess.run(["bash", source / "link.sh", compiler, ir, output, *(modules[n] for n in deps)],
                           cwd=work, check=True)

    for name, path in libs.items():
        folder = share / "modules" if name == "clyth-cdb" else work
        folder.mkdir(exist_ok=True, parents=True)
        compile_unit(path, folder / (name + ".cmod"), name=name)
    compile_unit(cdb / "tools/cdb_cli", commands / "cdb", "clyth-cdb", "clyth-cli", adapter=True)
    compile_unit(cdb / "tools/cdb_fingerprint", commands / "cdb-fingerprint", "clyth-cdb", "clyth-tls")
    if overlay:
        # Keep the existing OS interface, atlas and display drivers. Rebuild
        # both Clyth programs against this exact frontend and package set.
        rel = Path("lib/clyth/cdb-native")
        proof = rel / "overlay-manifest.json"
        old = json.loads((overlay / proof).read_bytes())
        for path, digest in old["files"].items():
            source = overlay / path
            if not source.resolve().is_relative_to(overlay) or hashlib.sha256(source.read_bytes()).hexdigest() != digest:
                raise ValueError("presenter file changed: " + path)
        updated = work / "renderer"
        shutil.copytree(overlay, updated, symlinks=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", Path(__file__).resolve().with_name("cdb-workbench.patch")],
                       cwd=updated, check=True)
        compile_unit(gui / "tools/renderer", updated / rel / "graphics", "clyth-gui")
        compile_unit(cdb / "tools/cdb_gui", updated / "bin/cdb-gui", "clyth-cdb", "clyth-gui")
        outputs = ["bin/cdb-desktop"]
        for program in ("bin/cdb-gui", str(rel / "graphics")):
            outputs.extend(program + ext for ext in ("", ".licenses.json", ".target.json"))
        for path in outputs:
            old["files"][path] = hashlib.sha256((updated / path).read_bytes()).hexdigest()
        version = json.loads((gui / "package.json").read_bytes())["version"]
        old.update(gui="clyth-gui@" + version, graphics="clyth-gui@" + version,
                   target=json.loads((updated / rel / "graphics.target.json").read_bytes()))
        (updated / proof).write_text(json.dumps(old, sort_keys=True, indent=2) + "\n")
        overlay = updated
    return commands, overlay
