# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run a bootstrap subprocess with an explicit Linux filesystem allowlist.

The parent opens stdin/stdout before exec. A compiler pass needs access to
its executable alone. The Go toolchain additionally gets its installation,
the staged seed sources, and a fresh writable build directory.
"""
import ctypes
import os
import sys

lib = ctypes.CDLL(None, use_errno=True)
ACCESS_EXEC, ACCESS_WRITE, ACCESS_READ, ACCESS_DIR = 1, 2, 4, 8
CREATE_RULESET, ADD_RULE, RESTRICT_SELF = 444, 445, 446
class PathRule(ctypes.Structure):
    _layout_ = "ms"
    _pack_ = 1
    _fields_ = [('access', ctypes.c_uint64), ('parent', ctypes.c_int32)]

def checked(result):
    if result < 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    return result

def restrict(paths):
    abi = checked(lib.syscall(CREATE_RULESET, 0, 0, 1))
    if abi < 3:
        raise RuntimeError('bootstrap isolation requires Linux Landlock ABI 3 or newer')
    # Include REFER and TRUNCATE, introduced in ABI 2 and 3.
    rights = (1 << 15) - 1
    attr = ctypes.c_uint64(rights)
    ruleset = checked(lib.syscall(CREATE_RULESET, ctypes.byref(attr), 8, 0))
    for path, writable in paths:
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        try:
            access = rights if writable else ACCESS_READ | ACCESS_DIR | ACCESS_EXEC
            if not os.path.isdir(path):
                access &= ACCESS_READ | ACCESS_WRITE | ACCESS_EXEC | (1 << 14)
            rule = PathRule(access, fd)
            checked(lib.syscall(ADD_RULE, ruleset, 1, ctypes.byref(rule), 0))
        finally:
            os.close(fd)
    checked(lib.prctl(38, 1, 0, 0, 0))  # PR_SET_NO_NEW_PRIVS
    checked(lib.syscall(RESTRICT_SELF, ruleset, 0))
    os.close(ruleset)

if __name__ == '__main__':
    split = sys.argv.index('--')
    args = sys.argv[1:split]
    cmd = sys.argv[split+1:]
    if len(args) % 2 or not cmd:
        sys.exit('expected [--ro PATH | --rw PATH] ... -- EXEC ARG ...')
    if any(mode not in ('--ro','--rw') for mode in args[::2]):
        sys.exit('invalid filesystem rule')
    restrict([(args[i+1], args[i]=='--rw') for i in range(0,len(args),2)])
    os.execv(cmd[0], cmd)
