#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Qualify the source store CLI over two loopback HTTPS origins and local files."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

spec = importlib.util.spec_from_file_location("fixture", Path(__file__).with_name("native-client.py"))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
ROOT = Path(__file__).resolve().parents[3]


def response(body):
    return b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(body) + body


def qualify(cli, work):
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLYTHP_")}
    env.update(HOME=str(work), PATH=str(work / "empty-path"))
    checks = []

    def run(*args, error=None, extra=None):
        result = subprocess.run([cli, *args], cwd=work, env=env | (extra or {}),
                                capture_output=True, timeout=30)
        if error is None:
            assert result.returncode == 0, (args, result.stderr)
        else:
            assert result.returncode != 0 and error in result.stderr.decode(), (args, result.stderr)
        return result.stdout.decode()

    def publish(reg, name, version, deps=(), compiler="^1.0.0"):
        package = work / (name + "-" + version)
        package.mkdir()
        (package / "unit.clyth").write_text("int32 result() { return 42; }\n")
        (package / "sources.txt").write_text("unit.clyth\n")
        (package / "LICENSE").write_bytes((ROOT / "LICENSE").read_bytes())
        (package / "package.json").write_text(json.dumps(dict(
            name=name, version=version, dependencies=deps, compiler=compiler, credits=["Clyth project"],
            repository=f"https://example.invalid/projects/{name}", license="MIT")))
        run("--registry", reg, "publish", package)

    lib, app = work / "unit-release", work / "app-release"
    publish(lib, "units", "1.2.0")
    publish(lib, "units", "1.3.0", compiler="2.0.0")
    publish(app, "tool", "1.0.0", ["units@^1.0.0"])
    run("--registry", app, "export", ".")
    name = "clyth-repo-store.json"
    local = app / name
    config = work / ".clythp.json"
    cert, priv = work / "cert.pem", work / "private.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                    "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
                    "-keyout", priv, "-out", cert], capture_output=True, check=True)
    env["CLYTHP_CA_FILE"] = str(cert)
    metadata, assets = {}, {}
    lock = work / "app.lock"
    dest = work / "install"
    query = "tool@^1.0.0"
    with fixture.registry(metadata, cert, priv) as raw, fixture.registry(assets, cert, priv) as releases:
        remote = f"https://localhost:{raw}/owner/clyth-repo-store/main/{name}"
        download = f"https://localhost:{releases}/independent/units/releases/download/v1"
        run("--registry", lib, "export", download)
        db = json.loads((lib / name).read_bytes())
        assert db["packages"][0]["noticeComponents"] == [{"id": "units@1.2.0", "spdx": "MIT"}]
        assert db["packages"][0]["source"].startswith(download)
        assert db["packages"][0]["repository"].endswith("/projects/units")
        index_path = "/owner/clyth-repo-store/main/" + name

        def serve_index(document):
            metadata[index_path] = response(json.dumps(document).encode())

        def sources(*addresses):
            config.write_text(json.dumps({"schemaVersion": 1,
                                         "sources": [{"index": str(address)} for address in addresses]}))

        serve_index(db)
        for obj in (lib / "objects").iterdir():
            path = "/independent/units/releases/download/v1/" + obj.name
            # Signed redirect queries may be required at a release host. The original
            # URL is the permanent locator; a temporary query must never enter the lock.
            assets[path] = (b"HTTP/1.1 302 Found\r\nLocation: /temporary/" +
                            obj.name.encode() + b"?fixture=ephemeral\r\nContent-Length: 0\r\n\r\n")
            assets["/temporary/" + obj.name + "?fixture=ephemeral"] = response(obj.read_bytes())
        sources(remote, local)
        assert set(run("search").splitlines()) == {"units@1.2.0", "tool@1.0.0"}
        assert run("--registry", remote, "search", "units") == "units@1.2.0\n"
        run("lock", "units@1.3.0", error="unknown package")
        run("lock", query, "-o", lock)
        orig = lock.read_bytes()
        rows = lock.read_text().splitlines()
        assert rows[0] == "clythp-lock-v3" and [s.split("\t")[0] for s in rows[1:]] == ["units@1.2.0", "tool@1.0.0"]
        assert download.encode() in orig and b"ephemeral" not in orig and b"MIT\t^1.0.0" in orig
        sources(local, remote)
        run("lock", query, "-o", lock)
        assert lock.read_bytes() == orig
        run("install", query, "--dest", dest)
        release = (dest / "current").resolve()
        assert (release / "lock").read_bytes() == orig
        assert (release / "tool@1.0.0/unit.clyth").read_text().startswith("int32 result")
        checks.append("multi-source dependency closure, numeric ranges, compiler filtering, stable locks, independent release origin and transient redirects")

        sources(remote, remote)
        run("lock", query, "-o", lock, error="duplicate package version")
        assert lock.read_bytes() == orig
        config.write_text("invalid config")
        assert run("--registry", remote, "search") == "units@1.2.0\n"
        assert run("search", extra={"CLYTHP_REGISTRY": str(local)}) == "tool@1.0.0\n"
        run("sync", lock, "--dest", work / "fresh-without-config")
        checks.append("duplicate identities rejected and explicit CLI/environment precedence; fresh locked sync skips all configured indexes")

        for field, value, diagnostic in [
                ("source", "/etc/passwd", "invalid relative"), ("notices", "../outside", "invalid relative"),
                ("source", "http://example.invalid/source", "HTTPS"), ("source", "https://u:p@localhost/asset", "credentials"),
                ("source", download + "/asset?credential=secret", "query"), ("sourceBlake2b256", "1234", "checksum"),
                ("dependencies", ["bad\tname@1.0.0"], "dependency"), ("compiler", ">=2.0", "compiler"),
                ("license", "MIT\n", "license")]:
            altered = dict(db["packages"][0])
            altered[field] = value
            serve_index({"schemaVersion": 1, "packages": [altered]})
            run("--registry", remote, "lock", "units@1.2.0", "-o", lock, error=diagnostic)
            assert lock.read_bytes() == orig

        serve_index(db)
        for field in ("sourceBlake2b256", "noticesBlake2b256"):
            digest = db["packages"][0][field]
            path = "/temporary/" + digest + "?fixture=ephemeral"
            previous = assets[path]
            assets[path] = response(b"integrity test fixture")
            run("--registry", remote, "install", "units@1.2.0", "--dest", dest, error="integrity")
            assets[path] = previous
            assert (dest / "current").resolve() == release and not list(dest.glob(".stage-*"))

        # A correctly checksummed ZIP with an illegal member name must still fail extraction.
        row = dict(db["packages"][0])
        original = (lib / "objects" / row["sourceBlake2b256"]).read_bytes()
        changed = original.replace(b"unit.clyth", b"../t.clyth")
        row.update(source=download + "/bad.zip", sourceBlake2b256=fixture.digest(changed))
        assets["/independent/units/releases/download/v1/bad.zip"] = response(changed)
        serve_index(dict(schemaVersion=1, packages=[row]))
        run("--registry", remote, "install", "units@1.2.0", "--dest", dest, error="invalid package path")
        assert (dest / "current").resolve() == release
        checks.append("malformed release metadata, unsafe locators, source/notice tampering and unsafe archive members rejected before selection")

    config.unlink()
    mirror = work / "mirror"
    for reg in (app, lib):
        shutil.copytree(reg / "objects", mirror / "objects", dirs_exist_ok=True)
    shutil.rmtree(app)
    shutil.rmtree(lib)
    run("--offline", "sync", lock, "--dest", dest)
    run("--offline", "sync", lock, "--dest", work / "missing", error="offline sync")
    fresh = work / "airgap"
    run("--offline", "--registry", mirror, "sync", lock, "--dest", fresh)
    assert (fresh / "current/lock").read_bytes() == orig
    module = work / "units.cmod"
    subprocess.run([ROOT / "dist/clythc", "build-module", fresh / "current/units@1.2.0",
                    "--name", "units", "-o", module], check=True, cwd=work, capture_output=True)
    assert module.is_file() and Path(str(module) + ".licenses.json").is_file()
    checks.append("offline installed-byte verification and fresh mirrored installation after both origins stop and original registry directories are removed; SDK compiles installed sources and notices")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cli", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    cli = args.cli.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        checks = qualify(cli, Path(scratch))
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    (out / "stores.json").write_text(json.dumps(dict(checks=checks, executableSha256=sha(cli),
        coreSha256=sha(cli.parents[1] / "libexec/clythp-core"), compilerSha256=sha(ROOT / "dist/clythc")), indent=2) + "\n")


if __name__ == "__main__":
    main()
