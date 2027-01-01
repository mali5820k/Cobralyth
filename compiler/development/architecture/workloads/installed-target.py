#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check the FHS install's default approvals, explicit target selection and debug launcher."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess


def check(prefix, work):
    work.mkdir(parents=True)
    cc = prefix / "bin/clythc"
    sdk = cc.resolve().parents[1]
    target = (sdk / "target-library.json").resolve()
    digest = lambda p: sha256(p.read_bytes()).hexdigest()
    if json.loads((sdk / "target-approvals.json").read_bytes()) != [digest(target)]:
        raise ValueError("private test targets leaked into the installation or the default pin is missing")
    env = dict(os.environ, XDG_DATA_HOME=str(work / "user"), XDG_CACHE_HOME=str(work / "cache"))
    def run(*cmd, fail=False):
        p = subprocess.run(cmd, env=env, cwd=work, capture_output=True, text=True)
        if (p.returncode != 0) != fail:
            raise ValueError((cmd, p.returncode, p.stdout, p.stderr))
        return p
    proj = work / "project with spaces"
    run(cc, "new", proj)
    config = json.loads((proj / "project.json").read_bytes())
    default_semantics = config["Build"]["ModuleSemantics"]
    if default_semantics != "copy-by-default":
        raise ValueError(f"expected a copy-by-default project, got {default_semantics!r}")
    out = work / "hello"
    run(cc, "build", proj, "-o", out)
    message = run(out).stdout
    assert message == "Hello, world!\n", message
    before = json.loads(out.with_suffix(".target.json").read_bytes())
    assert before["manifestSha256"] == digest(target)
    alt = work / "alternate"
    shutil.copytree(target.parent, alt)
    mf = alt / "manifest.json"
    data = json.loads(mf.read_bytes())
    data["implementation"] = "independently-installed-records"
    mf.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")
    alternate_pin = digest(mf)
    refuse = run(cc, "build", proj, "--target-library", mf, "-o", out, fail=True)
    assert "not approved" in refuse.stderr
    run(cc, "install-stdlib", mf, alternate_pin)
    config["Build"]["StandardLibrary"] = alternate_pin
    (proj / "project.json").write_text(json.dumps(config, sort_keys=True, indent=2) + "\n")
    run(cc, "build", proj, "-o", out)
    assert run(out).stdout == message
    chosen = json.loads(out.with_suffix(".target.json").read_bytes())
    assert chosen["manifestSha256"] == alternate_pin and chosen["moduleCompatibility"] == before["moduleCompatibility"]
    assert digest(sdk / "libexec/frontend") == chosen["compiler"] == before["compiler"]
    print("Installed default, copy-by-default generator, explicit alternate, approval boundary and compatible module identity passed.")
    (work / "receipt.json").write_text(json.dumps({"defaultTarget": before, "alternateTarget": chosen,
        "generatedModuleSemantics": default_semantics, "output": message}, indent=2) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("prefix", type=Path)
    p.add_argument("work", type=Path)
    args = p.parse_args()
    check(args.prefix.resolve(), args.work.resolve())
