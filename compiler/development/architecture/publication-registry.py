#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Combine published and candidate release files; publication itself is manual."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def version_key(row):
    return row["name"], tuple(int(n) for n in row["version"].split("."))


def refresh_catalog(readme, rows, companions):
    """Keep the rendered registry table and install example in sync with the verified tags."""
    text = readme.read_text()
    before, tail = text.split("## Source releases", 1)
    _, after = tail.split("## Register and maintain releases", 1)
    before = before.replace("V1.0.0 SDK with packaging revision 6 or later", "V1.1.0 SDK")
    for row in rows:
        if row["name"] == "web":
            before = before.replace(f"lock web@{row['version']} ", "lock web ")
    before += ("The rev2 client selects only the newest published version of every dependency. "
               "If an exact pin, version range or SDK requirement excludes it, resolution stops before download. "
               "Regenerate outdated locks with `clythp lock NAME -o clyth.lock`. "
               "Installed releases can still be verified and rebuilt offline.\n\n")
    newest = {row["name"]: row for row in sorted(rows, key=version_key)}
    names = {row["name"] for row in rows}
    lines = [
        "## Source releases", "",
        f"The registry contains {len(rows)} source releases for {len(names)} package IDs. "
        "Earlier locks retain their original digests. Each qualification applies to the listed scope. "
        "The native TLS profiles remain experimental. The SDK retains its established HTTPS provider.", "",
        "| Package and lock | Repository | Qualification | Scope |", "|---|---|---|---|",
    ]
    for row in newest.values():
        key = row["name"] + "@" + row["version"]
        scope = row["scope"].replace("|", r"\|").replace("\n", " ")
        lines.append(f"| [`{key}`]({row['portableLock']}) | [{row['repositoryName']}]({row['repository']}) "
                     f"| {row['status']} | {scope} |")
    lines.extend(["", "## Native companion downloads", "",
                  "Download the matching release asset separately. Verify its SHA-256 against "
                  "[the registry index](clyth-repo-store.json) before installation. "
                  "The package manager resolves source packages through their locks.", "",
                  "| Repository | Version | Target | Release asset |", "|---|---|---|---|"])
    for row in companions:
        asset = row["archive"]
        lines.append(f"| `{row['repositoryName']}` | {row['version']} | {row['target']} "
                     f"| [{asset.rsplit('/', 1)[-1]}]({asset}) |")
    readme.write_text(before + "\n".join(lines) + "\n\n## Register and maintain releases" + after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", type=Path, required=True,
                        help="workspace containing the original registry and tagged assets")
    parser.add_argument("--registry-name", default="clythp-public-registry")
    parser.add_argument("--repo", type=Path, action="append", default=[],
                        help="candidate repository containing artifacts/vTAG/release.json; repeatable")
    parser.add_argument("--supplement", type=Path, action="append", default=[],
                        help="registry supplemental-asset row beside its named binary or source archive")
    parser.add_argument("--companion", nargs=4, action="append", default=[],
                        metavar=("ARCHIVE", "ID", "TARGET", "SCOPE"),
                        help="extra named asset shipped alongside a source package")
    parser.add_argument("--sdk", type=Path, required=True, help="installed candidate prefix")
    parser.add_argument("--out", type=Path, required=True, help="fresh parent for staged registry, offline mirror and receipt")
    args = parser.parse_args()
    previous = args.published.resolve() / args.registry_name
    old = json.loads((previous / "clyth-repo-store.json").read_bytes())
    check = previous / "tools/verify-registry.py"
    rows, assets = {}, {}

    def add(row, directory, existing):
        row = dict(row)
        row.setdefault("repositoryName", row["repository"].rsplit("/", 1)[-1])
        if row["name"] == "stdlib":
            row.setdefault("scope", "Versioned target standard library for the Linux x86-64 rev2 SDK.")
            row.setdefault("status", "stable")
        key = row["name"], row["version"]
        if key in rows:
            if row == rows[key] and existing:
                return
            raise ValueError(f"attempt to replace existing release {key}")
        if directory.name != "v" + key[1] or directory.parent.parent.name != row["repositoryName"]:
            raise ValueError(f"release stored under wrong tag or repository: {directory}")
        rows[key] = dict(row)
        assets[row["repositoryName"], directory.name] = directory

    for row in old["packages"]:
        add(row, args.published.resolve() / row["repositoryName"] / "artifacts" / ("v" + row["version"]), True)
    for repo in args.repo:
        for path in sorted(repo.resolve().glob("artifacts/v*/release.json")):
            row = json.loads(path.read_bytes())
            if "archive" in row and "id" in row:
                args.supplement.append(path)
            else:
                add(row, path.parent, False)
    extra = []
    for row in old["supplementalArtifacts"]:
        tag = "v" + row["version"]
        assets[row["repositoryName"], tag] = args.published.resolve() / row["repositoryName"] / "artifacts" / tag
        extra.append(row)
    for spec in args.supplement:
        row = json.loads(spec.read_bytes())
        key = row["id"], row["version"]
        if any(key == (r["id"], r["version"]) for r in extra):
            raise ValueError(f"duplicate supplemental artifact {key}")
        tag = "v" + row["version"]
        if spec.parent.name != tag or spec.resolve().parents[2].name != row["repositoryName"]:
            raise ValueError(f"metadata stored under wrong tag or repository: {spec}")
        assets[row["repositoryName"], tag] = spec.resolve().parent
        extra.append(row)
    for filename, identifier, target, scope in args.companion:
        path = Path(filename).resolve(strict=True)
        parent = json.loads((path.parent / "release.json").read_bytes())
        parent.setdefault("repositoryName", parent["repository"].rsplit("/", 1)[-1])
        tag = "v" + parent["version"]
        if assets.get((parent["repositoryName"], tag)) != path.parent:
            raise ValueError("companion must belong to a registered source package")
        if any((identifier, parent["version"]) == (r["id"], r["version"]) for r in extra):
            raise ValueError("duplicate companion identity: " + identifier)
        data = path.read_bytes()
        extra.append(dict(id=identifier, version=parent["version"], target=target, scope=scope,
                          repository=parent["repository"], repositoryName=parent["repositoryName"],
                          compiler="1.1.0", status=parent.get("status", "stable"),
                          archive=parent["repository"]+"/releases/download/"+tag+"/"+path.name,
                          archiveContainsSources=target=="source", installMethod="manual tar extraction",
                          sha256=hashlib.sha256(data).hexdigest(),
                          blake2b256=hashlib.blake2b(data, digest_size=32).hexdigest()))

    output = args.out.resolve()
    if output.exists():
        parser.error("select a fresh output directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        temp = Path(tmp)
        stage = temp / "publish"
        stage.mkdir()
        reg = stage / args.registry_name
        shutil.copytree(previous, reg, ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
        mirror = stage / "offline-registry"
        entries = [([row], assets[row["repositoryName"], "v" + row["version"]]) for row in rows.values()]
        runpy.run_path(str(HERE / "stage-registry.py"))["assemble"](entries, mirror, args.sdk.resolve() / "bin/clythp")
        for key, row in rows.items():
            identity = "@".join(key)
            relative = Path("locks") / (identity + ".lock")
            lock = (mirror / relative).read_bytes()
            if "lockSha256" in row and row["lockSha256"] != hashlib.sha256(lock).hexdigest():
                raise ValueError(f"historical lock changed: {identity}")
            row.update(portableLock=relative.as_posix(), lockSha256=hashlib.sha256(lock).hexdigest())
            (reg / relative).write_bytes(lock)
            write_json(reg / "release-metadata" / key[0] / (key[1]+".json"), row)
        old.update(packages=sorted(rows.values(), key=version_key), supplementalArtifacts=extra)
        write_json(reg / "clyth-repo-store.json", old)
        refresh_catalog(reg / "README.md", old["packages"], extra)
        sdk = json.loads((args.sdk / "share/clyth/v1.1.0.json").read_bytes())
        qualification = json.loads((previous / "qualified-packages.json").read_bytes())
        qualification.update(packages=old["packages"], supplementalArtifacts=extra,
                             productionSdk=sdk["sdk"], compilerSha256=sdk["frontendSha256"],
                             securityBoundary="Native TLS is experimental. SDK HTTPS defaults to the established OpenSSL provider.")
        qualification.pop("packagingRevision", None)
        write_json(reg / "qualified-packages.json", qualification)
        # Reuse the independent original verifier. This view exists only during
        # checking so neither the remote index nor the mirror embeds host paths.
        # A repository can have old tags in the published tree and a newer tag
        # in staging. Verify all tag checksums, and compare the latest package
        # ZIP to the actual maintained source checked out for that repository.
        workspace = temp / "repositories"
        checkouts = {name: directory.parents[1] for (name, _), directory in assets.items()}
        for repo in args.repo:
            checkout = repo.resolve()
            checkouts[checkout.name] = checkout
        for name, checkout in checkouts.items():
            view = workspace / name
            (view / "artifacts").mkdir(parents=True)
            for source in checkout.iterdir():
                if source.name not in ("artifacts", ".git"):
                    (view / source.name).symlink_to(source, target_is_directory=source.is_dir())
        for (name, tag), directory in assets.items():
            (workspace / name / "artifacts" / tag).symlink_to(directory, target_is_directory=True)
        subprocess.run(["python3", "-B", check, "--registry", reg, "--workspace", workspace,
                        "--receipt", stage / "registry-verification.json"], check=True)
        # Retain every historical tag and lock in the publication repository.
        # The installation mirror carries only the latest complete graph.
        latest = {row["name"]: row for row in old["packages"]}
        identifiers = {row["name"] + "@" + row["version"] for row in latest.values()}
        for row in latest.values():
            if not set(row["dependencies"]) <= identifiers:
                raise ValueError("outdated dependency in " + row["name"])
        keep = {row[field] for row in latest.values() for field in ("sourceBlake2b256", "noticesBlake2b256")}
        for blob in (mirror / "objects").iterdir():
            if blob.name not in keep:
                blob.unlink()
        for lock in (mirror / "locks").glob("*.lock"):
            if lock.stem not in identifiers:
                lock.unlink()
        index = mirror / "index"
        index.write_text("clythp-index-v1\n" + "".join(
            line for line in index.read_text().splitlines(keepends=True)[1:] if line.split("\t")[0] in identifiers))
        local = mirror / "clyth-repo-store.json"
        data = json.loads(local.read_bytes())
        data["packages"] = [row for row in data["packages"] if row["version"] == latest[row["name"]]["version"]]
        write_json(local, data)
        stage.rename(output)


if __name__ == "__main__":
    main()
