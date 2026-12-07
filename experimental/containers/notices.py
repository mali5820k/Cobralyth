# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build a deterministic, stand-alone notice bundle from verified upstream files."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_verified(entry):
    content = (ROOT / entry["path"]).read_bytes()
    if hashlib.sha256(content).hexdigest() != entry["sha256"]:
        raise ValueError("upstream file digest mismatch: " + entry["path"])
    if "text" in entry and entry["text"].encode() != content:
        raise ValueError("embedded license differs from original: " + entry["path"])
    return content


def bundle(ids):
    registry = json.loads((ROOT / "ExternalLicenses.json").read_text())
    entries = []
    for record in registry["components"]:
        if record["id"] not in ids:
            continue
        for item in record["vendoredFiles"]:
            read_verified(item)
        texts = [dict(path=n["path"], sha256=n["sha256"], text=read_verified(n).decode())
                 for n in record["licenseFiles"] + record.get("additionalNotices", [])]
        # Preserve differing copyright years and notices in individual source headers.
        headers = {}
        for item in record["vendoredFiles"]:
            if item["path"].endswith((".c", ".h")):
                text = read_verified(item).decode()
                lead = text.split("*/", 1)[0].lower()
                if text.startswith("/*") and ("permission is hereby granted" in lead or
                                                "redistribution and use" in lead):
                    notice = text.split("*/")[0] + "*/"
                    headers.setdefault(notice, []).append(item["path"])
        if record["id"] == "cc":
            text = (ROOT / "third-party/cc/cc.h").read_text()
            start = text.index("License (MIT):")
            headers[text[start:text.index("*/", start)].strip()] = ["third-party/cc/cc.h"]
        entries.append(dict(id=record["id"], upstream=record["upstream"], revision=record["revision"],
                            spdx=record["spdx"], credits=record["credits"], notices=texts,
                            headerNotices=[dict(paths=p, text=t) for t,p in headers.items()]))
    if ids != {e["id"] for e in entries}:
        raise ValueError("unknown component selection")
    return dict(schemaVersion=1, scope="Attribution for the selected upstream build inputs. Link-time elimination may retain a subset.",
                sourceRegistrySha256=hashlib.sha256((ROOT / "ExternalLicenses.json").read_bytes()).hexdigest(),
                components=entries)


if __name__ == "__main__":
    data = json.loads((ROOT / "ExternalLicenses.json").read_text())
    declared = set()
    for record in data["components"]:
        for derivation in record["derivedComponents"]:
            path = ROOT / derivation["path"]
            if not path.is_file():
                raise ValueError(f"missing derived source: {path}")
            declared.add(path)
        for item in record["vendoredFiles"] + record["licenseFiles"] + record.get("additionalNotices", []):
            declared.add(ROOT / item["path"])
    for item in data["originalCompilerWork"]:
        for name in [item["path"], *item.get("evidence", [])]:
            if not (ROOT / name).is_file():
                raise ValueError(f"missing compiler source or evidence: {name}")
        declared.add(ROOT / item["path"])
    for directory in ["third-party/experimental", "experimental/containers/providers",
                      "experimental/containers/compiler"]:
        for file in (ROOT / directory).rglob("*"):
            if file.is_file() and file not in declared:
                raise ValueError(f"unregistered source or notice: {file}")
    bundle({r["id"] for r in data["components"]})
    print("All registered vendor and notice digests verified")
