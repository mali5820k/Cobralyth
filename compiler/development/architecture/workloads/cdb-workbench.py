#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise the installed tools via the same frame protocol as the presenter."""
from pathlib import Path
import select
import shutil
import struct
import subprocess as sp
import sys
import tempfile

sdk = Path(sys.argv[1]).resolve()
tools = sdk / "bin"
workshop = sdk / "share/clyth/examples/cdb-workshop"


def run(*args, expected=0):
    result = sp.run([tools / args[0], *args[1:]], cwd=work, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=60)
    assert result.returncode == expected, (args, result.stdout)
    return result.stdout


def frame(control=None, kind=1, value=0):
    if control is not None:
        proc.stdin.write(struct.pack("<7i", kind, control, value, 0, 0, 1200, 780))
        proc.stdin.flush()
        if kind == 0:
            return
    size, = struct.unpack("<I", proc.stdout.read(4))
    assert 8 <= size <= 1048576
    data = proc.stdout.read(size)
    items.clear()
    offset = 8
    while offset < size:
        role, flags, idx, _, _, _, _, length = struct.unpack_from("<8i", data, offset)
        offset += 32
        label = data[offset:offset+length]
        if 1000 <= idx <= 1045:
            items[int(label)] = (idx, flags)
        offset += length
    assert offset == size
    return data


with tempfile.TemporaryDirectory() as dest:
    work = Path(dest)
    shutil.copyfile(workshop / 'invoice.clyth', work / 'invoice.clyth')
    run('clyth', 'build', 'invoice.clyth', '-o', 'invoice')
    sp.run(['./invoice', 'ordinary.cdbt', '4'], cwd=work, check=True)
    args = ['explore', 'ordinary.cdbt', '--at', '13', '--rows=3']
    expected = b'> 13  invoice.clyth:66  local  total = 30'
    page = run('cdb', *args, '--once')
    assert expected in page and len(page.splitlines()) == 4 and b'\x1b' not in page
    assert b'duplicate' in run('cdb', *args, '-a', '1', expected=1)
    with sp.Popen([tools/'cdb', *args, '--plain'], cwd=work, stdin=sp.PIPE, stdout=sp.PIPE) as session:
        assert select.select([session.stdout], [], [], 5)[0], 'first page must flush before input'
        pages, _ = session.communicate(b'n\np\nq\n', timeout=5)
        assert session.returncode == 0 and pages.count(expected) == 2 and b'> 14  invoice.clyth:67  destroy' in pages
    print('Terminal paging and argument checks passed')
    items = {}
    cmd = [tools/'cdb-session-host', tools/'cdb-gui', 'ordinary.cdbt', 'invoice.clyth', '66',
           '--source', 'invoice.clyth', '--at', '13', '--light', '--recorder', './invoice', '--output', 'branch.cdbt']
    with sp.Popen(cmd, cwd=work, stdin=sp.PIPE, stdout=sp.PIPE) as proc:
        try:
            assert b'total = 30' in frame() and items[66][1] == 17
            frame(items[67][0])
            assert items[66][1] == 17 and items[67][1] == 16
            assert b'Step 14 of 20' in frame(3) and items[67][1] == 17
            assert b'Step 13 of 20' in frame(11)
            frame(38)
            assert items[66][1] == 1 and items[67][1] == 0
            for tab in (21, 22, 23, 20):
                frame(tab)
            assert b'Step 12 of 20' in frame(2001)
            assert b'total = 30' in frame(10013)
            frame(33)
            assert b'Replay verified' in frame(53)
            frame(34)
            frame(51, 5, 1)
            frame(51, 4, ord('5'))
            assert b'Branch saved' in frame(53)
            assert b'total = 37' in frame(10013)
            frame(2)
            assert b'total = 30' in frame(35)
            assert b'Step 14 of 20' in frame(35)
            frame(0, 0)
            assert proc.wait(timeout=5) == 0
        finally:
            if proc.poll() is None:
                proc.kill()
    run('cdb', 'verify-tape', 'ordinary.cdbt', '3', '5', 'branch.cdbt')
    print('Workbench breakpoints, local jump, timeline, replay and independent branch cursors passed')
    (work/'main.clyth').write_text('import clyth-logging\nint32 main() {\n    int32 amount=42;\n    stdout.println("CDB");\n    return amount-42;\n}\n')
    run('cdb-build-debug', 'main.clyth', '--line', '4', '--watch', '4:amount', '-o', 'example')
    assert sp.check_output([work/'example'], cwd=work) == b'CDB\n'
    print('Debug companion with bundled import passed')
