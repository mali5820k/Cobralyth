#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Regenerate the package notice index and check its referenced sources."""
import argparse
from pathlib import Path
import re
import json
import hashlib

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--check", action="store_true")
args = parser.parse_args()
data = json.loads((root/"ExternalLicenses.json").read_bytes())
components = data["components"]
origins = re.findall(r"\(provenance/([^/]+)/UPSTREAM_PROVENANCE.md\)", (root/"UPSTREAM_PROVENANCE.md").read_text())
if not origins or set(origins) != {p.name for p in (root/"provenance").iterdir() if p.is_dir()}:
    raise SystemExit("Review the component provenance links")
parts = ["# External licenses\n\nOriginal notices, revisions, source locations and license texts are preserved for each component.\n\n"]
for name in origins:
    ref = "provenance/"+name+"/ExternalLicenses.md"
    if not (root/ref).is_file():
        raise SystemExit(ref)
    parts.append(f"- [{name}]({ref})\n")
parts.append("\n")
for item in [data["projectLicense"], *components]:
    if item is not data["projectLicense"]:
        parts.append("## "+item["id"]+"\n\n"+item["spdx"]+"\n\n")
    for notice in item["licenseFiles"]:
        text = notice["text"]
        if hashlib.sha256(text.encode()).hexdigest()!=notice["sha256"]:
            raise SystemExit("Changed notice for "+item["id"])
        if item is data["projectLicense"]:
            if (root/"LICENSE").read_bytes()!=text.encode():
                raise SystemExit("Project license differs")
        else:
            parts.append("~~~text\n"+text+"\n~~~\n\n")
target = root/"ExternalLicenses.md"
rendered = "".join(parts).encode()
if args.check:
    if target.read_bytes()!=rendered:
        raise SystemExit("Run scripts/render-licenses.py to update the index")
    print(root.name, len(components), "external records checked")
else:
    target.write_bytes(rendered)
