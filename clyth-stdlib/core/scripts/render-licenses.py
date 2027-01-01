#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Render local notices and file-level provenance from ExternalLicenses.json."""
import argparse
import hashlib
import json
from pathlib import Path


def documents(root):
    data = json.loads((root / "ExternalLicenses.json").read_bytes())
    files = ["# External licenses", "", "The source distribution includes the following original notices.", ""]
    provenance = ["# Implementation provenance", "",
                  "The target library consists of native Clyth source modules. The compiler supplies the primitive operations used by those modules. See the README for the runtime link boundary.", ""]
    for row in [data["projectLicense"], *data["components"]]:
        name = row["id"]
        files.extend([f"## {name}", "", f"License expression `{row['spdx']}`.", ""])
        provenance.extend([f"## {name}", "", f"Project {row['upstream']}", "",
                           f"Revision `{row['revision']}`. License `{row['spdx']}`.", ""])
        if "pinnedSourceUrl" in row:
            provenance.extend([row["pinnedSourceUrl"], ""])
        for credit in row["credits"]:
            files.extend([credit, ""])
            provenance.extend([credit, ""])
        local = data["implementationProvenance"].get(name, {})
        paths = local.get("licensePaths", [f["path"] for f in row["licenseFiles"]])
        for path, license in zip(paths, row["licenseFiles"], strict=True):
            payload = (root / path).read_bytes()
            if payload != license["text"].encode() or hashlib.sha256(payload).hexdigest() != license["sha256"]:
                raise ValueError(f"local notice differs from canonical text for {name}: {path}")
            files.append(f"- [{path}]({path})")
        files.append("")
        for header in row.get("sourceHeaderNotices", []):
            if isinstance(header, str):
                files.extend([header, ""])
            elif header.get("text"):
                files.extend(["Original source header for " + ", ".join(header.get("paths", [])) + ".", "",
                              "```text", header["text"].rstrip(), "```", ""])
        for derived in local.get("derivedComponents", []):
            provenance.append(f"- [{derived['path']}]({derived['path']}) — {derived['scope']}")
        for section in local.get("implementationSections", []):
            names = ", ".join(f"`{name}`" for name in section["clythSymbols"])
            provenance.append(f"- {names} — {section['scope']} [Pinned source]({section['source']})")
        if "scope" in row:
            provenance.append(row["scope"])
        provenance.append("")
    return {"ExternalLicenses.md": "\n".join(files).rstrip() + "\n",
            "UPSTREAM_PROVENANCE.md": "\n".join(provenance).rstrip() + "\n"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    for name, text in documents(root).items():
        path = root / name
        if args.check:
            if not path.exists() or path.read_bytes() != text.encode():
                parser.error(f"regenerate {name} with scripts/render-licenses.py")
        else:
            path.write_bytes(text.encode())


if __name__ == "__main__":
    main()
