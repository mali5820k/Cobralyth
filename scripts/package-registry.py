#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build and independently verify the relocatable Clyth source release registry."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
INCUBATOR = Path("packages/incubator")
CDB = Path("ecosystem/cdb")
sys.path.insert(0, str(ROOT / "scripts/official-packages"))
from stage import stage_crypto, stage_graphics

RELEASE = "clyth-source-packages-1.0.0-5"
RENDERER = ROOT / "dist/artifacts/optional/clyth-cdb-renderer-1.0.0-4-x86_64-linux-musl.tar.gz"
PRIOR_SOURCE_MIRROR = ROOT / "dist/artifacts/official-ecosystem/1.0.0-4/clyth-source-packages-1.0.0-4.tar.gz"
PRIOR_SOURCE_SHA = "8ef8983c53dfcda4754f0095584bf900b200b2bc169254670475056f3a488e3e"
SERVICE_TOOLS = "clyth-native-service-tools-0.1.0-x86_64-linux-musl.tar.gz"
SERVICE_TOOLS_SHA = "e2632284648feaf7100887a019a60611dc87170cd8da10f1083549aef68c2b1f"
INDEX = "clyth-repo-store.json"
PREVIOUS_TLS_PREVIEW = ROOT / "dist/artifacts/optional/clyth-native-tls-experimental-0.3.0-x86_64-linux-musl.tar.gz"
PREVIOUS_TLS_SHA = "e1f13e0cd27acbab0520d9e425917b91f94a10ea02bc4591562c0d483564e480"
TLS_PREVIEW = ROOT / "dist/artifacts/optional/clyth-native-tls-experimental-0.4.0-x86_64-linux-musl.tar.gz"
# A candidate must have a reviewed identity before it can be published by this driver.
TLS_PREVIEW_SHA = "f49cc2979ea28c58f821cccc325b99a69c8e7a6d0f914f3faa70deb0fba7c8a6"
APPLICATIONS = {"graphics", "cdb_gui", "cdb_cli", "cdb_fingerprint"}
# Status describes the implementation. Every listed source passes this distribution's gate.
PACKAGES = {
    "raycore": (INCUBATOR / "raycore", "qualified", "Portable native Clyth logical-pixel geometry, RGBA raster, bitmap text and explicit-state controls derived from raylib 5.5 and raygui 4.0."),
    "graphics": (INCUBATOR / "graphics", "experimental", "Raylib/raygui source integration and Linux x86-64 musl presenter rebuild kit."),
    "aesgcm": (Path("experimental/native-tls/record"), "experimental", "Native AES-128-GCM; the candidate remains under security review."),
    "p256": (Path("experimental/native-tls/p256"), "experimental", "Native secp256r1 ECDH; the candidate remains under security review."),
    "digest": (INCUBATOR / "digest", "qualified", "Unkeyed public-data BLAKE2b-256."),
    "sha256": (INCUBATOR / "sha256", "qualified", "Public-data SHA-256."),
    "tlskeys": (INCUBATOR / "tlskeys", "experimental", "TLS 1.3 HKDF-SHA256 key derivation."),
    "x25519": (INCUBATOR / "x25519", "experimental", "X25519 key agreement."),
    "x509": (INCUBATOR / "x509", "experimental", "Restricted RSA/SHA-256 certificate verification profile."),
    "tlsrecords": (INCUBATOR / "tlsrecords", "experimental", "ChaCha20-Poly1305 TLS 1.3 record protection."),
    "tlsclient": (INCUBATOR / "tlsclient", "experimental", "Native TLS 1.3 client with an explicitly selected trust anchor."),
    "tlsserver": (INCUBATOR / "tlsserver", "experimental", "Native TLS 1.3 server with a separate RSA-PSS signing helper."),
    "tlsio": (INCUBATOR / "tlsio", "experimental", "TLS client over caller-supplied stream or socket owners."),
    "serial": (INCUBATOR / "serial", "experimental", "Linux serial module and native helper sources."),
    "h2wire": (Path("packages/native/h2o"), "qualified", "SDK HTTP/2 protocol module."),
    "web": (INCUBATOR / "http", "experimental", "Linux HTTP/1.1 and HTTP/2 application framework."),
    "gui": (INCUBATOR / "gui", "experimental", "GUI event and command module. The window presenter is a separate native tool."),
    "cdb": (CDB, "experimental", "Trace debugger engine and source-debugger helpers."),
    "cdb_cli": (CDB / "cli", "experimental", "Command-line client of the cdb engine."),
    "cdb_gui": (CDB / "gui", "experimental", "GUI debugger client using the separate window presenter."),
    "cdb_fingerprint": (CDB / "examples/fingerprint", "experimental", "Standalone debugger application using cdb and sha256."),
}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def document(path):
    return json.loads(path.read_bytes())


def write_json(path, obj):
    path.write_text(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def run(args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, **kwargs)


def service_companion(work, direct, mirror):
    if direct is None:
        check(sha(mirror) == PRIOR_SOURCE_SHA, "revision 4 source mirror differs from its sealed identity")
        prior_path = "clyth-source-packages-1.0.0-4/supplements/" + SERVICE_TOOLS
        direct = work / SERVICE_TOOLS
        with tarfile.open(mirror) as release:
            item = release.getmember(prior_path)
            check(item.isfile(), "invalid service companion in previous mirror")
            with direct.open("wb") as target:
                shutil.copyfileobj(release.extractfile(item), target)
    check(direct.name == SERVICE_TOOLS and sha(direct) == SERVICE_TOOLS_SHA,
          "service tools differ from the independently qualified revision 4 companion")
    return direct


def collect(store, work, cli, renderer, tls_preview, previous_tls, service_tools):
    store.mkdir()
    publication = work / "publication"
    h2wire = work / "h2wire"
    run([sys.executable, "-B", ROOT / INCUBATOR / "http/stage-h2wire.py", h2wire])
    origin, = [line.removeprefix("URL:").strip()
               for line in (ROOT / "compiler/distribution/clyth.spec").read_text().splitlines()
               if line.startswith("URL:")]
    staged = {"h2wire": h2wire, "graphics": stage_graphics(ROOT, work, renderer)}
    for crypto in ("aesgcm", "p256"):
        staged[crypto] = stage_crypto(ROOT, work, crypto)
    previous = document(ROOT / "scripts/official-packages/prior-releases.json")["releases"]
    for name, (path, _, _) in sorted(PACKAGES.items()):
        src = staged.get(name, ROOT / path)
        check(document(src / "package.json")["name"] == name, f"incorrect package identity in {src}")
        run([cli, "--registry", publication, "publish", src])
    run([cli, "--registry", publication, "export", "."])
    index = document(publication / INDEX)
    shutil.copytree(publication / "objects", store / "objects")
    shutil.copyfile(publication / "index", store / "index")
    (store / "locks").mkdir()
    for row in index["packages"]:
        name, version = row["name"], row["version"]
        key = f"{name}@{version}"
        path, status, scope = PACKAGES[name]
        release = store / "releases" / name / version
        release.mkdir(parents=True)
        row.update(upstreamSourceRepository=row.pop("repository", origin), sourceDirectory=path.as_posix(),
                   status=status, scope=scope)
        if name == "web":
            row["optionalExampleDependencies"] = {"examples/feed.clyth": ["tlsclient@0.3.0"]}
        if name == "tlsserver":
            row["optionalExampleDependencies"] = {"examples/https.clyth": ["web@0.1.0"]}
            openssl = next(c for c in document(ROOT / "ExternalLicenses.json")["components"] if c["id"] == "openssl")
            archive, = openssl["vendoredFiles"]
            check(sha(ROOT / archive["path"]) == archive["sha256"], "signer dependency differs from OpenSSL source pin")
            row["externalBuildDependencies"] = [{
                "target": "tls-signer",
                "component": openssl["id"],
                "version": "3.5.9",
                "spdx": openssl["spdx"],
                "upstream": openssl["pinnedSourceUrl"],
                "source": archive["path"],
                "sourceSha256": archive["sha256"],
                "redistributionNotices": ["tls-signer.licenses.json", "notices/openssl-original-notices.tar.gz"],
            }]
        for field, suffix in [("source", ".zip"), ("notices", ".licenses.json")]:
            obj = store / row[field]
            asset = release / (f"{name}-{version}" + suffix)
            os.link(obj, asset)
            row[field] = asset.relative_to(store).as_posix()
            row[field + "Sha256"] = sha(asset)
        run([cli, "--registry", publication, "lock", key, "-o", store / "locks" / (key + ".lock")])
        row["portableLock"] = "locks/" + key + ".lock"
        row["lockSha256"] = sha(store / row["portableLock"])
        if key in previous:
            check(all(row[k] == v for k, v in previous[key].items()),
                  f"content changed at immutable identity {key}; increment its version")
        write_json(release / "release.json", row)
    check(sha(tls_preview)==TLS_PREVIEW_SHA, "native TLS preview differs from its frozen qualification archive")
    check(sha(previous_tls)==PREVIOUS_TLS_SHA, "previous native TLS release differs from its sealed bytes")
    supplemental=store / "supplements"
    supplemental.mkdir()
    extra=[]
    for asset, identity, version, repository, scope in [
        (service_tools, "native-service-tools", "0.1.0", "clyth-native-service-tools",
         "Frozen Linux HTTP worker, serial helper, native HTTPS example, and OpenSSL RSA signing fallback; source and original notices included."),
        (previous_tls, "native-tls-preview", "0.3.0", "clyth-native-tls-preview",
         "Experimental integrated RSA-PSS signer, extended X.509 paths, AES-GCM, P-256 and native clythp HTTPS transport. "
         "Approved only for isolated qualification; OpenSSL remains the installed SDK fallback."),
        (tls_preview, "native-tls-preview", "0.4.0", "clyth-native-tls-preview",
         "Experimental native RSA, TLS interoperability and clythp transport; adds authenticated direct CRLs "
         "and explicit certificate policies. Review qualification boundaries in the independent release. "
         "The installed SDK continues to use the OpenSSL fallback."),
        (renderer, "musl-graphics-presenter", "0.1.0", "clyth-graphics",
         "Optional Linux x86-64 native presenter with musl SDL2, X11 and OpenGL 3.3 system dependencies.")
    ]:
        shutil.copyfile(asset, supplemental / asset.name)
        extra.append(dict(id=identity, version=version, repositoryName=repository, status="experimental",
                          target="x86_64-linux-musl", archive="supplements/"+asset.name,
                          sha256=sha(asset), scope=scope, installMethod="manual tar extraction",
                          compiler="1.0.0", archiveContainsSources=True))
    index["supplementalArtifacts"]=extra
    write_json(store / INDEX, index)
    write_json(store / "qualified-packages.json", dict(
        schemaVersion=1, sdkVersion="1.0.0", packagingRevision=5,
        productionSdk=(ROOT / "compiler/production-release.txt").read_text().strip(),
        supplementalArtifacts=extra,
        packages=[{k:r[k] for k in ("name","version","compiler","status","scope","dependencies","sourceSha256","noticesSha256","portableLock","lockSha256","sourceDirectory")} for r in index["packages"]],
        qualification="Source archives, attribution and offline dependency closure verified; status and scope apply per component.",
        securityBoundary="Native TLS and cryptographic previews remain experimental. Installed SDK HTTPS uses the qualified static OpenSSL fallback."
    ))
    shutil.copyfile(ROOT / "LICENSE", store / "LICENSE")
    shutil.copyfile(ROOT / "ecosystem/clythp/OFFLINE-REGISTRY.md", store / "README.md")
    files = sorted(p for p in store.rglob("*") if p.is_file())
    (store / "SHA256SUMS").write_text("".join(f"{sha(p)}  {p.relative_to(store).as_posix()}\n" for p in files))
    for p in [store, *store.rglob("*")]:
        p.chmod(0o755 if p.is_dir() else 0o644)


def archive_store(store, destination, distribution_name=RELEASE):
    # Explicit ordering and fixed metadata retain hardlinks between named assets
    # and digest objects and keep the distribution reproducible across builds.
    with destination.open("wb") as raw, gzip.GzipFile(filename="", fileobj=raw, mode="wb",
            compresslevel=6, mtime=0) as compressed, tarfile.open(fileobj=compressed,
            mode="w", format=tarfile.GNU_FORMAT) as tar:
        for path in [store, *sorted(store.rglob("*"))]:
            name = (Path(distribution_name) / path.relative_to(store)).as_posix()
            member = tar.gettarinfo(str(path), arcname=name)
            member.uid = member.gid = member.mtime = 0
            member.uname = member.gname = ""
            member.mode = 0o755 if member.isdir() else 0o644
            if member.isfile():
                with path.open("rb") as stream:
                    tar.addfile(member, stream)
            else:
                tar.addfile(member)


def unpack(archive, destination):
    with tarfile.open(archive) as tar:
        known = set()
        for member in tar:
            path = PurePosixPath(member.name)
            check(path.parts and path.parts[0] == RELEASE and ".." not in path.parts
                  and member.name not in known, f"unsafe distribution member {member.name}")
            check(member.isfile() or member.isdir() or member.islnk() and member.linkname in known,
                  f"unexpected distribution entry type {member.name}")
            known.add(member.name)
        tar.extractall(destination, filter="data")
    return destination / RELEASE


def verify_assets(store):
    inventory = {}
    for line in (store / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        check(name not in inventory and sha(store / name) == digest, f"invalid SHA-256 for {name}")
        inventory[name] = digest
    expected = {p.relative_to(store).as_posix() for p in store.rglob("*") if p.is_file()}
    check(set(inventory) == expected - {"SHA256SUMS"}, "incomplete archive inventory")
    rows = document(store / INDEX)["packages"]
    check(sorted(row["name"] for row in rows) == sorted(PACKAGES), "incorrect package roster")
    for row in rows:
        name, version = row["name"], row["version"]
        for field in ("source", "notices"):
            asset = store / row[field]
            b2 = hashlib.blake2b(asset.read_bytes(), digest_size=32).hexdigest()
            check(b2 == row[field + "Blake2b256"] and sha(asset) == row[field + "Sha256"],
                  f"bad {field} identity for {name}")
            check(sha(store / "objects" / b2) == sha(asset), f"inconsistent object alias for {name}")
        with zipfile.ZipFile(store / row["source"]) as source:
            check(source.testzip() is None, f"ZIP CRC failure for {name}")
            pkg = json.loads(source.read("package.json"))
            check(pkg["name"] == name and pkg["version"] == version and pkg["license"] == row["license"]
                  and pkg.get("dependencies", []) == row["dependencies"], f"archive metadata mismatch for {name}")
        check(document((store / row["source"]).parent / "release.json") == row, f"release manifest mismatch for {name}")
        components = document(store / row["notices"])["components"]
        summary = [{"id": x["id"], "spdx": x["spdx"]} for x in components]
        check(summary == row["noticeComponents"], f"incorrect component licenses for {name}")
        for component in components:
            for license_file in component["licenseFiles"]:
                check(hashlib.sha256(license_file["text"].encode()).hexdigest() == license_file["sha256"],
                      f"corrupt original license for {name}")
    matrix=document(store/"qualified-packages.json")
    check(matrix["supplementalArtifacts"]==document(store/INDEX)["supplementalArtifacts"], "supplemental identity mismatch")
    for a in matrix["supplementalArtifacts"]:
        check(sha(store/a["archive"])==a["sha256"], "supplemental archive differs from its qualified bytes")
    return rows


def compile_packages(rows, store, work, compiler):
    # Use each package's resolved dependency closure, in native clythp lock order.
    modules=work/"compiled"
    modules.mkdir()
    done=set()
    rows_by_key={r["name"]+"@"+r["version"]:r for r in rows}
    for key, row in rows_by_key.items():
        installation=work/"airgap"/key/"current"
        for line in (store/row["portableLock"]).read_text().splitlines()[1:]:
            ref = line.split("\t")[0]
            name = rows_by_key[ref]["name"]
            if ref not in done:
                subset=(store/rows_by_key[ref]["portableLock"]).read_text().splitlines()[1:-1]
                flags = []
                for dependency in subset:
                    dependency_key = dependency.split("\t")[0]
                    dependency_name = rows_by_key[dependency_key]["name"]
                    module_path = modules / (dependency_key + ".cmod")
                    flags.extend(("--module", f"{dependency_name}={module_path}"))
                if name in APPLICATIONS:
                    run([compiler,"build",installation/ref,*flags,"-o",modules/ref],cwd=work)
                else:
                    run([compiler,"build-module",installation/ref,"--name",name,*flags,"-o",modules/(ref+".cmod")],cwd=work)
                done.add(ref)
    check(done==set(rows_by_key), "some package compilation units were skipped")


def verify_installations(store, work, cli, compiler):
    rows = verify_assets(store)
    home = work / "airgap-home"
    home.mkdir()
    env = dict(HOME=str(home), PATH=str(home / "empty-path"), LC_ALL="C")
    index = store / INDEX
    for row in rows:
        key = row["name"] + "@" + row["version"]
        lock = store / "locks" / (key + ".lock")
        located = work / "located.lock"
        run([cli, "--registry", index, "lock", key, "-o", located], env=env)
        portable_rows = lock.read_text().splitlines()[1:]
        json_rows = located.read_text().splitlines()
        check(json_rows[0] == "clythp-lock-v3" and ["\t".join(line.split("\t")[:4]) for line in json_rows[1:]]
              == portable_rows, f"JSON release and portable lock disagree for {key}")
        dest = work / "airgap" / key
        run([cli, "--offline", "--registry", store, "sync", lock, "--dest", dest], env=env)
        current = dest / "current"
        check((current / "lock").read_bytes() == lock.read_bytes(), f"installed lock differs for {key}")
        # Compare installed objects and every source member against the independent release assets.
        installed = current / key
        check(sha(installed / "sources.zip") == row["sourceSha256"] and
              sha(installed / "sources.txt.licenses.json") == row["noticesSha256"], f"installed objects differ for {key}")
        with zipfile.ZipFile(store / row["source"]) as bundle:
            for item in bundle.namelist():
                check((installed / item).read_bytes() == bundle.read(item), f"installed member differs: {key}/{item}")
    compile_packages(rows,store,work,compiler)
    web = next(row for row in rows if row["name"] == "web")
    key = "web@" + web["version"]
    installed = work / "airgap" / key / "current"
    dep, = web["dependencies"]
    h2mod = work / "h2wire.cmod"
    run([compiler, "build-module", installed / dep, "--name", "h2wire", "-o", h2mod], cwd=work)
    run([compiler, "build-module", installed / key, "--name", "web", "--module", "h2wire=" + str(h2mod),
         "-o", work / "web.cmod"], cwd=work)
    check("h2o" in {c["id"] for c in document(work / "web.cmod.licenses.json")["components"]},
          "missing H2O notice in compiled dependent module")
    # Verify the documented standalone source ZIP workflow without invoking clythp.
    digest = next(row for row in rows if row["name"] == "digest")
    manual = work / "manual-digest"
    manual.mkdir()
    with zipfile.ZipFile(store / digest["source"]) as bundle:
        for member in bundle.namelist():
            target = manual / member
            check(target.resolve().is_relative_to(manual), f"unsafe ZIP member in manual package {member}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bundle.read(member))
    shutil.copyfile(store / digest["notices"], manual / "sources.txt.licenses.json")
    run([compiler, "build-module", manual, "--name", "digest", "-o", work / "digest.cmod"], cwd=work)
    check("monocypher-blake2b" in {c["id"] for c in document(work / "digest.cmod.licenses.json")["components"]},
          "manual source build lost its upstream notice")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", required=True, type=Path, help="qualified clythp executable")
    parser.add_argument("--compiler", type=Path, default=ROOT / "dist/clythc")
    parser.add_argument("--service-tools", type=Path, help="exact revision 4 independently qualified service companion")
    parser.add_argument("--previous-mirror", type=Path, default=PRIOR_SOURCE_MIRROR, help="sealed revision 4 mirror when --service-tools is omitted")
    parser.add_argument("--previous-tls", type=Path, default=PREVIOUS_TLS_PREVIEW, help="immutable TLS 0.3 archive retained beside 0.4")
    parser.add_argument("--tls-preview", type=Path, default=TLS_PREVIEW, help="sealed native TLS research archive")
    parser.add_argument("--renderer", type=Path, default=RENDERER, help="qualified optional presenter archive and compilation-source bundle")
    parser.add_argument("--out", type=Path, required=True, help="output tar.gz path")
    parser.add_argument("--store-dir", type=Path, help="also install the verified archive tree into this new directory")
    parser.add_argument("--receipt", type=Path, help="write checks and digests to this JSON file")
    args = parser.parse_args()
    cli, compiler, out = args.cli.resolve(), args.compiler.resolve(), args.out.resolve()
    if args.store_dir and args.store_dir.exists():
        parser.error("--store-dir must select a new directory")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        work = Path(temp)
        store, archive = work / "build-store", work / "candidate.tar.gz"
        service = service_companion(work, args.service_tools, args.previous_mirror)
        collect(store, work, cli, args.renderer.resolve(strict=True), args.tls_preview.resolve(strict=True),
                args.previous_tls.resolve(strict=True), service)
        archive_store(store, archive)
        verified = unpack(archive, work / "relocated")
        rows = verify_installations(verified, work, cli, compiler)
        digest = sha(archive)
        if out.exists() and sha(out) != digest:
            raise ValueError(f"refusing to replace different archive {out}")
        if args.store_dir:
            destination = args.store_dir.resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            # Extract in the destination filesystem so hardlinks are preserved.
            with tempfile.TemporaryDirectory(dir=destination.parent) as td:
                unpack(archive, Path(td)).rename(destination)
        if not out.exists():
            archive.rename(out)
        out.with_name(out.name + ".sha256").write_text(digest + "  " + out.name + "\n")
        if args.receipt:
            args.receipt.parent.mkdir(parents=True, exist_ok=True)
            write_json(args.receipt, dict(schemaVersion=1, archiveSha256=digest, cliSha256=sha(cli),
                       coreSha256=sha(cli.parents[1] / "libexec/clythp-core"), compilerSha256=sha(compiler),
                       indexSha256=sha(verified / INDEX), releaseCount=len(rows),
                       packages=[row["name"] + "@" + row["version"] for row in rows],
                       checks=["all archive member SHA-256 and object BLAKE2b-256 digests",
                               "every package's archived and installed source bytes and original license text",
                               "component IDs and SPDX list derived from checksummed notice bundles",
                               "every JSON index closure compared with its relocatable portable lock",
                               "fresh offline sync for every independent release using extracted mirror",
                               "every installed source module or application compiled using its declared resolved closure",
                               "offline h2wire and web module build including upstream attribution",
                               "standalone digest ZIP module build and upstream attribution without clythp"]))
        print(f"{digest}  {out}")


if __name__ == "__main__":
    main()
