# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build immutable, directly importable SDK modules and the native CLI."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from canonical_tools import unpack

HERE = Path(__file__).resolve().parent


def integrate(sdk: Path):
    def splice(file, marker, replacement):
        path = sdk / file
        source = path.read_text()
        if source.count(marker) != 1:
            raise ValueError(f"unexpected {file} while adding stdlib discovery")
        path.write_text(source.replace(marker, replacement))
    shutil.copyfile(HERE / 'stdlib-imports.sh', sdk / 'libexec/stdlib-imports.sh')
    shutil.copyfile(HERE / "cdb/debug-driver.sh", sdk / "libexec/debug-driver.sh")
    splice('bin/clythc', 'compiler="$sdk/libexec/clythc-core"',
           '''compiler="$sdk/libexec/clythc-core"
export CLYTH_INTERNAL_STDLIB=1
if [[ "${1:-}" == build ]]; then
    for option in "${@:2}"; do
        if [[ "$option" == --debug ]]; then
            source "$sdk/libexec/debug-driver.sh"
            exit 2
        fi
    done
fi''')
    splice('libexec/locked-build.py', '    if skip:\n        os.execv',
           '    if skip:\n        os.environ.pop("CLYTH_INTERNAL_STDLIB", None)\n        os.execv')
    # Reuse exact SDK identities in legacy external locks. A different
    # package must not shadow the SDK in a dependent compilation.
    splice('libexec/locked-build.py', '        bindings = {}', '''        library = Path(compiler).resolve().parents[5] / "share/clyth/stdlib"
        for module in json.loads((library / "modules.json").read_bytes()):
            key = module["name"]
            if key not in packages:
                continue
            expected = [key + "@" + module["version"], module["sourceBlake2b256"],
                        module["noticesBlake2b256"], ",".join(module["dependencies"]) or "-"]
            if next(row[:4] for row in rows if row[0].split("@")[0] == key) != expected:
                raise ValueError("project dependency conflicts with standard library module " + key)
            included = set(included) - {key}
        bindings = {}''')
    # The debug builder compares library IR against a fresh identical archive.
    splice('libexec/clythc-core', '[[ "$action" == build && -z "$llvm" ]]', '[[ ( "$action" == build || "$action" == build-module ) && -z "$llvm" ]]')
    splice('libexec/clythc-core', '  publish_with_notices "$work/module.cmod"', '  if [[ -n "$llvm" ]]; then mv -fT -- "$work/program.ll" "$llvm"; fi\n  publish_with_notices "$work/module.cmod"')
    marker = '# A source project can ship'
    splice('libexec/clythc-core', marker, '''if [[ "${CLYTH_INTERNAL_STDLIB:-0}" == 1 ]] && { (( ${#bindings[@]} )) || LC_ALL=C grep -Eq '(clyth-|c-)' "$source"; }; then
  source "$prefix/libexec/stdlib-imports.sh"
  resolve_stdlib
fi
''' + marker)
    marker = '        elif sys.argv[1] == "--install-target":'
    splice('libexec/target-library.py', marker, '''        elif sys.argv[1] == "--check-modules":
            features = set(json.loads(Path(sys.argv[2]).read_bytes()).get("runtimeFeatures", []))
            for row in Path(sys.argv[3]).read_text().splitlines():
                name, _, _, required = row.split("\\t")
                missing = sorted(set(required.split(",")) - {"-"} - features)
                if missing:
                    raise ValueError(name + " needs target runtime feature " + ", ".join(missing))
        elif sys.argv[1] == "--install-target":''')


def build_commands(prefix, sdk, work, target='x86_64-linux-musl'):
    compiler = sdk / 'bin/clythc'
    output = prefix / 'bin/clyth'
    ir = work / 'cli.ll'
    def run(*args):
        subprocess.run(args, cwd=work, check=True)
    run(compiler, 'build', HERE / 'stdlib-client.clyth', '--no-packages', '-o', sdk / 'libexec/stdlib-imports')
    run(compiler, 'build', HERE / 'clyth-cli.clyth', '--no-packages', '--emit-llvm', ir, '-o', output)
    # The ordinary runtime owns main and initializes ProcessControl. Rename
    # that symbol in a private object so the OS adapter receives argv intact.
    start = work / 'cli-start.o'
    run('llvm-objcopy' if target=='aarch64-linux-musl' else 'objcopy', '--redefine-sym', 'main=clyth_start', sdk / 'lib/platform.o', start)
    env = dict(os.environ, CLYTH_ZIG_TARGET=target, CLYTH_PRODUCTION_LTO='off',
               ZIG_GLOBAL_CACHE_DIR=str(work / 'zig-global'), ZIG_LOCAL_CACHE_DIR=str(work / 'zig-local'))
    subprocess.run([sdk / 'libexec/zig-c.sh', '-g0', '-s', '-Wno-override-module', '-Wl,--gc-sections',
                    ir, start, sdk / 'lib/standard.o', HERE / 'cli-exec.c', sdk / 'lib/allocator.o',
                    '-o', output], cwd=work, check=True, env=env)
    run(sdk / 'libexec/audit_no_gnu_abi.sh', output)


def build_modules(share, sdk, store, work):
    root = share / "stdlib"
    rows = json.loads((root / "modules.json").read_bytes())
    names = {r["name"]:r for r in rows}
    if len(names) != len(rows) or any(not re.fullmatch(r'(?:clyth|c)-[a-z][a-z0-9-]*', n) for n in names):
        raise ValueError("invalid SDK module inventory")
    registry = json.loads((store / "clyth-repo-store.json").read_bytes())["packages"]
    for row in registry:
        if row["name"] not in names:
            continue
        facts = dict(row)
        for kind in ("source", "notices"):
            data = (store / "objects" / row[kind + "Blake2b256"]).read_bytes()
            facts[kind + "Sha256"] = hashlib.sha256(data).hexdigest()
        if any(facts.get(k) != v for k, v in names[row["name"]].items()):
            raise ValueError("collection and registry disagree on " + row["name"])
    sources = unpack(store, root / 'modules', set(names))
    out = root / "compiled"
    out.mkdir()
    order, closures = [], {}
    def visit(name, ancestors):
        if name in closures:
            return
        if name in ancestors:
            raise ValueError("cyclic standard library dependency")
        needed = set()
        for spec in names[name]["dependencies"]:
            dep, version = spec.split("@")
            if version != names[dep]["version"]:
                raise ValueError("incompatible bundled dependency " + spec)
            visit(dep, ancestors | {name})
            needed.update(closures[dep])
            needed.add(dep)
        deps = [d for d in closures if d in needed]
        flags = [v for d in deps for v in ('--module', f'{d}={out}/{d}.cmod')]
        archive = out / (name + '.cmod')
        subprocess.run([sdk / 'bin/clythc', 'build-module', sources[name], '--no-packages',
                        '--name', name, *flags, '-o', archive], cwd=work, check=True)
        features = json.loads((sources[name] / 'package.json').read_bytes()).get('requiredRuntimeFeatures', [])
        order.append('\t'.join([name, ','.join(deps) or '-', hashlib.sha256(archive.read_bytes()).hexdigest(),
                                ','.join(features) or '-']))
        closures[name] = needed
    for name in sorted(names):
        visit(name, set())
    (root / "module-order.tsv").write_text('\n'.join(order) + '\n')
    provider_notices(root, sdk)


def provider_notices(root, sdk):
    """Carry the C dispatcher's upstream credits without importing another API."""
    # A single C object implements the EVP and c-crypto entry points. Its
    # runtime operation selector can keep Mbed TLS and Monocypher code in an
    # EVP-only binary. Cover that case and every transitive SDK consumer.
    sources = root / 'modules'
    primitive = sources / 'c-crypto/ExternalLicenses.json'
    if not primitive.exists():
        return
    for path in (root / 'compiled').glob('*.cmod.licenses.json'):
        doc = json.loads(path.read_bytes())
        if any(c['id'].startswith('c-openssl@') for c in doc['components']):
            subprocess.run([sys.executable, '-I', '-B', sdk / 'libexec/notices.py',
                            path, path, primitive], check=True)
