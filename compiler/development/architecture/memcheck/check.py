#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run against an installed SDK. No external analysis tool or host libc required."""
import subprocess as sp
import sys
from pathlib import Path

prefix, work = (Path(s).absolute() for s in sys.argv[1:])
work.mkdir(parents=True)
sdk = (prefix/'bin/clythc').resolve().parents[1]
tool = prefix/'bin/clyth-memcheck'
source = work/'sample.clyth'


def check(label, text, code, message, *options):
    source.write_text(text)
    p = sp.run([tool, source, *options], cwd=work, capture_output=True, text=True, timeout=90)
    print(label, p.returncode, p.stderr.strip(), flush=True)
    assert p.returncode == code and message in p.stderr, (label,p.stdout,p.stderr)


clean = 'int32 main() { return 0; }'
check('empty', clean, 0, '0 live blocks, 0 allocator bytes')
check('status', 'int32 main() { return 7; }', 1, 'Program status 7.')
check('owned objects', '''
struct Row { string name; }
view<Row> first(view<Vector<Row>> rows) { return rows[0]; }
int32 main() {
    Vector<Row> rows = new Vector<Row>();
    rows.push(new Row());
    view<Row> item = first(rows);
    item.name = "a dynamically allocated name".repeat(10);
    if (rows[0].name.length == 0) { return 1; }
    return 0;
}
''', 0, '0 live blocks, 0 allocator bytes')
check('joined worker', '''
clythroutine read(view<Vector<int32>> values) -> int32 { return values[0]; }
int32 main() {
    Vector<int32> values = [42];
    Routine<int32> task = run read(values);
    return task.join() - 42;
}
''', 0, '0 live blocks, 0 allocator bytes')
check('unwind', '''
exception Test { Stop }
void runTask() {
    List<int32> items=new List<int32>();
    items.append(42);
    raise Test.Stop("expected");
}
int32 main() {
    try { runTask(); } catch (Test.Stop e) { return 0; }
    return 1;
}
''', 0, '0 live blocks, 0 allocator bytes')
for name, body, code, text in [
    ('retain', 'held = malloc(37);', 3, '1 live blocks, 48 allocator bytes'),
    ('release', 'held = malloc(37); free(held);', 0, '0 live blocks, 0 allocator bytes'),
    ('bypass', '_Exit(0);', 2, 'no complete exit scan')
]:
    native = work/(name+'.c')
    native.write_text('#include <stdlib.h>\nstatic void *volatile held;\n'
                      '__attribute__((constructor)) static void setup(void) {' + body + '}\n')
    obj = native.with_suffix('.o')
    sp.run([sdk/'libexec/zig-c.sh', '-g0','-c',native,'-o',obj],check=True)
    check(name,clean,code,text,'--link-object',obj)

# A native thread still executing when main returns must prevent the scan.
native = work/'outstanding.c'
native.write_text("""
#include <pthread.h>
#include <stdlib.h>
#include <unistd.h>
static void *waiting(void *unused) {
    (void)unused;
    for (;;) pause();
}
__attribute__((constructor)) static void launch(void) {
    pthread_t id;
    if (pthread_create(&id, NULL, waiting, NULL) != 0) abort();
}
""")
obj = native.with_suffix('.o')
sp.run([sdk/'libexec/zig-c.sh', '-g0', '-c', native, '-o', obj], check=True)
check('outstanding worker', clean, 2, 'no complete exit scan', '--link-object', obj)
