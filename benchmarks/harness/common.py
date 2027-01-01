# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Shared paths, host identification and immutable measurement storage."""
import gzip
import hashlib
import json
import os
import platform
import shutil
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


# Keep the pinned v1.0.0 bootstrap untouched. All benchmark subprocesses inherit
# the absolute SDK selection, including ones launched in a fresh build tree.
def selected_sdk():
    explicit = os.environ.get('CLYTH_BENCH_SDK')
    if explicit:
        path = Path(explicit)
        if not path.is_absolute():
            raise ValueError('CLYTH_BENCH_SDK must be an absolute SDK directory')
        return path.resolve()
    local = ROOT / 'dist/clyth-1.1.0'
    if local.is_dir():
        return local
    found = shutil.which('clythc')
    return Path(found).absolute().parents[1] if found else None


SDK = selected_sdk()
COMPILER = SDK / 'bin/clythc' if SDK else Path('clythc')


def benchmark_release():
    if not SDK or not COMPILER.is_file() or not (SDK/'share/clyth/stdlib/modules.json').is_file():
        raise ValueError('Run ./build.sh, install the complete v1.1.0 SDK or set CLYTH_BENCH_SDK to its extracted directory')
    release = COMPILER.resolve(strict=True).parents[1]
    receipt = json.loads((release/'bootstrap-receipt.json').read_bytes())
    if (not release.is_relative_to(SDK.resolve()/'lib/clyth/releases')
            or receipt.get('release') != 'v1.1.0' or receipt.get('status') != 'stable'
            or not receipt.get('converged')
            or receipt['frontendSha256'] != digest(release/'libexec/frontend')
            or subprocess.check_output([COMPILER, '--version'], text=True).strip() != 'Clyth v1.1.0'):
        raise ValueError('expected a converged Clyth v1.1.0 Linux SDK with matching frontend')
    return release


def bundled_http_inputs():
    lib = SDK/'share/clyth/stdlib'
    files = [lib/'modules.json', lib/'module-order.tsv']
    # Follow the shipped dependency graph, including transport changes.
    installed = {row['name']: row for row in json.loads(files[0].read_bytes())}
    pending = ['clyth-http']
    seen = set()
    while pending:
        package = pending.pop()
        if package in seen:
            continue
        seen.add(package)
        if package not in installed or Path(package).name != package or package in ('.','..'):
            raise ValueError(f'Missing SDK module {package!r}')
        for dependency in installed[package]['dependencies']:
            name, version = dependency.rsplit('@', 1)
            if installed.get(name, {}).get('version') != version:
                raise ValueError(f'Missing SDK dependency {dependency}')
            pending.append(name)
        folder = lib/'modules'/package
        files.extend([lib/'compiled'/(package+'.cmod'), folder/'package.json', folder/'sources.txt'])
        files.extend(folder/f for f in (folder/'sources.txt').read_text().splitlines() if f)
    return {str(p.relative_to(SDK)): digest(p) for p in files}


def adapt_http_imports(source, out):
    """Use the same handler and event loop with the consolidated HTTP module."""
    adapted = out/source.name
    code = source.read_bytes()
    imports = b'import h2wire\n' + (b'import web\n' if b'import web\n' in code else b'')
    if code.count(imports) != 1:
        raise ValueError('unexpected HTTP application imports')
    adapted.write_bytes(code.replace(imports, b'import clyth-http\n'))
    return adapted
