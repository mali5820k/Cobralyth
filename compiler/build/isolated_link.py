# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run only the native bootstrap roots and fresh caches through the musl wrapper."""
from pathlib import Path
import sys

def native_command(seal, compiler_root, sdk, sandbox, operands, arguments):
    cmd=[sys.executable,'-I','-B',seal]
    # OS commands, ELF interpreters, LLVM resources, pinned wrapper scripts.
    for p in (Path('/usr/bin'),Path('/usr/lib'),Path('/usr/lib64'),Path('/dev/urandom'),
              Path('/sys/devices/system/cpu'),sdk,compiler_root/'zig-c.sh',
              compiler_root/'resolve-zig.sh',*operands):
        if p.exists():cmd+=['--ro',p]
    return cmd+['--rw',sandbox,'--rw','/dev/null','--',compiler_root/'zig-c.sh',*arguments]
