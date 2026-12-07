#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build the HTTPS service and signer from their installed release sources."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("cli", "compiler", "checkout", "registry", "tls-cache", "out"):
        parser.add_argument("--" + flag, required=True, type=Path)
    parser.add_argument("--https", action="store_true", help="run the independent TLS client over loopback")
    args = parser.parse_args()
    cli, compiler = args.cli.resolve(), args.compiler.resolve()
    out, repo, registry = args.out.resolve(), args.checkout.resolve(), args.registry.resolve()
    out.mkdir(parents=True, exist_ok=True)
    modules = out / "modules"
    modules.mkdir(exist_ok=True)
    lock_hashes = {}
    for identity in ["web@0.1.0", "tlsserver@0.1.0"]:
        lock = registry / "locks" / (identity + ".lock")
        lock_hashes[identity] = sha(lock)
        dest = out / ("installed-" + identity.split("@")[0])
        subprocess.run([cli, "--offline", "--registry", registry, "sync", lock, "--dest", dest], check=True)
        sources = dest / "current"
        closures = {}
        built = {}
        for line in lock.read_text().splitlines()[1:]:
            key, _, _, deps = line.split("\t")
            if key == "tlsserver@0.1.0":
                continue
            name = key.split("@")[0]
            module = modules / (name + ".cmod")
            needed = set()
            for requirement in ([] if deps == "-" else deps.split(",")):
                dep = requirement.split("@")[0]
                needed.add(dep)
                needed.update(closures[dep])
            bindings = [part for dep, path in built.items() if dep in needed
                        for part in ("--module", f"{dep}={path}")]
            subprocess.run([compiler, "build-module", sources / key, "--name", name, *bindings, "-o", module], check=True, cwd=out)
            closures[name] = needed
            built[name] = module
    server = out / "installed-tlsserver/current/tlsserver@0.1.0"
    subprocess.run(["bash", server / "build-example.sh", compiler, modules, modules, out], check=True)
    subprocess.run(["bash", server / "build-signer.sh", compiler, repo, args.tls_cache.resolve(), out], check=True)
    for binary, expected in [("tls-signer", {"openssl", "musl", "mimalloc", "tlsserver@0.1.0"}),
                             ("https-service", {"h2o", "web@0.1.0", "tlsserver@0.1.0", "tlsclient@0.3.0"})]:
        components = json.loads((out / (binary + ".licenses.json")).read_bytes())["components"]
        assert expected <= {rec["id"] for rec in components}
        assert "INTERP" not in subprocess.check_output(["readelf", "-l", out / binary], text=True)
    subprocess.run(["sha256sum", "--strict", "-c", "SHA256SUMS"], cwd=out / "notices", check=True)
    if args.https:
        web = out / "installed-web/current/web@0.1.0"
        feed = out / "feed"
        subprocess.run(["bash", web / "build-feed.sh", compiler, modules, modules, feed], check=True)
        fixture_package = repo / "packages/incubator/tlsserver"
        for launcher in ["run-signed.sh", "run-workers.sh"]:
            assert sha(fixture_package / launcher) == sha(server / launcher)
        subprocess.run(["bash", web / "build-workers.sh", compiler, out], check=True)
        subprocess.run([sys.executable, "-B", fixture_package / "tests/https.py",
                        "--out", out, "--feed", feed, "--compiler", compiler, "--tls-modules", modules], check=True)
        subprocess.run([sys.executable, "-B", fixture_package / "tests/chain.py", "--out", out,
                        "--signer", out / "tls-signer", "--feed", feed], check=True)
        subprocess.run([sys.executable, "-B", fixture_package / "tests/workers.py", "--out", out,
                        "--workers", out / "http-workers"], check=True)
    proof = dict(lockSha256=lock_hashes, compilerSha256=sha(compiler), clientSha256=sha(cli),
                 hashes={name: sha(out / name) for name in ["tlsserver.cmod", "tls-signer", "https-service",
                         "tls-signer.licenses.json", "https-service.licenses.json", "notices/openssl-original-notices.tar.gz"]},
                 loopbackReceipts={name: json.loads((out / name).read_bytes()) for name in
                                   ["server-https.json", "served-chain.json", "tls-workers.json"]} if args.https else None)
    (out / "installed-server.json").write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
