#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise arena ownership in an isolated copy of the selected development SDK."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent

# Mark only declarations that must be borrows. Keep owned children and
# the lexical arena itself identical in both module configurations.
ITEM = """
int32 trace = 0;
struct Item {
    int32 n;
    constructor(int32 n) { this.n = n; }
    void on_free() { trace = trace * 10 + this.n; }
}
"""
BASIC = ITEM + """
int32 read() {
    MemoryArena pool = new MemoryArena();
    BORROW Item first = arenaStore(pool, new Item(1));
    BORROW Item alias = first;
    alias.n = 3;
    BORROW Item other = arenaStore(pool, new Item(2));
    return first.n;
}
int32 main() {
    if (read() != 3) { return 1; }
    emitNumber(trace);
    return 0;
}
"""
GROWTH = """
struct Box { int32 n; constructor(int32 n) { this.n = n; } }
int32 read(int32 size, int32 selectAt) {
    MemoryArena pool = new MemoryArena();
    BORROW Box left = arenaStore(pool, new Box(0));
    BORROW Box right = left;
    int32 i = 0;
    while (i < size) {
        i = i + 1;
        BORROW Box x = arenaStore(pool, new Box(i));
        if (i == selectAt) { left = x; }
        if (i == 1) { right = x; }
    }
    left.n = 9;
    return left.n * 10 + right.n;
}
int32 main() {
    emitNumber(read(100, 1));
    emitByte(32);
    emitNumber(read(100, 90));
    return 0;
}
"""
NESTED = """
int32 trace = 0;
exception Stop { Failed, Later }
struct Child {
    Vector<int32> data;
    void on_free() { trace = trace * 10 + 8; }
}
struct Folder {
    int32 n;
    Child child;
    constructor(int32 n) {
        this.n = n;
        view<Child> c = this.child;
        view<Vector<int32>> data = c.data;
        data.push(n);
        if (n == 7) { raise Stop.Failed("child ready"); }
    }
    void on_free() { trace = trace * 10 + this.n; }
}
"""
CHILD = NESTED + """
int32 read() {
    MemoryArena pool = new MemoryArena();
    BORROW Folder first = arenaStore(pool, new Folder(1));
    BORROW Folder alias = first;
    view<Child> kid = alias.child;
    view<Vector<int32>> items = kid.data;
    items.push(8);
    view<Child> kid2 = first.child;
    view<Vector<int32>> seen = kid2.data;
    return seen[1];
}
int32 main() {
    if (read() != 8) { return 1; }
    emitNumber(trace);
    return 0;
}
"""
EXITS = NESTED + """
int32 read(int32 mode) {
    MemoryArena pool = new MemoryArena();
    BORROW Folder first = arenaStore(pool, new Folder(1));
    if (mode == 1) { return first.n; }
    BORROW Folder second = arenaStore(pool, new Folder(mode));
    if (mode == 3) { raise Stop.Later("throw"); }
    return first.n + second.n;
}
int32 main() {
    int32 i = 0;
    while (i < 8) {
        trace = 0;
        try { int32 value = read(i); emitNumber(value); }
        catch (Stop.Failed e) { emitNumber(70); }
        catch (Stop.Later e) { emitNumber(30); }
        emitByte(32);
        emitNumber(trace);
        emitByte(10);
        i = i + 1;
    }
    return 0;
}
"""
ESCAPE = ITEM + """
view<Item> read() {
    MemoryArena pool = new MemoryArena();
    BORROW Item first = arenaStore(pool, new Item(1));
    return first;
}
int32 main() { return 0; }
"""


def check(sdk, out):
    compiler = sdk / "bin/clythc"

    def case(label, source, *, output=None, drops=0, arenas=1, error=None):
        for style, mode, binding in (
            ("implicit", "share", r"\1 \2 = "),
            ("short", "copy", r"\1 \2 = view "),
            ("full", "copy", r"view<\1> \2 = "),
        ):
            body = re.sub(r"BORROW (\w+) (\w+) = ", binding, source)
            stem = out / f"{label}-{style}"
            src = stem.with_suffix(".clyth")
            src.write_text(f"module-semantics: {mode}-by-default\n" + body)
            for provider in (("store",) if error else ("store", "store-audit")):
                target = sdk / "targets" / provider / "1.1.0/manifest.json"
                exe = stem.with_suffix("." + provider)
                result = subprocess.run([compiler, "build", src, "--target-library", target,
                                         "-o", exe], text=True, capture_output=True)
                if error:
                    stem.with_suffix(".log").write_text(result.stderr)
                    assert result.returncode and error in result.stderr, (stem, result.stderr)
                    continue
                assert result.returncode == 0, (stem, result.stderr)
                run = subprocess.run([exe], text=True, capture_output=True, timeout=10, check=True)
                assert run.stdout == output, (stem, run.stdout, output)
                if provider == "store":
                    assert not run.stderr, (stem, run.stderr)
                    continue
                stem.with_suffix(".audit").write_text(run.stderr)
                counts = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", run.stderr)}
                assert counts["acquired"] == counts["reclaimed"] == arenas, (stem, counts)
                assert counts["blocks"] == counts["freed"] >= arenas, (stem, counts)
                if label == "growth":
                    assert counts["blocks"] > arenas, (stem, counts)
                assert counts["committed"] == counts["destroyed"] == drops, (stem, counts)
                assert counts["live"] == 0 and counts["refused"] == 0, (stem, counts)
        print(label, error or "passed", flush=True)

    case("identity", BASIC, output="23", drops=2)
    case("end-alias", BASIC.replace("alias.n = 3;", "alias.n = 3; alias = null;"),
         output="23", drops=2)
    case("reuse", BASIC.replace("return first.n;", """arenaReset(pool);
    BORROW Item fresh = arenaStore(pool, new Item(4));
    return fresh.n;""").replace("read() != 3", "read() != 4"), output="234", drops=3)
    case("growth", GROWTH, output="99 91", arenas=2)
    case("child", CHILD, output="18", drops=1)
    # Failed construction drops the initialized child (8), never Folder 7.
    case("exits", EXITS, output="1 818\n1 18\n3 2818\n30 3818\n5 4818\n6 5818\n7 6818\n70 818\n",
         drops=14, arenas=8)
    for label, operation in (("reset", "arenaReset(pool);"), ("drop", "pool = null;"),
                             ("renew", "pool = new MemoryArena();")):
        case(label, CHILD.replace("return seen", operation + " return seen"),
             error="error[CLY2101]: 'seen'")
    case("selected-reset", GROWTH.replace("return left.n", "arenaReset(pool); return left.n"),
         error="error[CLY2101]")
    case("escape", ESCAPE, error="error[CLY2103]")
    case("other-pool", BASIC.replace("alias.n = 3;", """MemoryArena pool2 = new MemoryArena();
    BORROW Item item = arenaStore(pool2, new Item(3));
    alias = item;"""), error="selection must borrow a live object from the same arena")
    case("conditional-reset", BASIC.replace("return first.n;", """if (first.n == 3) { arenaReset(pool); }
    return 0;"""), error="arena reset requires a local owner in this scope")


if __name__ == "__main__":
    source, out = (Path(arg).resolve() for arg in sys.argv[1:])
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        sdk = Path(scratch) / "sdk"
        shutil.copytree(source, sdk, symlinks=True)
        subprocess.run([sys.executable, "-B", HERE / "scoped-target.py", sdk], check=True)
        check(sdk, out)
