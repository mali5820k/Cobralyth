#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build the optional TLS binary payload from the frozen SDK and three offline source locks."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
LOCKS = {
    "web@0.1.0": "b743eab6afbd3da837853e7322d3492394748dc25698210833c2903a6fcae47a",
    "tlsio@0.2.1": "4f11088e6dd431308c68beb6bd6395a0a2be6eefc9e55a543a315ee0cea7d8ac",
    "tlsserver@0.1.0": "c6baaaffba689ffe52887f080ae908a2c0c36b8504c615f5bd6777f82a1fa6be",
}
MODULES = ("sha256", "tlskeys", "tlsrecords", "x25519", "x509", "tlsclient", "tlsio", "tlsserver")
OPENSSL_NOTICES = {
    "openssl-original-notices.tar.gz": "870d88f5af404d79106efd070b5f931684a5f7e8ac7b7e516d371a0e903da8f8",
    "openssl.json": "fd8994cf106733a02b5be78c094d9003ff235b5da968672eda39aff21e46075c",
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked(condition, message):
    if not condition:
        raise ValueError(message)


def run(*args, cwd=None):
    subprocess.run(args, check=True, cwd=cwd)


def notices(path):
    data = json.loads(path.read_bytes())["components"]
    indexed = {record["id"]: record for record in data}
    checked(len(indexed) == len(data), f"duplicate component in {path}")
    return indexed


def install_sources(cli, registry, work):
    packages = {}
    for key, expected in LOCKS.items():
        lock = registry / "locks" / (key + ".lock")
        checked(sha(lock) == expected, f"unqualified source lock: {key}")
        install = work / ("installed-" + key.split("@")[0])
        run(cli, "--offline", "--registry", registry, "sync", lock, "--dest", install)
        current = install / "current"
        checked((current / "lock").read_bytes() == lock.read_bytes(), f"installed lock differs: {key}")
        for line in lock.read_text().splitlines()[1:]:
            identity = line.split("\t", 1)[0]
            src = current / identity
            if identity in packages:
                # Identical lock identities across the three views must refer
                # to identical objects and notices, including offline aliases.
                other = packages[identity]
                for member in ("sources.zip", "sources.txt.licenses.json"):
                    checked(sha(src / member) == sha(other / member), f"conflicting source {identity}")
            else:
                packages[identity] = src
    return packages


def build_modules(sdk, packages, build):
    modules = {}
    closure = {}
    def build_one(identity):
        if identity in modules:
            return
        src = packages[identity]
        config = json.loads((src / "package.json").read_bytes())
        name = config["name"]
        checked(identity == name + "@" + config["version"], "installed package identity mismatch")
        dependencies = set()
        for child in config["dependencies"]:
            build_one(child)
            dependencies.add(child)
            dependencies.update(closure[child])
        target = build / (name + ".cmod")
        bindings = [item for key, module in modules.items() if key in dependencies
                    for item in ("--module", f"{key.split('@')[0]}={module}")]
        run(sdk, "build-module", src, "--name", name, *bindings, "-o", target, cwd=build)
        generated = notices(build / (target.name + ".licenses.json"))
        for key in sorted({identity} | dependencies):
            source = notices(packages[key] / "sources.txt.licenses.json")
            checked(all(generated.get(k) == record for k, record in source.items()),
                    f"lost source attribution: {name} / {key}")
        modules[identity] = target
        closure[identity] = dependencies
    for key in LOCKS:
        build_one(key)


def receipt(prefix):
    return {p.relative_to(prefix).as_posix(): ({"link": p.readlink().as_posix()} if p.is_symlink() else {"sha256": sha(p)})
            for p in sorted(prefix.rglob("*")) if p.is_symlink() or p.is_file()}


def build(cli, sdk, registry, tls_cache, out, wire):
    pin = (ROOT / "compiler/production-release.txt").read_text().strip()
    metadata = json.loads(subprocess.check_output([sdk, "--metadata"]))
    checked(metadata["release"] == pin, "compiler metadata differs from production release")
    out.mkdir(exist_ok=True, parents=True)
    checked(not (out / "prefix").exists(), "output already has a staged prefix")
    with TemporaryDirectory(dir=out) as scratch:
        work = Path(scratch)
        packages = install_sources(cli, registry, work)
        built = work / "build"
        built.mkdir()
        build_modules(sdk, packages, built)
        web = packages["web@0.1.0"]
        server = packages["tlsserver@0.1.0"]
        # This script also rebuilds the server module. Compare its archive and
        # notice to the independently built transitive closure before staging.
        module = built / "tlsserver.cmod"
        previous = sha(module), sha(built / "tlsserver.cmod.licenses.json")
        run("bash", server / "build-example.sh", sdk, built, built, built)
        checked(previous == (sha(module), sha(built / "tlsserver.cmod.licenses.json")),
                "server application build changed the qualified module or notice")
        run("bash", server / "build-signer.sh", sdk, ROOT, tls_cache, built)
        for name, expected in OPENSSL_NOTICES.items():
            checked(sha(built / "notices" / name) == expected, f"unexpected OpenSSL notice: {name}")
        run("sha256sum", "--quiet", "--strict", "-c", "SHA256SUMS", cwd=built / "notices")
        original = notices(ROOT / "packages/native/h2o/sources.txt.licenses.json")
        app = notices(built / "https-service.licenses.json")
        checked(app.get("h2o") == original["h2o"], "H2O attribution mismatch")
        checked("openssl" not in app, "Clyth serving ELF unexpectedly carries OpenSSL")
        for key in packages:
            if key.startswith("tlsio@"):
                continue
            for component, record in notices(packages[key] / "sources.txt.licenses.json").items():
                checked(app.get(component) == record, f"HTTPS application lost {component}")
        signer = notices(built / "tls-signer.licenses.json")
        expected = notices(built / "notices/openssl.json")
        checked(signer.get("openssl") == expected["openssl"] and "tlsserver@0.1.0" in signer,
                "private signer attribution mismatch")
        for name in ("tls-signer", "https-service"):
            run(sdk.parents[1] / "libexec/audit_no_gnu_abi.sh", built / name)
            checked("INTERP" not in subprocess.check_output(["readelf", "-l", built / name], text=True),
                    f"{name} requires a dynamic interpreter")
        result = {"release": pin, "locks": LOCKS, "sharedOpenSSLNotices": OPENSSL_NOTICES,
                  "webModuleSha256": {n: sha(built / n) for name in ("web", "h2wire")
                                     for n in (name + ".cmod", name + ".cmod.licenses.json")}}
        if wire:
            run("bash", web / "build-feed.sh", sdk, built, built, built / "feed", cwd=built)
            run("bash", web / "build-workers.sh", sdk, built)
            tests = ROOT / "packages/incubator/tlsserver/tests"
            run(sys.executable, "-B", tests / "https.py", "--out", built, "--feed", built / "feed",
                "--compiler", sdk, "--tls-modules", built)
            run(sys.executable, "-B", tests / "chain.py", "--out", built,
                "--signer", built / "tls-signer", "--feed", built / "feed")
            run(sys.executable, "-B", tests / "workers.py", "--out", built, "--workers", built / "http-workers")
            for filename in ("server-https.json", "served-chain.json", "tls-workers.json"):
                shutil.copyfile(built / filename, out / filename)
        prefix = work / "prefix"
        modules = prefix / "share/clyth/modules"
        tools = prefix / "lib/clyth/tlsserver"
        modules.mkdir(parents=True)
        tools.mkdir(parents=True)
        for name in MODULES:
            for suffix in (".cmod", ".cmod.licenses.json"):
                shutil.copy2(built / (name + suffix), modules / (name + suffix))
        for name in ("https-service", "tls-signer"):
            for suffix in ("", ".licenses.json"):
                shutil.copy2(built / (name + suffix), tools / (name + suffix))
        for name in ("run-signed.sh", "run-workers.sh"):
            shutil.copyfile(server / name, tools / name)
            (tools / name).chmod(0o755)
        relative = "../clythp/share/licenses/clythp"
        (tools / "notices").symlink_to(relative)
        inventory = receipt(prefix)
        prefix.rename(out / "prefix")
        (out / "payload.json").write_text(json.dumps(inventory, indent=2, sort_keys=True) + "\n")
        (out / "build.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("cli", "compiler", "registry", "tls-cache", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--wire", action="store_true", help="also run the independent and native loopback clients")
    args = parser.parse_args()
    build(args.cli.resolve(strict=True), args.compiler.resolve(strict=True), args.registry.resolve(strict=True),
          args.tls_cache.resolve(), args.out.resolve(), args.wire)
