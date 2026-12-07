#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Download and verify the source and packaging inputs for each shipped display library."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
from urllib.parse import quote, urljoin
from urllib.request import urlopen

from assemble import seal, sha

HERE = Path(__file__).resolve().parent

def retrieve(entry):
    path, url, algorithm, expected = entry
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".partial")
        with urlopen(url, timeout=90) as response, partial.open("wb") as target:
            shutil.copyfileobj(response, target)
        with partial.open("rb") as src:
            if hashlib.file_digest(src, algorithm).hexdigest() != expected:
                raise ValueError(f"download checksum mismatch for {url}")
        partial.replace(path)
    with path.open("rb") as src:
        if hashlib.file_digest(src, algorithm).hexdigest() != expected:
            raise ValueError(f"cached checksum mismatch: {path}")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--renderer-sources", type=Path, required=True)
    args = parser.parse_args()
    if sha(args.renderer_sources) != "709723bb13bb384d1623a1fd0a18e9d5dfd042a363ce566625dce1d48c75a771":
        parser.error("presenter source and font bundle differs from the qualified SDK")
    inputs = json.loads((HERE / "inputs.json").read_bytes())
    sources = json.loads((HERE / "sources.json").read_bytes())
    files = {"graphics.notices.zip": args.renderer_sources}
    requests = []
    for name, row in inputs.items():
        recipe = row["alpineRecipe"]
        items = [("APKBUILD", recipe, "sha256", sources[name]["recipeSha256"]),
                 (row["sourceArchive"], row["sourceUrl"], "sha512", row["sourceSha512"])]
        for filename, digest in sources[name]["extras"].items():
            items.append((filename, urljoin(recipe, quote(filename)), "sha512", digest))
        for filename, url, algorithm, digest in items:
            relative = f"origin/{name}/{filename}"
            path = args.cache / relative
            requests.append((path, url, algorithm, digest))
            files[relative] = path
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(retrieve, requests))
    for path in HERE.iterdir():
        if path.is_file():
            files["recipes/" + path.name] = path
    seal(files, args.archive)
    print(f"Sealed {len(requests)} verified inputs in {args.archive}")

if __name__ == "__main__":
    main()
