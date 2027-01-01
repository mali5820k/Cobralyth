#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Count dense growth in a separate build of compare.py's emitted IR."""
from pathlib import Path
import subprocess
import sys

before, after, work = (Path(x).absolute() for x in sys.argv[1:])
counter = work / "count.c"
counter.write_text("""
#include <stdlib.h>
#include <stdio.h>
static unsigned long count, words;
static void report(void) { fprintf(stderr, "grows %lu width4 %lu\\n",count,words); }
void *count_growth(void *data, size_t bytes, size_t width) {
    if (width == 4) words++;
    if (count++ == 0) atexit(report);
    return realloc(data,bytes);
}
""")
for variant, prefix in [("before", before), ("after", after)]:
    sdk, = (prefix / "lib/clyth/releases").iterdir()
    for case in ("local", "collections", "workload"):
        name = variant + "-" + case
        raw = (work / (name + ".ll")).read_text()
        pattern = "%data = call ptr @realloc(ptr %old,i64 %bytes)"
        assert raw.count(pattern) == 1
        ir = work / (name + "-audit.ll")
        ir.write_text(raw.replace(pattern, "%data = call ptr @count_growth(ptr %old,i64 %bytes,i64 %width)")
                      + "\ndeclare ptr @count_growth(ptr,i64,i64)\n")
        executable = work / (name + "-audit")
        subprocess.run([sdk / "libexec/zig-c.sh", "-g0", "-Wno-override-module", ir, counter,
                        sdk / "lib/platform.o", sdk / "lib/standard.o", sdk / "lib/allocator.o",
                        "-o", executable], check=True)
        (work / "case.input").write_text("2 16384 173 1\n")
        proc = subprocess.run([executable], cwd=work, capture_output=True, text=True, check=True)
        if case == "local":
            assert proc.stdout.split()[-1] == "2500775000"
        if case == "collections":
            assert proc.stdout.split()[1:] == ["16384", "16384"]
        count = int(proc.stderr.split()[-1]) if proc.stderr else 0
        print(name, proc.stderr.strip() or "grows 0 width4 0", flush=True)
        if case == "local":
            assert count == (200000 if variant == "before" else 0)
        if case == "collections":
            assert count == (9 if variant == "before" else 1)
