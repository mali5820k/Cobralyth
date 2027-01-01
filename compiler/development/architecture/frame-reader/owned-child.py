#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check access to an owned grandchild and observe actual generated destructor/free calls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
BINDINGS = (("Frame", "alias", "owner"), ("Packet", "child", "alias.packet"),
            ("Vector<int32>", "cells", "child.points"))
PLACEMENTS = {
    "factory": "Frame owner = make();",
    "local": "Frame owner = new Frame(new Packet([11,13]));",
    "transferred": "Vector<Frame> owners = new Vector<Frame>(); owners.push(make()); Frame owner = owners.transfer(0);",
}
# Each executable tries four routes, including a throw before release and a throw after it.
# No program expected to fail is executed even if a faulty compiler accepts it.
CASES = (
    ("continuing-release", "", "7", None),
    ("immediate-stale-use", "return cells[0];", "7", "CLY2101"),
    ("stale-alias", "", "alias.packet.value", "CLY2101"),
    ("stale-child", "", "child.value", "CLY2101"),
    ("stale-vector", "", "cells[0]", "CLY2101"),
    ("surviving-vector", "return 8;", "cells[0]", None),
    ("surviving-wrapper", "return 8;", "copy.data[0]", None),
    ("stale-wrapper", "", "copy.data[0]", "CLY2101"),
    ("empty-drop", "", "7", None),
    ("reset-drop", "", "7", None),
    ("global-drop", "", "7", "conditional outer ownership change"),
    ("deep", "", "7", None),
    ("deep-surviving-wrapper", "return 8;", "copy.data[0]", None),
    ("deep-stale-wrapper", "", "copy.data[0]", "CLY2101"),
    ("deep-stale-child", "", "child.value", "CLY2101"),
    ("deep-stale-vector", "", "cells[0]", "CLY2101"),
    ("deep-global-drop", "", "7", "conditional outer ownership change"),
)


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"expected one occurrence of {old!r}")
    return text.replace(old, new, 1)


def source(template, spelling, placement, case):
    label, release, read, _ = case
    src = replace_once(template, PLACEMENTS["factory"], PLACEMENTS[placement])
    if spelling != "implicit":
        src = replace_once(src, "share-by-default", "copy-by-default")
        for kind, name, rhs in BINDINGS:
            declaration = f"{kind} {name} = {rhs};"
            new = f"view<{kind}> {name} = {rhs};" if spelling == "full" else f"{kind} {name} = view {rhs};"
            src = replace_once(src, declaration, new)
    if "wrapper" in label:
        src = replace_once(src, "    if (inspect", "    Reader reader = new Reader(cells);\n"
                           "    Reader copy = reader.deepCopy();\n    if (inspect")
    if label.endswith("-drop"):
        effect = "" if label=="empty-drop" else "this.value=0;" if label=="reset-drop" else "route=0;"
        src = replace_once(src, "struct Packet {", "struct Packet {\n    on_free() {" + effect + "}")
    if label.startswith("deep"):
        src = replace_once(src, "struct Frame {", "struct Layer { Packet packet; constructor(Packet item) { this.packet=item.transfer(); } }\nstruct Frame {")
        src = replace_once(src, "    Packet packet;\n    constructor(Packet packet) { this.packet = packet.transfer(); }",
                           "    Layer inner;\n    constructor(Layer inner) { this.inner=inner.transfer(); }")
        src = src.replace("new Frame(new Packet([11,13]))", "new Frame(new Layer(new Packet([11,13])))")
        init = {"implicit":"Layer mid=alias.inner;", "short":"Layer mid=view alias.inner;", "full":"view<Layer> mid=alias.inner;"}
        src = src.replace("alias.packet;", "mid.packet;")
        point = src.index("    view<Packet> child" if spelling=="full" else "    Packet child")
        src = src[:point] + "    " + init[spelling] + "\n" + src[point:]
    src = replace_once(src, "owner = null; }", "owner = null; " + release + " }")
    src = replace_once(src, "return 7; }", "return " + read + "; }")
    if "surviving-" in label:
        src = replace_once(src, "b != 7 || c != 8 || d != 7", "b != 11 || c != 8 || d != 8")
    return src


def function_bounds(ir, name):
    start = ir.index("define internal {i32,i1} @k.result." + name + "() {")
    return start, ir.index("\n}", start)


def audited_ir(ir):
    start, end = function_bounds(ir, "decode")
    body = ir[start:end]
    match = re.search(r"^  %\w+ = call \{i32,i1\} @k\.result\.inspect\(ptr (%\w+), ptr (%\w+), ptr (%\w+)\)", body, re.M)
    if not match:
        raise ValueError("the observer must receive the frame, child and vector")
    frame, child, cells = match.groups()
    deep = "%T.Layer = type {ptr}" in ir
    heap = not re.search(r"^  " + frame + r" = alloca %T\.Frame\b", body, re.M)
    body = replace_once(body, match[0], f"  call void @track(ptr {frame},ptr {child},ptr {cells},i32 {int(heap)},i32 {int(deep)})\n" + match[0])
    body = body.replace("  ret {i32,i1}", "  call void @finish()\n  ret {i32,i1}")
    ir = ir[:start] + body + ir[end:]
    start, end = function_bounds(ir, "main")
    ir = ir[:start] + ir[start:end].replace("  ret {i32,i1}", "  call void @count_decodes()\n  ret {i32,i1}") + ir[end:]
    entries = [("Frame", 3 + int(deep)), ("Packet", 2)]
    if deep:
        entries.append(("Layer", 3))
    for kind, index in entries:
        signature = f"define internal void @drop.{kind}(ptr %base) {{"
        ir = replace_once(ir, signature, signature + f"\n  call void @drop_entry(ptr %base,i32 {index})")
    return (ir.replace("@free(", "@audit_free(") + "\ndeclare void @track(ptr,ptr,ptr,i32,i32)\n"
            "declare void @finish()\ndeclare void @count_decodes()\ndeclare void @drop_entry(ptr,i32)\n", heap)


def qualify(sdk, work):
    sdk, work = sdk.resolve(), work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(work/"zig-global"), ZIG_LOCAL_CACHE_DIR=str(work/"zig-local"),
               CLYTH_ZIG_TARGET=os.uname().machine+"-linux-musl")
    template = (HERE/"owned-child.clyth").read_text()
    rows, native = {}, {}
    failed = []
    for case in CASES:
        for placement in PLACEMENTS:
            for spelling in ("implicit", "short", "full"):
                label = "-".join((case[0], placement, spelling))
                exe = work/label
                src, ir = exe.with_suffix(".clyth"), exe.with_suffix(".ll")
                src.write_text(source(template, spelling, placement, case))
                cmd = [sdk/"bin/clythc", "build", src, "--emit-llvm", ir, "-o", exe]
                result = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True)
                try:
                    if case[3]:
                        if result.returncode == 0 or case[3] not in result.stderr:
                            raise ValueError("unexpected acceptance or diagnostic: " + result.stderr)
                        rows[label] = {"expectedRejection": case[3], "diagnostic": result.stderr}
                        continue
                    if result.returncode:
                        raise ValueError(result.stderr)
                    subprocess.run([exe], check=True)
                    machine = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", exe, "/dev/stdout"])
                    digest = hashlib.sha256(machine).hexdigest()
                    key = case[0], placement
                    if native.setdefault(key, digest) != digest:
                        raise ValueError("different machine instructions for equivalent borrows")
                    observed, heap = audited_ir(ir.read_text())
                    if placement == "transferred" and not heap:
                        raise ValueError("ownership-transfer control must actually free the outer heap object")
                    aud = work/(label + "-audit.ll")
                    aud.write_text(observed)
                    binary = work/(label + "-audit")
                    subprocess.run([sdk/"libexec/zig-c.sh", "-Wno-override-module", aud, sdk/"lib/platform.o",
                                    sdk/"lib/standard.o", HERE/"owned-child-audit.c", sdk/"lib/allocator.o",
                                    "-Wl,--gc-sections", "-o", binary], env=env, check=True)
                    subprocess.run([binary], check=True)
                    rows[label] = {"machineTextSha256":digest, "auditedCalls":4, "frameHeap":heap}
                except (ValueError, subprocess.CalledProcessError) as error:
                    rows[label] = {"failure":str(error)}
                    failed.append(label)
    (work/"results.json").write_text(json.dumps(rows, indent=2)+"\n")
    if failed:
        raise SystemExit("failed cases: " + ", ".join(failed))
    print(f"{len(rows)} decisions, {sum(row.get('auditedCalls', 0) for row in rows.values())} audited calls.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    qualify(args.sdk, args.work)
