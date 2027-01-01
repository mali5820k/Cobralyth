#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Stage a relocatable rev2 installation without changing any published SDK."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from canonical_tools import build_tools
from stdlib_driver import integrate, build_commands, build_modules

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PORTABLE = "clyth-1.0.0-linux-x86_64.tar.gz"
BASE_DIGEST = "d4878ce9e9561f3ea0053dedd58e72c6c5911d37b2f70994898488b453c83292"


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


# A qualification SDK may include a probe built for the host. It belongs
# only in the public tools directory on targets that build their own probe.
HOST_PROBES = {"bin/clyth-memcheck", "lib/clyth/exit-heap.o"}


def copy_compiler(source, dest):
    def skip(directory, entries):
        rel = Path(directory).relative_to(source)
        return [name for name in entries if (rel / name).as_posix() in HOST_PROBES]
    shutil.copytree(source, dest, symlinks=True, ignore=skip)


def inventory(root, exclude=()):
    entries = {}
    for item in sorted(root.rglob("*")):
        name = item.relative_to(root).as_posix()
        if name in exclude:
            continue
        if item.is_symlink():
            entries[name] = {"link": os.readlink(item)}
        elif item.is_file():
            entries[name] = {"sha256": digest(item), "mode": item.stat().st_mode & 0o777}
    return entries


def check_convergence(candidate, stages_file, stdlib):
    proof = json.loads((candidate / "bootstrap-receipt.json").read_bytes())
    stages = json.loads(stages_file.read_bytes())
    frontend = digest(candidate / "libexec/frontend")
    target = digest(candidate / "target-library.json")
    if (proof.get("release") != "v1.1.0" or proof.get("converged") is not True
            or proof.get("frontendSha256") != frontend
            or proof.get("allocatorSha256") != digest(candidate / "lib/allocator.o")
            or proof.get("mimallocDefaultPageFullRetain") != 0
            or proof.get("mimallocSliceShift") != 15
            or proof.get("mimallocInitialReserveKiB") != 131072
            or proof.get("mimallocOptFreeSmall") is not False
            or proof.get("defaultTargetManifestSha256") != target
            or proof.get("stages") != stages
            or [row["generation"] for row in stages] != [2, 3]
            or any(row["frontend"] != frontend for row in stages)
            or stages[0]["llvm"] != stages[1]["llvm"]):
        raise ValueError("Stage 2/3 evidence differs from this compiler or target library")
    for row in stages:
        name = f"selfhost-generation-{row['generation']}"
        if (digest(stages_file.parent / name / "libexec/frontend") != frontend
                or digest(stages_file.parent / (name + ".ll")) != row["llvm"]):
            raise ValueError(f"saved {name} differs from its recorded native or LLVM digest")
    version = json.loads((candidate / "target-library.json").read_bytes())["version"]
    release = stdlib / "artifacts" / ("v" + version)
    if (release / "target-manifest.sha256").read_text().split() != [target, "manifest.json"]:
        raise ValueError("standalone package target does not match the installed compiler default")
    return target


def stage_graphics(overlay, prefix, compiler_hash, target):
    relative = Path("lib/clyth/cdb-native")
    proof = relative / "overlay-manifest.json"
    record = json.loads((overlay / proof).read_bytes())
    identity = record["target"]
    if identity["compiler"] != compiler_hash or identity["manifestSha256"] != target:
        raise ValueError("renderer was built for another compiler or target")
    checked = set()
    commands = {"bin/cdb-desktop", "bin/cdb-gui", "bin/cdb-gui.licenses.json", "bin/cdb-gui.target.json"}
    for path in overlay.rglob("*"):
        rel = path.relative_to(overlay)
        if path.is_symlink():
            raise ValueError(f"renderer overlay contains a symlink: {rel}")
        if path.is_dir() or rel == proof:
            continue
        if rel.as_posix() not in commands and not rel.is_relative_to(relative):
            raise ValueError(f"renderer overlay contains an unexpected path: {rel}")
        if digest(path) != record["files"].get(rel.as_posix()):
            raise ValueError(f"renderer file differs from its manifest: {rel}")
        checked.add(rel.as_posix())
    if checked != set(record["files"]):
        raise ValueError("renderer overlay is missing files")
    shutil.copytree(overlay / relative, prefix / relative)
    changed = commands & checked
    if changed != {"bin/cdb-desktop"}:
        if changed != commands:
            raise ValueError("the new GUI executable needs its target and license companions")
        gui = json.loads((overlay / "bin/cdb-gui.target.json").read_bytes())
        if gui["manifestSha256"] != target or gui["compiler"] != compiler_hash:
            raise ValueError("CDB workbench was built with a different compiler or target")
    for command in changed:
        shutil.copy2(overlay / command, prefix / command)
    old = prefix / "lib/clyth/cdb-desktop"
    for obsolete in ("libexec", "share"):
        shutil.rmtree(old / obsolete)
    (old / "lib/libSDL2-2.0.so.0").unlink()
    subprocess.run([prefix / "bin/cdb-desktop", "--check"], check=True)
    return {k: record[k] for k in ("graphics", "gui")} | {"manifestSha256": digest(overlay / proof)}


def stage(candidate, stdlib, portable, store, output, receipt, graphics=None):
    if digest(portable) != BASE_DIGEST:
        raise ValueError("published V1 bootstrap/tool distribution checksum differs")
    if output.exists() or output.is_symlink():
        raise ValueError("choose a new installation directory")
    target = check_convergence(candidate, receipt, stdlib)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as scratch:
        work = Path(scratch)
        with tarfile.open(portable) as archive:
            archive.extractall(work, filter="data")
        prefix = work / "clyth-1.0.0"
        private = prefix / "lib/clyth"
        releases = private / "releases"
        baseline, = releases.iterdir()
        # Exclude the paths to local test toolchains and package clients. Their
        # published payloads from BASE_DIGEST supply the installed versions.
        inputs = inventory(candidate, HOST_PROBES | {"zig", "bin/clythp", "target-approvals.json", "host-bootstrap-receipt.json"})
        stamp = sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
        sdk = releases / ("clyth-v1.1.0-" + stamp)
        copy_compiler(candidate, sdk)
        integrate(sdk)
        # The cold host build's full command trace contains local paths and
        # timings. Preserve it with the qualification logs; the candidate's
        # own receipt already identifies the host source release and frontend.
        (sdk / "host-bootstrap-receipt.json").unlink(missing_ok=True)
        (sdk / "zig").unlink()
        (baseline / "zig").rename(sdk / "zig")
        shutil.copyfile(baseline / "bootstrap-receipt.json", sdk / "bootstrap-host-v1.json")
        shutil.rmtree(baseline)
        shutil.rmtree(private / "driver")
        (private / "locked-build.py").unlink()
        for link, destination in [(sdk / "bin/clythp", "../../../clythp/bin/clythp"),
                             (prefix / "bin/clythc", f"../lib/clyth/releases/{sdk.name}/bin/clythc"),
                             (private / "sdk/bin/clythc", f"../../releases/{sdk.name}/bin/clythc")]:
            link.unlink(missing_ok=True)
            link.symlink_to(destination)
            link.resolve(strict=True)
        # Test-target approvals are private to the qualification workspace.
        # A developer can install another verified target with install-stdlib.
        write_json(sdk / "target-approvals.json", [target])
        if json.loads((sdk / "target-approvals.json").read_bytes()) != [digest(sdk / "target-library.json")]:
            raise ValueError("the installed SDK must preapprove exactly its default target")
        share = prefix / "share/clyth"
        shutil.rmtree(share / "stdlib")
        shutil.copytree(stdlib, share / "stdlib", ignore=shutil.ignore_patterns(".git", ".build", "artifacts", "__pycache__", "objects"))
        editor_build = work / "editor-build"
        subprocess.run(["bash", ROOT / "scripts/package-lsp.sh"], cwd=ROOT, check=True,
                       env=dict(os.environ, GOPROXY="off", CLYTH_LSP_BUILD=str(editor_build),
                                CLYTH_LSP_DIST=str(share / "editors")))
        shutil.copy2(editor_build / "bin/linux-x64/clyth-lsp", prefix / "bin/clyth-lsp")
        build_commands(prefix, sdk, work)
        build_modules(share, sdk, store, work)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-target-selection.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-debug-imports.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-native.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-standalone.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-inspect.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-modules.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-live-ui.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-process.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-attachable.patch"], cwd=prefix, check=True)
        subprocess.run(["patch", "--batch", "-p1", "-i", HERE / "cdb-target-debug.patch"], cwd=prefix, check=True)
        (private / "cdb").mkdir()
        for source in ("channel.c", "cdb_native.py", "cdb_symbols.py", "embedded.py"):
            shutil.copy2(HERE / "cdb" / source, private / "cdb" / source)
        commands, graphics = build_tools(sdk / "bin/clythc", store, graphics, share, work)
        for item in commands.iterdir():
            shutil.copy2(item, prefix / "bin" / item.name)
        for item in (share / "modules").glob("cdb.cmod*"):
            item.unlink()
        workshop = share / "examples/cdb-workshop"
        for name in ("session.py", "invoice.clyth", "README.md"):
            example = workshop / name
            text = example.read_text().replace("import cdb\n", "import clyth-cdb\n")
            example.write_text(text.replace("cdb=", "clyth-cdb=").replace("modules/cdb.cmod", "modules/clyth-cdb.cmod"))
        shutil.copy2(HERE / "cdb-workshop.md", workshop / "README.md")
        session = workshop / "session.py"
        build = 'run(["clythc","build","invoice.clyth","--module",f"clyth-cdb={sdk}/share/clyth/modules/clyth-cdb.cmod","-o","invoice"])'
        if session.read_text().count(build) != 1:
            raise ValueError("invoice workshop build step changed")
        session.write_text(session.read_text().replace(build, 'run(["clyth","build","invoice.clyth","-o","invoice"])'))
        host = prefix / "bin/cdb-session-host"
        subprocess.run([sdk / "libexec/zig-c.sh", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", "-g0", "-s",
                        ROOT / "ecosystem/cdb/os/session.c", sdk / "lib/allocator.o", "-pthread", "-o", host], check=True)
        subprocess.run([sdk / "libexec/audit_no_gnu_abi.sh", host], check=True)
        # An opt-in diagnostic link object. Ordinary builds never link it.
        checker = private / "memcheck"
        checker.mkdir()
        shutil.copy2(HERE / "memcheck/clyth-memcheck", prefix / "bin/clyth-memcheck")
        subprocess.run([sdk / "libexec/zig-c.sh", "-g0", "-I" + str(ROOT / "third-party/mimalloc/include"),
                        "-c", HERE / "memcheck/exit-heap.c", "-o", checker / "exit-heap.o"], check=True)
        subprocess.run([sdk / "libexec/audit_no_gnu_abi.sh", checker / "exit-heap.o"], check=True)
        subprocess.run([sys.executable, "-B", HERE / "openssl/provider.py", "--package-manager",
                        sdk, "x86_64-linux-musl", private / "clythp"], check=True)
        package_manager = {"defaultHttps": "OpenSSL", "opensslVersion": "4.1.1"}
        core_work = work / "package-manager"
        subprocess.run([sys.executable, "-B", HERE / "build-clythp-core.py",
                        "--compiler", sdk / "bin/clythc", "--official-store", store, "--work", core_work], check=True)
        built = json.loads((core_work / "clythp-core.target.json").read_bytes())
        if built["manifestSha256"] != target or built["compiler"] != digest(sdk / "libexec/frontend"):
            raise ValueError("package manager built with a different compiler or standard library")
        for suffix in ("", ".licenses.json", ".target.json"):
            name = "clythp-core" + suffix
            shutil.copy2(core_work / name, private / "clythp/libexec" / name)
        tool_info = share / "tools/clythp"
        tool_info.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(store / "locks/clyth-http.lock", tool_info / "https-dependencies.lock")
        package_manager.update(version="0.3.4",
                               nativeHttps="--native-https-ca PEM",
                               coreSha256=digest(core_work / "clythp-core"),
                               lockSha256=digest(tool_info / "https-dependencies.lock"))
        renderer = stage_graphics(graphics, prefix, digest(sdk / "libexec/frontend"), target) if graphics else None
        if graphics and (share / "stdlib/modules/clyth-plot").is_dir():
            # Compile through the installed driver and the same import graph
            # that an ordinary application uses. Avoid a second source copy.
            plot = share / "examples/plot"
            plot.mkdir()
            subprocess.run([prefix / "bin/clyth", "build",
                            share / "stdlib/modules/clyth-plot/examples/oscillator.clyth",
                            "-o", plot / "oscillator"], cwd=work, check=True)
            shutil.copy2(HERE / "clyth-gui", prefix / "bin/clyth-gui")
        write_json(share / "v1.1.0.json", {"sdk": sdk.name, "hostArchiveSha256": BASE_DIGEST,
                   "targetManifestSha256": digest(sdk / "target-library.json"),
                   "frontendSha256": digest(sdk / "libexec/frontend"),
                   "selfHostReceiptSha256": digest(sdk / "bootstrap-receipt.json"),
                   "lspSha256": digest(prefix / "bin/clyth-lsp"),
                   "standardModulesSha256": digest(share / "stdlib/modules.json"), "cliSha256": digest(prefix / "bin/clyth"),
                   "packageManager": package_manager, "nativeCdbPresenter": renderer})
        write_json(share / "payload.json", inventory(prefix, {"share/clyth/payload.json"}))
        for link in prefix.rglob("*"):
            if link.is_symlink() and not link.resolve(strict=True).is_relative_to(prefix):
                raise ValueError(f"installation depends on an external link: {link.relative_to(prefix)}")
        prefix.rename(output)
        print(output / "bin/clythc", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--self-host-receipt", type=Path, required=True,
                        help="selfhost-generations.json beside the two independently emitted generations")
    portable = ROOT / ".build/sdk/downloads" / PORTABLE
    if not portable.is_file():
        portable = ROOT / "artifacts/v1.0.0" / PORTABLE
    parser.add_argument("--portable", type=Path, default=portable)
    parser.add_argument("--official-store", type=Path, required=True,
                        help="reviewed offline registry with the canonical package names")
    parser.add_argument("--graphics-overlay", type=Path, required=True,
                        help="qualified platform presenter, atlas and drivers for the native CDB renderer")
    args = parser.parse_args()
    stage(args.sdk.resolve(), args.stdlib.resolve(), args.portable, args.official_store.resolve(),
          args.out.resolve(), args.self_host_receipt, args.graphics_overlay.resolve())
