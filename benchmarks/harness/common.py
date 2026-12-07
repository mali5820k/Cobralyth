# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Shared paths, host identification and immutable measurement storage."""
import gzip
import hashlib
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / 'benchmarks'
RESULTS = Path(os.environ.get('CLYTH_BENCH_RESULTS', BENCH / 'results'))
WORK = ROOT / '.build/bench-platform'
CONFIG = json.loads((BENCH/'configs/idiomatic.json').read_text())
LANGS = ('clyth', 'c', 'cpp', 'rust', 'go', 'java', 'csharp', 'csharp-aot', 'javascript')


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()


def save_raw(data):
    payload = encode(data)
    identity = hashlib.sha256(payload).hexdigest()
    dest = RESULTS/'raw'/(identity+'.json.gz')
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        # Only publish a fully flushed compressed stream; concurrent writers
        # of the same measurement can safely race the exclusive link.
        with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.raw-', delete=False) as f:
            pending = Path(f.name)
            try:
                f.write(gzip.compress(payload, mtime=0))
                f.flush()
                os.fsync(f.fileno())
                try:
                    os.link(pending, dest)
                except FileExistsError:
                    pass
            finally:
                pending.unlink(missing_ok=True)
    if gzip.decompress(dest.read_bytes()) != payload:
        raise ValueError('raw measurement digest collision')
    print('stored', dest)
    return dest


def environment():
    env = os.environ.copy()
    for name, folder in {'TMPDIR':'tmp','GOCACHE':'go','GOPATH':'gopath','DOTNET_CLI_HOME':'dotnet',
                         'NUGET_PACKAGES':'nuget','ZIG_GLOBAL_CACHE_DIR':'zig-global','ZIG_LOCAL_CACHE_DIR':'zig-local'}.items():
        path = WORK/folder
        path.mkdir(parents=True, exist_ok=True)
        env[name] = str(path)
    env.update(DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_NOLOGO='1', DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1',
               DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1', GOTOOLCHAIN='local', CGO_ENABLED='0', GOENV='off', GOPROXY='off',
               GOPATH=str(WORK/'gopath'), GOTELEMETRY='off', CLYTH_PRODUCTION_LTO='off', LC_ALL='C')
    return env


def host():
    cpu = Path('/proc/cpuinfo').read_text().splitlines()
    return dict(cpu=next(x.partition(':')[2].strip() for x in cpu if x.startswith('model name')),
                arch=platform.machine(), kernel=platform.release(), os=platform.freedesktop_os_release()['PRETTY_NAME'],
                memory_kib=int(Path('/proc/meminfo').read_text().splitlines()[0].split()[1]),
                affinity=sorted(os.sched_getaffinity(0)))


def languages(selection):
    names = selection.split(',') if selection else list(LANGS)
    if len(set(names))!=len(names) or set(names)-set(LANGS):
        raise ValueError(f'expected unique language IDs from {LANGS}')
    return names

def atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pending-', delete=False) as f:
        pending = Path(f.name)
        try:
            f.write(encode(data))
            f.flush()
            os.fsync(f.fileno())
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def active(label):
    path = os.environ.get('CLYTH_BENCH_ACTIVE')
    if path:
        Path(path).write_text(label)
