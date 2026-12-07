# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Collect notices for the compiler-selected library, static libc and explicit native link inputs."""
import hashlib
import json
from pathlib import Path
import sys


def digest(data):
    return hashlib.sha256(data).hexdigest()


STANDARD_COMPONENTS = {"cc", "stc", "rapidhash", "mimalloc", "stringzilla",
                       "tables-boost-unordered", "tables-unordered-dense", "tables-wyhash-lineage", "clyth", "zig", "musl"}


def stage(root, prefix, zig):
    registry = json.loads((root / "ExternalLicenses.json").read_bytes())
    components = []
    for component in [registry["projectLicense"], *registry["components"]]:
        if component["id"] not in STANDARD_COMPONENTS:
            continue
        notices = component["licenseFiles"]
        for notice in notices:
            if digest(notice["text"].encode()) != notice["sha256"]:
                raise ValueError(f"invalid embedded notice for {component['id']}")
        if component["id"] == "clyth" and notices[0]["text"].encode() != (root/"LICENSE").read_bytes():
            raise ValueError("project notice differs from root LICENSE")
        if "sdkMember" in component and digest((zig.parent/component["sdkMember"]).read_bytes()) != notices[0]["sha256"]:
            raise ValueError(f"SDK source notice mismatch for {component['id']}")
        record={key:component[key] for key in
                           ("id","upstream","revision","spdx","credits","licenseFiles","sourceHeaderNotices")}
        for key in ("pinnedSourceUrl","implementationSections","publicConsumers"):
            if key in component:
                record[key]=component[key]
        components.append(record)
    if {c["id"] for c in components} != STANDARD_COMPONENTS:
        raise ValueError("incomplete production standard library attribution")
    out=dict(schemaVersion=1,policy="Conservative coverage of linked SDK inputs",components=components)
    (prefix/"ExternalLicenses.json").write_text(json.dumps(out,sort_keys=True,ensure_ascii=False,indent=2)+"\n")


def accompany(base, target, inputs):
    # Key the entire notice record: two revisions or differing original notices
    # from a bound module must both survive the merge.
    unique={}
    for path in [base,*inputs]:
        doc=json.loads(path.read_bytes())
        if doc.get("schemaVersion")!=1 or not isinstance(doc.get("components"),list):
            raise ValueError(f"invalid external notice bundle: {path}")
        for record in doc["components"]:
            unique[json.dumps(record,sort_keys=True,ensure_ascii=False)]=record
    out=dict(schemaVersion=1,policy="Conservative coverage of linked SDK inputs",components=[unique[k] for k in sorted(unique)])
    target.write_text(json.dumps(out,sort_keys=True,ensure_ascii=False,indent=2)+"\n")


if __name__=="__main__":
    base,target,*inputs=map(Path,sys.argv[1:])
    accompany(base,target,inputs)
