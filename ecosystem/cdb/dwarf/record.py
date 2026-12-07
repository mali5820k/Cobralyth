#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Capture verified local observations from a Clyth native debug companion in CDBT v1."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile


def checked_digest(path, expected):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != expected:
            raise ValueError(f'bytes differ from debug receipt: {path}')


def selected_stops(exe, requested):
    receipt = json.loads(Path(str(exe) + '.cdb.json').read_bytes())
    checked_digest(exe, receipt['debugElfSha256'])
    source = Path(receipt['source']).resolve(strict=True)
    checked_digest(source, receipt['sourceSha256'])
    chosen = set(requested or receipt['lines'])
    if not chosen or not chosen.issubset(receipt['lines']):
        raise ValueError('each requested line must have a verified debug stop')
    decoded = subprocess.check_output(['readelf', '--debug-dump=decodedline', '--wide', exe], text=True)
    pattern = '^' + re.escape(source.name) + r'\s+(\d+)\s+(0x[\da-f]+)\b'
    locations = {}
    for line, address in re.findall(pattern, decoded, re.M):
        line = int(line)
        if line in chosen:
            locations.setdefault(line, set()).add(int(address, 16))
    if set(locations) != chosen or any(len(addrs) != 1 for addrs in locations.values()):
        raise ValueError('selected lines require an unambiguous native address')
    watches = {}
    for line in chosen:
        names = receipt['watches'].get(str(line), [])
        if isinstance(names, str):  # original single-watch debug companion
            names = [names]
        if (not isinstance(names, list) or len(names) > 32 or
                not all(isinstance(n, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', n) for n in names)):
            raise ValueError('invalid watch names in debug receipt')
        watches[line] = names
    if 'activationSites' not in receipt and 'lineFunctions' not in receipt:
        return source, locations, watches, [], {}
    functions = {line: receipt['lineFunctions'][str(line)] for line in chosen}
    if any(not re.fullmatch(r'[-\w.]+', fn) for fn in functions.values()):
        raise ValueError('invalid function in debug receipt')
    table = subprocess.check_output(['readelf', '--syms', '--wide', exe], text=True)
    symbols = {}
    for row in table.splitlines():
        fields = row.split()
        if len(fields) == 8 and fields[0].endswith(':') and fields[0][:-1].isdigit():
            symbols.setdefault(fields[7], []).append((int(fields[1], 16), int(fields[2], 0), fields[3]))
    def symbol(name):
        entries = symbols.get(name, [])
        if len(entries) != 1:
            raise ValueError(f'expected one native symbol for {name}')
        return entries[0]
    encoded_symbols = {site['symbol'] for site in receipt['activationSites']}
    if encoded_symbols != {name for name in symbols if re.fullmatch(r'__cdb_activation_[0-9]+', name)}:
        raise ValueError('debug receipt and native activation symbols disagree')
    controls = []
    used_addresses = {next(iter(s)) for s in locations.values()}
    for line, fn in functions.items():
        base, size, kind = symbol(fn)
        if kind != 'FUNC' or not base <= next(iter(locations[line])) < base + size:
            raise ValueError('source stop outside verified native function')
    for index, site in enumerate(receipt['activationSites']):
        fn = site['function']
        if fn not in functions.values():
            continue
        if site['symbol'] != f'__cdb_activation_{index}' or site['action'] not in ('enter', 'leave'):
            raise ValueError('invalid activation site in debug receipt')
        base, size, _ = symbol(fn)
        address, _, _ = symbol(site['symbol'])
        if address in used_addresses or not base <= address < base + size:
            raise ValueError('invalid native activation address')
        used_addresses.add(address)
        controls.append((address, fn, site['action']))
    for fn in set(functions.values()):
        if sum(action == 'enter' for _, owner, action in controls if owner == fn) != 1:
            raise ValueError('missing or duplicate native function entry')
    return source, locations, watches, controls, functions


def debugger_script(locations, watches, limit, controls):
    # The script contains numeric addresses and validated local identifiers only.
    commands = ['set pagination off', 'set confirm off', 'set print address off',
                'set print frame-arguments none', 'set language c', 'set may-call-functions off',
                'set inferior-tty /dev/null', 'set $hits = 0']
    # A breakpoint's command list ending in "continue" can return to the
    # enclosing batch script while a second worker already has a pending stop.
    # Drive every resume from one event loop, including simultaneous hits.
    commands += ['set $transitions = 0']
    observations = []
    for index, (address, _, _) in enumerate(controls):
        observations.append((address, [
            'if $transitions >= 262144', 'echo CDB_TRANSITION_LIMIT\\n', 'quit 3', 'end',
            'set $transitions = $transitions + 1',
            f'printf "CDB_ACT %d {index}\\n", $_thread']))
    for line, addresses in sorted(locations.items()):
        body = [f'if $hits >= {limit}', 'echo CDB_LIMIT\\n', 'quit 3', 'end',
                'set $hits = $hits + 1', f'printf "CDB_STOP %d {line}\\n", $_thread', 'bt 16']
        for i, name in enumerate(watches[line]):
            body.append(f'printf "CDB_WORD {i} 0x%llx\\n", (unsigned long long){name}')
        observations.append((next(iter(addresses)), [*body, 'echo CDB_END\\n']))
    commands.extend(f'break *{address:#x}' for address, _ in observations)
    commands += ['run', 'while $_isvoid($_exitcode) && $_isvoid($_exitsignal)', 'set $observed = 0']
    for address, body in observations:
        commands += [f'if $pc == {address:#x}', 'set $observed = 1', *body, 'end']
    commands += ['if !$observed', 'echo Unexpected native stop.\\n', 'quit 4', 'end',
                 'continue', 'end', 'if !$_isvoid($_exitcode)', 'printf "CDB_EXIT %d\\n", $_exitcode', 'end']
    return '\n'.join(commands) + '\n'


def capture(exe, args, directory, script, timeout):
    tool = shutil.which('gdb') or shutil.which('gdb.minimal')
    if not tool:
        raise ValueError('GDB is required for native capture')
    program = directory / 'capture.gdb'
    program.write_text(script)
    # Separate the debugger transcript from the target terminal. Keep the
    # caller's working directory so relative paths in the application work.
    with (directory / 'transcript').open('w+b') as log:
        proc = subprocess.Popen([tool, '-nx', '-q', '-batch', '-iex', 'set auto-load off',
                                 '-iex', 'set debuginfod enabled off', '-iex', 'set startup-with-shell off',
                                 '-x', program, '--args', exe, *args],
                                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                env={**os.environ, 'LC_ALL': 'C'}, start_new_session=True)
        try:
            proc.wait(timeout=timeout)
        except BaseException:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            raise
        size = log.tell()
        if size > 32 * 1024 * 1024:
            raise ValueError('debugger transcript exceeded 32 MiB')
        log.seek(0)
        text = log.read().decode('utf-8', errors='replace')
    if 'CDB_LIMIT\n' in text:
        raise ValueError('maximum number of stops exceeded; choose fewer lines or increase --max-stops')
    if 'CDB_TRANSITION_LIMIT\n' in text:
        raise ValueError('native activation count exceeds the trace limit')
    if proc.returncode:
        raise ValueError('native capture failed: ' + text[-600:])
    return text


def encode_observations(text, source, watches, controls, functions):
    payload = bytearray(b'CDBT\x01\0\0\0\0')
    count = 0
    def emit(kind, thread, frame, line, name='', value='', file=source):
        nonlocal count
        body = bytearray(struct.pack('<B6I', kind, thread, frame, 0, 0, line, 1))
        for field in (str(file), name, value):
            raw = field.encode()
            if len(raw) > 1048576:
                raise ValueError('field exceeds the CDBT limit')
            body += struct.pack('<I', len(raw)) + raw
        if count >= 262144 or len(payload) + len(body) > 16777216:
            raise ValueError('recording exceeds CDBT limits')
        payload.extend(body)
        count += 1

    threads = {}
    frames = {}
    frame_count = 0
    snapshots = 0
    active = None
    status = None
    for row in text.splitlines():
        start = re.fullmatch(r'CDB_STOP ([1-9]\d*) ([1-9]\d*)', row)
        transition = re.fullmatch(r'CDB_ACT ([1-9]\d*) (\d+)', row)
        if transition:
            tid, index = map(int, transition.groups())
            if index >= len(controls) or active is not None or status is not None:
                raise ValueError('unexpected native activation record')
            thread = threads.setdefault(tid, len(threads) + 1)
            stack_frames = frames.setdefault(thread, [])
            _, fn, action = controls[index]
            if action == 'enter':
                frame_count += 1
                stack_frames.append((fn, frame_count))
                emit(1, thread, frame_count, 1, fn, file='<native function entry>')
            else:
                if not stack_frames or stack_frames[-1][0] != fn:
                    raise ValueError('native return does not match its observed entry')
                _, frame = stack_frames.pop()
                emit(2, thread, frame, 1, fn, file='<native function return>')
        elif start:
            if active is not None or status is not None:
                raise ValueError('invalid nested native stop')
            tid, line = map(int, start.groups())
            if line not in watches:
                raise ValueError('unknown native site')
            active = (threads.setdefault(tid, len(threads) + 1), line)
            stack, words = [], []
        elif active:
            if row.startswith('#'):
                if not re.match(r'^#' + str(len(stack)) + r'\s+', row) or len(stack) >= 16:
                    raise ValueError('invalid native backtrace')
                stack.append(re.sub(r'^#\d+\s+', '', row))
            elif row.startswith('CDB_WORD'):
                word = re.fullmatch(r'CDB_WORD (\d+) (0x[0-9a-f]+)', row)
                if not word or int(word[1]) != len(words):
                    raise ValueError('invalid native observation')
                words.append(word[2])
            elif row == 'CDB_END':
                thread, line = active
                if not stack or len(words) != len(watches[line]):
                    raise ValueError('incomplete native stop')
                snapshots += 1
                if functions:
                    current = frames.get(thread)
                    if not current or current[-1][0] != functions[line]:
                        raise ValueError('source stop outside its observed invocation')
                    frame = current[-1][1]
                else:
                    # Legacy companions expose only snapshots; never infer a
                    # call lifetime from matching stack addresses or names.
                    frame = snapshots
                    emit(1, thread, frame, line, 'native stop', stack[0])
                for name, value in zip(watches[line], words):
                    emit(3, thread, frame, line, name, value)
                emit(3, thread, frame, line, '[native stack]', '\n'.join(stack))
                emit(10, thread, frame, line, 'native source stop')
                if not functions:
                    emit(2, thread, frame, line)
                active = None
        elif row.startswith('CDB_EXIT '):
            if status is not None:
                raise ValueError('duplicate process exit')
            status = int(row.split()[1])
    if any(frames.values()):
        raise ValueError('native execution ended before an observed invocation returned')
    if active is not None or status is None or not snapshots:
        raise ValueError('run did not reach a selected site and terminate with a recorded exit')
    struct.pack_into('<I', payload, 5, count)
    return payload, snapshots, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cdb', default=shutil.which('cdb'), required=not shutil.which('cdb'))
    parser.add_argument('--line', type=int, action='append')
    parser.add_argument('--max-stops', type=int, default=1024)
    parser.add_argument('--timeout', type=int, default=60)
    parser.add_argument('-o', '--output', type=Path, required=True)
    parser.add_argument('executable', type=Path)
    parser.add_argument('args', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not 1 <= args.max_stops <= 16384 or args.timeout <= 0:
        raise ValueError('expected 1..16384 stops and a positive timeout')
    exe = args.executable.resolve(strict=True)
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError('choose a fresh output path')
    source, locations, watches, controls, functions = selected_stops(exe, args.line)
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        directory = Path(td)
        script = debugger_script(locations, watches, args.max_stops, controls)
        text = capture(exe, args.args, directory, script, args.timeout)
        data, stops, status = encode_observations(text, source, watches, controls, functions)
        trace = directory / 'observed.cdbt'
        trace.write_bytes(data)
        subprocess.run([args.cdb, 'verify', trace], check=True)
        os.link(trace, output)
        print(f'{stops} native snapshots, program exit status {status}: {output}')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit('cdb native capture: ' + str(error))
