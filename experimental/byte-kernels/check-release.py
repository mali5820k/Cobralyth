# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Run the guarded-page corpus against the byte functions actually emitted by a release SDK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from study import ABI, HERE, companion


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixed_windows(find):
    # Use the same release body with compile-time extents and runtime byte
    # pointers. Each entry still crosses the public C ABI in the guard test.
    kernel = find.replace(ABI, 'define internal i64 @fixed_find(ptr %hay,i64 %n,ptr %pattern,i64 %m,i64 %start) alwaysinline {\nentry:\n', 1)
    functions = []
    symbols = []
    for width in range(1, 9):
        for delta in range(4):
            for start in (0, 1):
                symbol = f'@fixed_{width}_{delta}_{start}'
                symbols.append('ptr '+symbol)
                functions.append(f'define internal i64 {symbol}(ptr %h,ptr %p) {{\n'
                    f' %r = call i64 @fixed_find(ptr %h,i64 {width+delta+start},ptr %p,i64 {width},i64 {start})\n ret i64 %r\n}}')
    return '\n'.join([kernel, *functions,
        '@fixed_windows = constant [64 x ptr] ['+', '.join(symbols)+']'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('compiler', 'application_ir', 'out'):
        parser.add_argument(arg, type=Path)
    parser.add_argument('--cross-codegen', action='store_true',
                        help='also lower the same LLVM to AArch64 and RV64 assembly')
    args = parser.parse_args()
    sdk = args.compiler.resolve().parents[1]
    ir = args.application_ir.read_text()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    def body(name):
        pattern = r'^define internal [^\n]* @' + re.escape(name) + r'\([^\n]*\n.*?^\}'
        return re.search(pattern, ir, re.M | re.S)[0]
    names = ('bytes.equal.long', 'text.equal.bytes', 'text.find.window', 'bytes.fill')
    bodies = {name:body(name) for name in names}
    # Substitute the ABI shim for the two counted descriptor arguments. Keep
    # all of the release kernel's validation and every block after its entry.
    find = bodies['text.find.window']
    find = ABI + find[find.index('  %limit = '):]
    find = re.sub(r'^  %(hay|pattern) = call ptr @text.bytes[^\n]*\n', '', find, flags=re.M)
    adapter = out/'emitted.ll'
    adapter.write_text('\n'.join((
        'declare i1 @llvm.is.constant.i64(i64)\ndeclare i32 @llvm.cttz.i32(i32,i1 immarg)',
        'declare void @llvm.memset.p0.i64(ptr,i8,i64,i1 immarg)',
        'declare ptr @memchr(ptr,i32,i64)',
        'define ptr @kite_byte(ptr %p,i32 %c,i64 %n) {\n %b = call ptr @memchr(ptr %p,i32 %c,i64 %n)\n ret ptr %b\n}',
        bodies['bytes.equal.long'],
        bodies['text.equal.bytes'].replace('internal i1 @text.equal.bytes', 'i1 @kite_equal'),
        find.replace('@text.equal.bytes','@kite_equal'),
        fixed_windows(find).replace('@text.equal.bytes','@kite_equal'),
        bodies['bytes.fill'].replace('internal void @bytes.fill','void @kite_fill'))))
    exe = out/'guarded'
    tmp = out/'tmp'
    tmp.mkdir(exist_ok=True)
    env = os.environ | dict(TMPDIR=str(tmp),ZIG_GLOBAL_CACHE_DIR=str(tmp/'global'),
                            ZIG_LOCAL_CACHE_DIR=str(tmp/'local'),
                            CLYTH_ZIG=str(next((sdk/'zig/x86_64-linux').glob('*/zig'))))
    subprocess.run([sdk/'libexec/zig-c.sh','-DKITE','-DPICKED','-DFIXED_WINDOWS',HERE/'kernels.c',
                    HERE/'workload.c',adapter,'-o',exe],env=env,check=True)
    companion(exe,sdk,'kite-picked')
    count = int(subprocess.check_output([exe, 'check'],text=True))
    if count != 15480: raise ValueError(f'unexpected verification count {count}')
    fixed = int(subprocess.check_output([exe, 'fixed'],text=True))
    if fixed != 1152: raise ValueError(f'unexpected fixed-window count {fixed}')
    receipt = dict(release=sdk.name, application_ir_sha256=sha(args.application_ir), guarded_constant_windows=fixed,
                   emitted_function_sha256={k:hashlib.sha256(v.encode()).hexdigest() for k,v in bodies.items()},
                   shim_ir_sha256=sha(adapter), binary_sha256=sha(exe), guarded_cases=count)
    (out/'qualification.json').write_text(json.dumps(receipt,indent=2)+'\n')
    if args.cross_codegen:
        targets = {}
        for target in ('aarch64-linux-musl', 'riscv64-linux-musl'):
            assembly = out/(target+'.s')
            argv = [env['CLYTH_ZIG'], 'cc', '-O2', '-g0', '-S', '-target', target,
                    str(adapter), '-o', str(assembly)]
            subprocess.run(argv,env=env,check=True)
            for symbol in ('kite_find:', 'kite_equal:', 'kite_fill:'):
                if symbol not in assembly.read_text():
                    raise ValueError(f'{target} did not lower {symbol}')
            targets[target] = dict(command=argv, assembly_sha256=sha(assembly),
                                   native_execution=False)
        (out/'cross-codegen.json').write_text(json.dumps(dict(
            release=sdk.name, ir_sha256=sha(adapter), targets=targets),indent=2)+'\n')


if __name__ == '__main__':
    main()
