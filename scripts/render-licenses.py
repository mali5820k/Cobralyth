#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Render and verify this repository's locally recorded original notices with Python 3."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / name).read_bytes())


def seq(value):
    return [value] if isinstance(value, str) else value or []


def digest(data):
    return hashlib.sha256(data).hexdigest()


def render():
    registry = read("ExternalLicenses.json")
    context = registry.get("publication") or read("scripts/publication-provenance.json")
    records = {row["id"]: row for row in registry["components"]}
    external = ["# External licenses", "", context["identity"] + ".", "", context["scope"], "",
                "The source records and SHA-256 digests below identify each original notice. Run `python3 scripts/render-licenses.py --check` to verify this index and its accompanying files.", ""]
    provenance = ["# Implementation provenance", "", context["identity"] + ".", "", context["origin"], ""]
    output = {}
    for row in context["components"]:
        record = records[row["id"]]
        upstream = record.get("pinnedSourceUrl") or record.get("upstream") or ""
        heading = "## " + row["id"]
        provenance.extend([heading, "", row["relationship"] + ".", ""])
        pin = row["sourceIdentity"]
        provenance.extend(["License `" + record["spdx"] + "`. " + " ".join(record["credits"]), "",
                           "Upstream revision: `" + record["revision"] + "`.", ""])
        if pin.get("commit"):
            provenance.extend(["Git commit `" + pin["commit"] + "`.", ""])
        provenance.extend([pin["method"], ""])
        for source in pin["sources"]:
            provenance.append("- `" + source["input"] + "` — SHA-256 `" + source["sha256"] + "`.")
        if pin["sources"]:
            provenance.append("")
        if pin.get("evidence"):
            provenance.extend(["[Revision or distribution evidence](" + pin["evidence"] + ")", ""])
        details = seq(row.get("sections")) or seq(record.get("implementationSections"))
        for detail in details:
            provenance.extend(["- " + detail.rstrip(".") + "."])
        if details:
            provenance.append("")
        local = row.get("sourceFiles", [])
        if local:
            provenance.extend(["Files include " + ", ".join("`" + f + "`" for f in local) + ".", ""])
        external.extend([heading, "", "**" + record["spdx"] + "**. " + " ".join(record.get("credits", [])), ""])
        if record.get("revision"):
            external.extend(["Revision `" + record["revision"] + "`.", ""])
        if upstream.startswith("https://"):
            external.extend(["[Upstream source](" + upstream + ")", ""])
            provenance.extend(["[Upstream source](" + upstream + ")", ""])
        for i, notice in enumerate(record.get("licenseFiles", []), 1):
            text = notice["text"].encode()
            if digest(text) != notice["sha256"]:
                raise ValueError("Original license digest mismatch: " + row["id"] + "/" + notice["path"])
            name = "third-party-notices/" + row["id"] + "/" + str(i) + "-" + Path(notice["path"]).name
            output[name] = text
            external.append("- [" + Path(notice["path"]).name + "](" + name + "), SHA-256 `" + notice["sha256"] + "`.")
        for i, header in enumerate(record.get("sourceHeaderNotices", []), 1):
            if not isinstance(header,dict) or not header.get("text"): continue
            name = "third-party-notices/" + row["id"] + "/source-header-" + str(i) + ".txt"
            output[name] = header["text"].encode()
            external.append("- [Source notice " + str(i) + "](" + name + ") for " + ", ".join("`"+p+"`" for p in header.get("paths", [])) + ".")
        external.append("")
    for section in context.get("notes", []):
        provenance.extend(["## " + section["title"], "", section["text"], ""])
    if not context["components"]:
        external.extend(["The recorded scope contains original project materials. The declared index entries and links carry no bundled upstream implementation.", ""])
    external.extend(["See [implementation provenance](UPSTREAM_PROVENANCE.md) for the scope of these terms.", ""])
    provenance.extend(["See [the license index](ExternalLicenses.md) for copyright holders, exact license texts and source references.", ""])
    output["ExternalLicenses.md"] = "\n".join(external).encode()
    output["UPSTREAM_PROVENANCE.md"] = "\n".join(provenance).encode()
    return output


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check",action="store_true")
    check = args.parse_args().check
    expected = render()
    extras = {p.relative_to(ROOT).as_posix() for p in (ROOT/"third-party-notices").rglob("*") if p.is_file()} - set(expected)
    if extras:
        raise SystemExit("Unexpected generated notice files: " + ", ".join(sorted(extras)))
    errors=[]
    for rel, content in sorted(expected.items()):
        p=ROOT/rel
        if check:
            if not p.is_file() or p.read_bytes()!=content: errors.append(rel)
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(content)
    if errors:
        raise SystemExit("License outputs need regeneration: " + ", ".join(errors))
    print(f"Verified {len(expected)} license outputs." if check else f"Generated {len(expected)} license outputs.")


if __name__ == "__main__":
    main()
