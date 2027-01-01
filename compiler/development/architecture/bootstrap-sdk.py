#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the Linux x86-64 developer SDK without an installed Clyth compiler."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
INPUTS = HERE / "sdk-inputs"
AREA = ROOT / ".build/sdk"
VERSION = "1.1.0"
HOST = "clyth-1.0.0-linux-x86_64.tar.gz"
PINS = {
    HOST: "d4878ce9e9561f3ea0053dedd58e72c6c5911d37b2f70994898488b453c83292",
    "desktop-linux-x86_64.tar.xz": "46021512007c7d0a5f213da68d7fe52303990acf97e4ad0f7d28c9d55f45daa3",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def run(*args, cwd=ROOT, **kwargs):
    subprocess.run(args, cwd=cwd, check=True, **kwargs)


def python(script, *args):
    run(sys.executable, "-B", script, *args)


def checked(path, name):
    require(digest(path) == PINS[name], f"Checksum mismatch for {path}. Expected {PINS[name]}")
    return path


def acquire_host(offline):
    name, repo, tag = HOST, "Cobralyth", "v1.0.0"
    cache = AREA / "downloads" / name
    for local in [ROOT / "artifacts" / tag / name, cache, INPUTS / name]:
        if local.is_file():
            return checked(local, name)
    url = f"https://github.com/mali5820k/{repo}/releases/download/{tag}/{name}"
    require(not offline, f"Offline input missing. Place {url} in {cache}")
    cache.parent.mkdir(exist_ok=True)
    print("Downloading", url)
    with tempfile.TemporaryDirectory(dir=cache.parent) as tmp:
        download = Path(tmp) / name
        require(shutil.which("curl"), "Install curl for the first build or supply the offline archives")
        run("curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL", "--retry", "3",
            "--connect-timeout", "20", "--output", download, url)
        checked(download, name).replace(cache)
    return cache


def unpack(path, directory):
    with tarfile.open(path) as tar:
        tar.extractall(directory, filter="data")


def prepare_library(work):
    source = ROOT / "clyth-stdlib"
    require((source / "VERSION").read_text().strip() == VERSION, "Expected clyth-stdlib " + VERSION)
    # Work on private copies so local edits can be compiled without changing release locks.
    dest = work / "library"
    for folder in ("modules", "core"):
        shutil.copytree(source / folder, dest / folder,
                        ignore=shutil.ignore_patterns(".git", ".build", "artifacts", "__pycache__"))
    rows = load(dest / "core/modules.json")
    require({p.name for p in (dest / "modules").iterdir() if p.is_dir()} ==
            {r["name"] for r in rows}, "Module inventory does not match the standard library catalog")
    for row in rows:
        name = row["name"]
        manifest = dest / "modules" / name / "package.json"
        meta = load(manifest)
        require(meta["name"] == name and meta["version"] == row["version"] == VERSION,
                f"Unexpected module identity: {name}")
        require(meta["repository"] == "https://github.com/mali5820k/Cobralyth",
                f"Unexpected module repository: {name}")
    return dest


def seed_client(work, sdk, modules):
    # Build a local-only client first. The released client is rebuilt with the
    # HTTPS provider later. No external registry is consulted by either step.
    client = work / "client"
    (client / "bin").mkdir(parents=True)
    (client / "libexec").mkdir()
    run(sdk / "libexec/zig-c.sh", "-std=c11", "-g0", "-s",
        ROOT / "ecosystem/clythp/native/session.c", sdk / "lib/allocator.o", "-pthread",
        "-o", client / "bin/clythp")
    python(HERE / "build-clythp-core.py", "--compiler", sdk / "bin/clythc",
           "--source-modules", modules, "--work", work / "client-build")
    shutil.copy2(work / "client-build/clythp-core", client / "libexec/clythp-core")
    return client / "bin/clythp"


def assemble(work, sdk, library, client):
    store = work / "store"
    core = library / "core"
    catalog = load(core / "modules.json")

    def pm(*args):
        run(client, "--registry", store, *args, cwd=work, stdout=subprocess.DEVNULL)

    for row in catalog:
        pm("publish", library / "modules" / row["name"])
    pm("export", ".")
    active = {r["name"]: r for r in load(store / "clyth-repo-store.json")["packages"]}
    paths = []
    for row in catalog:
        package = active[row["name"]]
        row["dependencies"] = package["dependencies"]
        for kind in ("source", "notices"):
            key = kind + "Blake2b256"
            row[key] = package[key]
            paths.append("objects/" + row[key])
            row[kind + "Sha256"] = digest(store / "objects" / row[key])
    save(core / "modules.json", catalog)
    meta = load(core / "package.json")
    meta["resources"] = sorted([p for p in meta["resources"] if not p.startswith("objects/")] + paths)
    save(core / "package.json", meta)
    python(core / "scripts/pack-modules.py", "--registry", store)
    pm("publish", core)
    pm("export", ".")
    (store / "locks").mkdir(exist_ok=True)
    for name in [r["name"] for r in catalog] + ["clyth-stdlib"]:
        lock = store / "locks" / (name + ".lock")
        pm("lock", name, "-o", lock)
        expected = (core if name == "clyth-stdlib" else library / "modules" / name) / "release.lock"
        shutil.copyfile(lock, expected)
    python(core / "build-release.py", "--cli", client, "--sdk", sdk,
           "--out", core / "artifacts" / ("v" + VERSION))
    return store


def verify(prefix, work):
    metadata = load(prefix / "share/clyth/v1.1.0.json")
    core = prefix / "share/clyth/stdlib"
    require(metadata["standardModulesSha256"] == digest(core / "modules.json"), "Changed SDK catalog")
    for row in load(core / "modules.json"):
        require((core / "compiled" / (row["name"] + ".cmod")).is_file(), "Missing " + row["name"])
    for name in ("clyth", "clythc", "clythp", "cdb", "cdb-desktop", "clyth-lsp"):
        require(os.access(prefix / "bin" / name, os.X_OK), "Missing tool " + name)
    cli = prefix / "bin/clyth"
    run(cli, "--version")
    run(prefix / "bin/clythp", "--version")
    run(cli, "new", "hello", cwd=work)
    app = work / "hello"
    run(cli, "build", cwd=app)
    require(subprocess.check_output([app / "app"], cwd=app).strip() == b"Hello, world!", "Hello World failed")
    source = work / "http-test.clyth"
    shutil.copyfile(core / "modules/clyth-http/tests/check.clyth", source)
    run(cli, "build", source, "-o", work / "http-test", cwd=work)
    run(work / "http-test", cwd=work)


def stage_arm64(work, host, library, store, archive, destination):
    """Cross-link with the host tools. Run both compiler generations on ARM64."""
    arm = work / "arm"
    python(HERE / "build-aarch64.py", "--architecture-build", work / "compiler",
           "--stdlib", library / "core", "--out", arm)
    server = arm / "lsp/clyth-lsp"
    server.parent.mkdir()
    with zipfile.ZipFile(host / "share/clyth/editors/vscode-clyth-lsp.VSIX") as vsix:
        server.write_bytes(vsix.read("extension/bin/linux-arm64/clyth-lsp"))
    server.chmod(0o755)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        output = Path(temp) / "stage"
        python(HERE / "stage-aarch64.py", "--arm", arm, "--stdlib", library / "core",
               "--store", store, "--zig", archive, "--output", output)
        (output / ("clyth-" + VERSION)).rename(destination)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="only use checked local inputs")
    parser.add_argument("--out", type=Path, default=ROOT / "dist" / ("clyth-" + VERSION))
    parser.add_argument("--arm64-out", type=Path, help="also build a Linux ARM64 SDK in a fresh directory")
    parser.add_argument("--arm64-zig", type=Path, help="pinned zig-aarch64-linux-0.16.0.tar.xz")
    args = parser.parse_args()
    require(bool(args.arm64_out) == bool(args.arm64_zig), "provide both ARM64 arguments")
    if args.arm64_out:
        arm = args.arm64_out.absolute()
        require(not arm.exists() and not arm.is_symlink(), "choose a fresh ARM64 output directory")
        host = args.out.resolve()
        require(not arm.resolve().is_relative_to(host) and not host.is_relative_to(arm.resolve()),
                "choose separate SDK outputs")
        require(shutil.which("qemu-aarch64-static") and shutil.which("llvm-objcopy"),
                "ARM64 builds need qemu-aarch64-static and llvm-objcopy")
        require(args.arm64_zig.is_file() and digest(args.arm64_zig) ==
                "ea4b09bfb22ec6f6c6ceac57ab63efb6b46e17ab08d21f69f3a48b38e1534f17",
                "incorrect ARM64 Zig archive")
        arm.parent.mkdir(parents=True, exist_ok=True)
    require(platform.system() == "Linux" and platform.machine() == "x86_64", "Requires Linux x86-64")
    require(sys.version_info >= (3, 12), "Requires Python 3.12+")
    require((ROOT / "VERSION").read_text().strip() == VERSION, "Wrong release for this build script")
    for tool in ("go", "patch", "make", "perl", "objcopy", "ar", "ranlib", "opt", "ld.lld", "tar", "xz", "zip"):
        require(shutil.which(tool), "Required tool missing: " + tool)
    out = args.out.absolute()
    check_payload = runpy.run_path(str(HERE / "build-distributions.py"))["verify_prefix"]
    require(not out.is_symlink() and (not out.exists() or
            (out / "share/clyth/v1.1.0.json").is_file()), "Choose a new SDK output directory")
    if out.exists():
        check_payload(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    AREA.mkdir(parents=True, exist_ok=True)
    lock = (AREA / "build.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.environ.update(CLYTH_ZIG_TARGET="x86_64-linux-musl", CLYTH_PRODUCTION_LTO="off",
                      ZIG_LOCAL_CACHE_DIR=str(AREA / "zig-local"), ZIG_GLOBAL_CACHE_DIR=str(AREA / "zig-global"),
                      CLYTH_TOOLCHAIN_CACHE=str(AREA / "tool-cache"), GOCACHE=str(AREA / "go-cache"),
                      GOTOOLCHAIN="local", GOPROXY="off", CLYTH_OPENSSL_BUILD=str(AREA / "openssl-deterministic"),
                      CLYTH_SOURCE_ROOT=str(ROOT))
    for var in ("CLYTH_BENCH_SDK", "CLYTH_REGISTRY", "CLYTHC"):
        os.environ.pop(var, None)
    with tempfile.TemporaryDirectory(dir=AREA) as scratch, tempfile.TemporaryDirectory(dir=out.parent) as dest:
        work = Path(scratch)
        print("[1/6] Verify bootstrap and SDK inputs")
        frozen = ROOT / "tests/release/publication/check-frozen-inputs.py"
        python(frozen)
        portable = acquire_host(args.offline)
        library = prepare_library(work)
        desktop = "desktop-linux-x86_64.tar.xz"
        unpack(checked(INPUTS / desktop, desktop), work / "desktop")
        print("[2/6] Build and verify the frozen v1.0.0 host")
        if not (ROOT / "dist/clythc").exists():
            run(ROOT / "build_bootstrapped_binary.sh")
        print("[3/6] Rebuild v1.1.0 and compare Stage 2 and Stage 3")
        folder = work / "compiler"
        python(HERE / "build.py", "--sdk-output", folder)
        sdk = folder / "selfhost-generation-3"
        print("[4/6] Build the local package client and standard library")
        client = seed_client(work, sdk, library / "modules")
        store = assemble(work, sdk, library, client)
        print("[5/6] Compile SDK modules, debugger, CLI, package manager and editors")
        staged = Path(dest) / "sdk"
        python(HERE / "stage-sdk.py", "--sdk", sdk, "--portable", portable,
               "--stdlib", library / "core", "--official-store", store, "--out", staged,
               "--graphics-overlay", work / "desktop",
               "--self-host-receipt", folder / "selfhost-generations.json")
        print("[6/6] Check tools, new project, standard library imports and frozen inputs")
        verify(staged, work)
        check_payload(staged)
        python(frozen)
        if args.arm64_out:
            stage_arm64(work, staged, library, store, args.arm64_zig.resolve(), arm)
            print("ARM64 SDK ready:", arm)
        previous = Path(dest) / "previous"
        if out.exists():
            check_payload(out)
            out.rename(previous)
        try:
            staged.rename(out)
        except BaseException:
            if previous.exists():
                previous.rename(out)
            raise
    print("SDK ready:", out)
    print('Add to PATH with: export PATH="' + str(out / 'bin') + ':$PATH"')


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"SDK build failed: {error}")
