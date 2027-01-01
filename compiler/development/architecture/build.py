#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build an isolated compiler using the qualified SDK, with no seed bootstrap."""
import argparse
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AREA = ROOT / ".build/architecture"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def link_frontend(run, cc, lib, ir, output):
    text = ir.read_text()
    for symbol in ("clyth_trustedLength", "clyth_trustedByte"):
        text = text.replace("@" + symbol + "(", "@clyth_experimental_" + symbol.removeprefix("clyth_") + "(")
    adapted = ir.with_suffix(".target.ll")
    adapted.write_text(text)
    run(cc, "-g0", "-s", "-Wno-override-module", "-Wl,--gc-sections", adapted, HERE / "target-prelude.c",
        lib / "platform.o", lib / "standard.o", lib / "allocator.o", "-o", output)


def copy_frontend(destination):
    """Stage only the complete, ordered Clyth frontend in the checkout."""
    source = ROOT / "compiler/frontend"
    units = (source / "sources.txt").read_text().splitlines()
    if len(set(units)) != len(units) or set(units) != {p.name for p in source.glob("*.clyth")}:
        raise ValueError("compiler/frontend/sources.txt must list each frontend unit exactly once")
    destination.mkdir()
    for name in ["sources.txt", *units]:
        shutil.copy2(source / name, destination / name)


def successive_frontends(run, sdk, sources, work):
    active = sdk
    fingerprints = []
    for generation in (2, 3):
        output = work / f"selfhost-generation-{generation}"
        shutil.copytree(sdk, output, symlinks=True)
        ir = work / f"selfhost-generation-{generation}.ll"
        run(active / "bin/clythc", "emit-llvm", sources, "-o", ir)
        frontend = output / "libexec/frontend"
        link_frontend(run, output / "libexec/zig-c.sh", output / "lib", ir, frontend)
        fingerprints.append({"generation": generation, "llvm": digest(ir), "frontend": digest(frontend)})
        active = output
    write_json(work / "selfhost-generations.json", fingerprints)
    assert fingerprints[0]["llvm"] == fingerprints[1]["llvm"]
    assert fingerprints[0]["frontend"] == fingerprints[1]["frontend"]
    receipt = json.loads((sdk / "bootstrap-receipt.json").read_bytes())
    write_json(active / "bootstrap-receipt.json", {**receipt, "converged": True, "stages": fingerprints,
               "frontendSha256": digest(active / "libexec/frontend")})
    return active / "bin/clythc"


def compiler_plan_workload(run, rejects, exe, work):
    """Exercise the self-hosted frontend's real planPut across module boundaries."""
    folder = work / "compiler-plan-workload"
    folder.mkdir()
    implementation = (ROOT / "compiler/frontend/placement.clyth").read_text()
    plan_put = implementation[implementation.index("int32 planPut("):implementation.index("int32 storageIndex(")]
    source = folder / "plans.clyth"
    source.write_text("""module-semantics: copy-by-default
int32 dropCount=0;
struct Plan {
    Vector<int32> entries;
    void on_free() { dropCount=dropCount+1; }
}
int32 planDrops() { return dropCount; }
void put(view<Plan> owner,int32 index,int32 value) { planPut(owner.entries,index,value); }
view<Vector<int32>> entries(view<Plan> owner) {
    return owner.entries;
}
""" + plan_put)
    module = folder / "plans.cmod"
    run(exe, "build-module", source, "--name", "plans", "-o", module)
    bridge = folder / "bridge.clyth"
    bridge.write_text("""module-semantics: share-by-default
import plans
void update(view<Plan> owner,int32 index,int32 value) { put(owner,index,value); }
""")
    relay = folder / "plan_bridge.cmod"
    bindings = ("--module", f"plans={module}")
    run(exe, "build-module", bridge, "--name", "plan_bridge", *bindings, "-o", relay)
    bindings += ("--module", f"plan_bridge={relay}")
    program = """module-semantics: MODE
import plans
import plan_bridge
int32 exercise() {
    Plan owner=new Plan();
    Plan alias=BORROW owner;
    view<Vector<int32>> retained=entries(alias);
    int32 pass=0;
    while (pass<32) {
        int32 slot=0;
        while (slot<16384) {
            update(alias,slot,slot+pass);
            slot=slot+1;
        }
        pass=pass+1;
    }
    if (retained[0]!=31 || retained[16383]!=16414) { return 1; }
    Vector<int32> replacement=[7];
    owner.entries=replacement;
    view<Vector<int32>> fresh=entries(alias);
    if (fresh[0]!=7) { return 2; }
    return 0;
}
int32 main() { if (exercise()!=0 || planDrops()!=1) { return 3; } return 0; }
"""
    measurements = []
    for trial in range(3):
        for mode, borrow in (("copy-by-default", "view "), ("share-by-default", "")):
            app_source = folder / f"{mode}-{trial}.clyth"
            app = app_source.with_suffix("")
            code = program.replace("MODE", mode).replace("BORROW ", borrow)
            # Exercise the compiler's placement plan with all three declaration
            # forms across a real compiled, field-backed return boundary.
            if trial:
                code = code.replace("view<Vector<int32>> ", "Vector<int32> ")
                if mode == "copy-by-default":
                    code = code.replace("=entries(alias)", "=view entries(alias)")
            if trial == 2 and mode == "copy-by-default":
                code = code.replace("Plan alias=view owner;", "view<Plan> alias=owner;")
            app_source.write_text(code)
            start = time.perf_counter()
            run(exe, "build", app_source, *bindings, "-o", app)
            build = time.perf_counter() - start
            start = time.perf_counter()
            run(app)
            runtime = time.perf_counter() - start
            instructions = subprocess.check_output(["objcopy", "-O", "binary", "--only-section=.text", app, "/dev/stdout"])
            assert instructions
            code_hash = hashlib.sha256(instructions).hexdigest()
            if measurements:
                assert code_hash == measurements[0]["textSHA256"], (mode, trial)
            measurements.append({"mode": mode, "trial": trial, "buildSeconds": build, "runtimeSeconds": runtime,
                                 "textSHA256": code_hash})
            if trial==0:
                expired = app_source.with_stem(app_source.stem+"-expired")
                expired.write_text(code.replace("if (fresh[0]!=7)", "if (retained[0]!=7)"))
                rejects("CLY2101", "build", expired, *bindings, "-o", expired.with_suffix(""))
    write_json(folder / "measurements.json", measurements)


def install_capture_diagnostic(sdk):
    """Render captured-field evidence from Kite with the normal CLI/LSP record format."""
    renderer = sdk / "libexec/diagnostics.py"
    source = renderer.read_text()
    # In copy mode removing the view annotation can change the declaration
    # to an independent copy. In share mode it leaves exactly the same borrow.
    # Imported interfaces are read-only. Never offer edits in an archive.
    guard = "        if match:\n            def column(i):"
    assert source.count(guard) == 1
    source = source.replace(guard, """        mode = json.loads((work / 'target.json').read_bytes())['moduleSemantics']
        if mode == 'share-by-default':
            diagnostic['data']['hints'].append(
                'Use deepCopy() to request independent storage if the type supports it.')
        if match and mode == 'copy-by-default' and origin['uri'].startswith('file:'):
            def column(i):""")
    source = source.replace("'returned view outlives local backing',",
                            "'returned view outlives local backing. Return a view of a borrowed input or return an owned value instead.', "
                            "'Remove backing_from. Kite infers the backing from the returned view.', "
                            "'cannot prove which borrowed input keeps the result alive', ")
    roles = "copy-elided|token)"
    assert source.count(roles) == 1
    source = source.replace(roles,"copy-elided|capture-use|capture-bound|capture-end|token)")
    marker = "    elif 'loan-access' in witnesses:"
    assert source.count(marker) == 1
    renderer.write_text(source.replace(marker, """    elif {'capture-use', 'capture-bound', 'capture-end'} <= witnesses.keys():
        field = excerpt(witnesses['capture-use'], sources)
        diagnostic.update(witnesses['capture-use'], code='CLY2101',
            message=f"This record contains an expired view in '{field}'.",
            relatedInformation=[{'location': witnesses['capture-bound'], 'message': 'This record acquired the view here.'},
                                {'location': witnesses['capture-end'], 'message': 'This operation can end the backing lifetime.'}],
            data={'hints': ['Read the field while its original backing is live, or take a fresh view after the change.']})
""" + marker))


def install_driver(sdk):
    install_capture_diagnostic(sdk)
    renderer = sdk / "libexec/diagnostics.py"
    diagnostics = renderer.read_text()
    code = "'CLY3103','CLY3301']"
    anchor = '        suppressed ='
    assert diagnostics.count(code) == 1 and diagnostics.count(anchor) == 1
    diagnostics = diagnostics.replace(code, "'CLY3103','CLY3301','CLY3302','CLY3303']")
    diagnostics = diagnostics.replace('capture-end|token)', 'capture-end|view-cycle|token)')
    diagnostics = diagnostics.replace("elif role in ('lookup-fusion',", """elif role == 'view-cycle':
                        result['diagnostics'].append(dict(point, severity=2, code='CLY3303', source='clythc',
                            message='This link closes a cycle of views. Each node still needs a live owner.'))
                    elif role in ('lookup-fusion',""")
    if 'capture-end|view-cycle|token)' not in diagnostics:
        raise ValueError('missing diagnostic role for view cycles')
    diagnostics = diagnostics.replace(anchor, r'''        # The module receipt already resolves project inheritance and overrides.
        # Never infer the caller's policy from a compiled dependency.
        if json.loads((work / 'target.json').read_bytes())['moduleSemantics'] == 'share-by-default':
            uri, data = segments[count]
            for location, contents in segments[count:]:
                match = re.match(rb'(?:(?:[ \t]*(?://[^\r\n]*)?\r?\n))*[ \t]*(module-semantics:[ \t]*share-by-default)', contents)
                if match:
                    uri, data = location, contents
                    break
            start, end = match.span(1) if match else (0, 0)
            value['diagnostics'].append(dict(
                uri=uri, range=dict(start=position(data, start), end=position(data, end)),
                source='clythc', severity=2, code='CLY3302',
                message='SHARE-BY-DEFAULT MODE IS EXPERIMENTAL'))
''' + anchor)
    old = "'release': prefix.name,"
    assert diagnostics.count(old) == 1
    renderer.write_text(diagnostics.replace("'languageVersion': '1.0.0'", "'languageVersion': '1.1.0'").replace(old, """'release': 'v1.1.0', 'releaseStatus': 'stable',
                 'compilerRevision': 1, 'moduleSemanticConfigurations': ['copy-by-default','share-by-default'],
                 'defaultTarget': json.loads((prefix/'target-library.json').read_bytes()),
                 'defaultTargetManifestSha256': hashlib.sha256((prefix/'target-library.json').read_bytes()).hexdigest(),"""))
    source = (ROOT / "compiler/cli/clythc").read_text()

    def replace(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError("experimental driver anchor changed: " + old)
        source = source.replace(old, new)

    replace("usage() { printf 'usage: clythc build SOURCE",
            "usage() { printf 'usage: clythc new PROJECT\\n       clythc install-stdlib MANIFEST SHA256\\n       clythc build SOURCE")
    replace("printf 'Clyth V1.0.0\\n'", "printf 'Clyth v1.1.0\\n'")
    replace('[[ $# -ge 2 ]] || usage', '''if [[ "${1-}" == install-stdlib ]]; then
  [[ $# == 3 ]] || usage
  exec python3 -I -B "$prefix/libexec/target-library.py" --install-target "$prefix" "$2" "$3"
fi
if [[ "${1-}" == new ]]; then
  [[ $# == 2 && -n "$2" ]] || usage
  exec python3 -I -B "$prefix/libexec/target-library.py" --new-project "$2"
fi
[[ $# -ge 2 ]] || usage''')
    replace('[[ -f "$source" || -f "$source/sources.txt" ||',
            '[[ -f "$source" || -f "$source/sources.txt" || -f "$source/project.json" ||')
    replace('  declare -A seen=()\n  while IFS=', '''  declare -A seen=()
  source_manifest="$source/sources.txt"
  if [[ ! -f "$source_manifest" ]]; then
    source_manifest="$work/project-entry"
    python3 -I -B "$prefix/libexec/target-library.py" --project-entry "$source" > "$source_manifest"
  fi
  while IFS=''')
    replace('  done < "$source/sources.txt"', '  done < "$source_manifest"')
    replace("output=''; llvm='';", "target_manifest=''; output=''; llvm='';")
    replace('    --module) bindings', '    --target-library) target_manifest="$(realpath -e -- "$2")" ;;\n    --module) bindings')
    replace('source_notices=()\n', '''unset CLYTH_EXPERIMENTAL_PRELUDE
target_key="$(python3 -I -B "$prefix/libexec/target-library.py" "$prefix" "$work" "$target_manifest" "$source")"
export CLYTH_EXPERIMENTAL_PRELUDE="$work/prelude"
mapfile -t frontend_flags < "$work/frontend-flags"
source_notices=()
if [[ -f "$work/target-licenses.json" ]]; then source_notices+=("$work/target-licenses.json"); fi
''')
    frontend_anchor = '"$prefix/libexec/frontend" < "$work/units"'
    if source.count(frontend_anchor) != 2:
        raise ValueError("expected normal and diagnostic frontend invocations")
    source = source.replace(frontend_anchor, '"$prefix/libexec/frontend" "${frontend_flags[@]}" < "$work/units"')
    replace('  source_paths+=("$original")\nfi', """  source_paths+=("$original")
  python3 -I -B "$prefix/libexec/target-library.py" --normalize-module "$source" "$work/configured.clyth" "$work/explicit-mode"
  source="$work/configured.clyth"
fi""")
    replace('    cat -- "$path" >> "$work/module.clyth";', """    python3 -I -B "$prefix/libexec/target-library.py" --normalize-module "$path" "$work/configured.clyth" "$work/explicit-mode"
    cat -- "$work/configured.clyth" >> "$work/module.clyth";""")
    replace('abi="$(cat "$prefix/libexec/frontend" "$prefix/lib/platform.o" "$prefix/lib/standard.o" | sha256sum | cut -d\' \' -f1)"',
            'abi="$target_key"')
    replace('abi=""\n', '''local_mode="$(python3 -I -B "$prefix/libexec/target-library.py" --module-mode "$original" "$work" "$output" "$llvm" "$notice" "$output.target.json")"
unit_modes=()
abi=""
''')
    replace('read -r tag compiled identity api_digest object_digest',
            'read -r tag compiled identity api_digest object_digest imported_mode')
    replace('clyth-module-v1 &&', 'clyth-module-target-v2 && ( "$imported_mode" == C || "$imported_mode" == S ) &&')
    replace('sha256sum "$mod.source" |', """{ printf '%s\\n' "$imported_mode"; cat -- "$mod.source"; } | sha256sum |""")
    replace('sha256sum "$source" |', """{ printf '%s\\n' "$local_mode"; cat -- "$source"; } | sha256sum |""")
    replace('sources+=("$mod.source");', 'sources+=("$mod.source"); unit_modes+=("$imported_mode");')
    replace('names+=("$unit"); sources+=("$source")', 'names+=("$unit"); sources+=("$source"); unit_modes+=("$local_mode")')
    replace("""    printf '%s %d\\n' "${names[$i]}" "$((bytes + 1))" """.rstrip(),
            """    printf '%s %d %s\\n' "${names[$i]}" "$((bytes + 1))" "${unit_modes[$i]}" """.rstrip())
    replace('} > "$work/units"\nstatus=0', '''} > "$work/units"
if [[ "$action" == build || "$action" == build-module ]]; then
  python3 -I -B "$prefix/libexec/target-library.py" --semantic-receipt "$work" "${archives[@]}"
fi
status=0''')
    replace("printf 'clyth-module-v1 %s %s %s %s\\n'", "printf 'clyth-module-target-v2 %s %s %s %s %s\\n'")
    replace("""cut -d' ' -f1)"\n    for dep in """, """cut -d' ' -f1)" "$local_mode"\n    for dep in """)
    replace('"$prefix/lib/standard.o" "${objects[@]}"', '"$work/native.o" "${objects[@]}" "$prefix/lib/openssl/libclythssl.a" "$prefix/lib/openssl/libssl.a" "$prefix/lib/openssl/libcrypto.a"')
    replace('source_notices=()', 'source_notices=("$prefix/lib/openssl/openssl.json")')
    replace('  [[ "$path" != "$output" &&', '  [[ "$path" != "$output.target.json" && "$path" != "$output" &&')
    replace('publish_with_notices() {', '''publish_with_notices() {
  [[ "$llvm" != "$output.target.json" && ! -d "$output.target.json" ]] || usage
  [[ ! -L "$output.target.json" ]] || usage''')
    replace('  mv -fT -- "$artifact" "$output"', 
            '  cp -- "$work/target.json" "$output.target.json"\n  mv -fT -- "$artifact" "$output"')
    # Module declarations, bindings and recorded cmod dependencies must
    # accept exactly the same names as the frame reader and import lexer.
    module_pattern = '^[A-Za-z_][A-Za-z_0-9]*$'
    if source.count(module_pattern) != 3:
        raise ValueError("module validation changed")
    source = source.replace(module_pattern, '^[A-Za-z_][A-Za-z_0-9]*(-[A-Za-z_0-9]+)*$')
    source = source.replace('if [[ "$name" == json ]]; then',
        'if [[ "$name" == clyth-stdlib ]]; then echo "clyth-stdlib is the selected target" >&2; exit 1; fi\n  if [[ "$name" == json ]]; then')
    replace('unit="${module_name:-application}"', '[[ "$module_name" != clyth-stdlib ]] || { echo "clyth-stdlib is the selected target" >&2; exit 1; }\nunit="${module_name:-application}"')
    replace('  cp -- "$source" "$work/interface.clyth"', '')
    replace('  {\n    printf \'clyth-module-target-v2',
            '  python3 -I -B "$prefix/libexec/target-library.py" --write-interface "$source" "$work/program.ll" "$work/interface.clyth"\n  {\n    printf \'clyth-module-target-v2')
    replace('cat -- "$source"; } | sha256sum', 'cat -- "$work/interface.clyth"; } | sha256sum')
    replace('"$2" == CLY3301 ]]', '"$2" == CLY3301 || "$2" == CLY3302 || "$2" == CLY3303 ]]')
    replace('  if (( status )); then exit "$status"; fi\nfi', r'''  if (( status )); then exit "$status"; fi
else
  # Diagnostic builds emit the same warnings with source locations.
  if [[ "$local_mode" == S ]]; then
    printf '%s\n' 'warning[CLY3302]: SHARE-BY-DEFAULT MODE IS EXPERIMENTAL' >&2
  fi
  if LC_ALL=C grep -q '^;!clyth-diagnostic view-cycle ' "$work/program.ll"; then
    printf '%s\n' 'warning[CLY3303]: This link closes a cycle of views. Each node still needs a live owner.' >&2
  fi
fi''')
    core = sdk / "libexec/clythc-core"
    core.write_text(source)
    core.chmod(0o755)
    distribution = ROOT / "compiler/distribution"
    # Keep the released package verifier and graph traversal for rev2. All
    # packages in a build specialize against the application's selected prelude.
    locked = (distribution / "locked-build.py").read_text()
    before = "        bindings = {}"
    after = '''        import json
        selector = Path(compiler).parent / "target-library.py"
        target = subprocess.check_output([sys.executable, "-I", "-B", selector,
            "--package-target", Path(compiler).parents[1], source, *args], text=True).rstrip("\\n")
        target_flags = ["--target-library", target]
        package_target = json.loads(Path(target).read_bytes())
        candidates = set(included)
        if unit:
            candidates.add(unit)
        for name in sorted(candidates):
            metadata = json.loads((packages[name] / "package.json").read_bytes())
            requires = metadata.get("requiredRuntimeFeatures", [])
            if not isinstance(requires, list) or any(not isinstance(f, str) for f in requires):
                raise ValueError(f"invalid requiredRuntimeFeatures in locked package {name}")
            missing = sorted(set(requires) - set(package_target.get("runtimeFeatures", [])))
            if missing:
                raise ValueError(f"locked package {name} needs target runtime feature " + ", ".join(missing))
            if metadata.get("kind") == "target-library":
                if package_target["implementation"] != name or package_target["version"] != metadata["version"]:
                    raise ValueError(f"locked target library {name} differs from the selected SDK target")
                inventory = (packages[name] / "sources.txt").read_text().splitlines()
                prelude = b"\\n".join((packages[name] / path).read_bytes() for path in inventory)
                if hashlib.sha256(prelude).hexdigest() != package_target["prelude"]:
                    raise ValueError(f"locked target library {name} has different Clyth sources")
                included = set(included) - {name}
        if unit and json.loads((packages[unit] / "package.json").read_bytes()).get("kind") == "target-library":
            raise ValueError("a target library is selected with Build.StandardLibrary or --target-library")
        bindings = {}'''
    assert locked.count(before) == 1
    locked = locked.replace(before, after)
    before = "'--name', name, *flags, '-o', module"
    assert locked.count(before) == 1
    locked = locked.replace(before, "'--name', name, *target_flags, *flags, '-o', module")
    locked = locked.replace("    store = selected.get(", """    if not client:
        raise ValueError("locked packages require the SDK's clythp or a clythp executable on PATH")
    store = selected.get(""")
    (sdk / "libexec/locked-build.py").write_text(locked)
    wrapper = (distribution / "package-driver.sh").read_text()
    begin = wrapper.index("private=$(dirname")
    end = wrapper.index("if (( $# < 2 ));", begin)
    wrapper = wrapper[:begin] + 'compiler="$sdk/libexec/clythc-core"\n' + wrapper[end:]
    before = 'exec python3 -I -B "$private/locked-build.py" "$compiler" "$private/clythp/bin/clythp" "$@"'
    assert wrapper.count(before) == 1
    wrapper = wrapper.replace(before, '''client="$sdk/bin/clythp"
if [[ ! -x "$client" ]]; then client="$(command -v clythp || true)"; fi
exec python3 -I -B "$sdk/libexec/locked-build.py" "$compiler" "$client" "$@"''')
    (sdk / "bin/clythc").write_text(wrapper)


def backing_probes(run, rejects, exe, cc, work, manifest):
    source = work / "windows.clyth"
    original = (HERE / "bounded-buffer.clyth").read_text().split("int32 main()", 1)[0]
    source.write_text(original + """
BoundedBytes subview(view<Vector<uint8>> owner, view<Vector<uint8>> scratch) {
    return new BoundedBytes(owner,1,2);
}
""")
    module = work / "windows.cmod"
    run(exe, "build-module", source, "--name", "windows", "-o", module)
    relay_source = work / "window-relay.clyth"
    relay_source.write_text("""import windows
BoundedBytes forwards(view<Vector<uint8>> owner, view<Vector<uint8>> scratch) {
    return subview(owner,scratch);
}
""")
    relay = work / "window_relay.cmod"
    run(exe, "build-module", relay_source, "--name", "window_relay", "-o", relay, "--module", f"windows={module}")
    app = work / "window-app.clyth"
    out = work / "window-app"
    args = ("build", app, "--module", f"windows={module}", "--module", f"window_relay={relay}", "-o", out)
    app.write_text("""import windows
import window_relay
int32 main() {
    Vector<uint8> owner=[0,52,18,0];
    Vector<uint8> scratch=[1,2,3,4];
    BoundedBytes part=forwards(owner,scratch);
    scratch=null;
    return part.readLE16(0)-4660;
}
""")
    run(exe, *args)
    run(out)
    app.write_text(app.read_text().replace("scratch=null;", "owner=null;"))
    rejects("record contains an expired view", *args)
    program = """import windows
import window_relay
int32 main() {
    if (monotonicNanos()%2==0) {
        Vector<uint8> owner=[0,52,18,0];
        Vector<uint8> scratch=[1,2,3,4];
        BoundedBytes part=forwards(owner,scratch);
        BoundedBytes copied=part;
        ACTION
        return copied.readLE16(0)-4660;
    }
    return 0;
}
"""
    for action in ("scratch=null;", "scratch=[5,6];"):
        app.write_text(program.replace("ACTION", action))
        run(exe, *args)
        run(out)
    for action in ("owner=null;", "owner=[5,6];"):
        app.write_text(program.replace("ACTION", action))
        rejects("record contains an expired view", *args)

    app.write_text("""int32 main() {
    Vector<uint8> owner=[1];
    if (monotonicNanos()%2==0) { owner=null; }
    return cast<int32>(owner[0]);
}
""")
    rejects("conditional owner release requires a terminal literal return", "build", app, "-o", out)

    # A dependent .cmod retains the digest of the exact imported interface
    # and native code. Changing the contract and its valid implementation
    # requires rebuilding the forwarding module.
    old = source.read_text()
    revised = old.replace(
        "new BoundedBytes(owner,1,2)", "new BoundedBytes(scratch,1,2)")
    source.write_text(revised)
    run(exe, "build-module", source, "--name", "windows", "-o", module)
    app.write_text(program.replace("ACTION", "scratch=null;"))
    rejects("Missing or mismatched dependency of window_relay", *args)
    run(exe, "build-module", relay_source,
            "--name", "window_relay", "-o", relay, "--module", f"windows={module}")
    rejects("record contains an expired view", *args)
    source.write_text(old)
    run(exe, "build-module", source, "--name", "windows", "-o", module)
    run(exe, "build-module", relay_source, "--name", "window_relay", "-o", relay, "--module", f"windows={module}")
    run(exe, *args)
    run(out)

    source.write_text(old.replace("return new BoundedBytes(owner,1,2)", "backing_from owner; return new BoundedBytes(owner,1,2)"))
    rejects("Remove backing_from", "build-module", source, "--name", "windows", "-o", module)
    source.write_text(original + """
BoundedBytes escapes(view<Vector<uint8>> owner) {
    Vector<uint8> local=[0,52,18];
    return new BoundedBytes(local,1,2);
}
""")
    rejects("returned view outlives local backing", "build-module", source, "--name", "windows", "-o", module)

    link = work / "mapped-provider.o"
    module = work / "mapped.cmod"
    selection = ("--target-library", manifest)
    run(exe, "build-module", HERE / "mapped-buffer.clyth", "--name", "mapped", "-o", module, *selection)
    args = ("build", app, "--module", f"mapped={module}", "--link-object", link, "-o", out, *selection)
    app.write_text("""import mapped
int32 main() {
    DMABuffer owner=new DMABuffer();
    MappedBytes bytes=mappedSubview(owner,1,2);
    if (bytes.read(0)!=52 || bytes.read(1)!=18) { return 1; }
    try { return bytes.read(2); } catch (MappedError.Bounds e) {}
    owner=null;
    return 0;
}
""")
    run(exe, *args)
    fd = os.memfd_create("clyth-architecture-probe", os.MFD_ALLOW_SEALING)
    try:
        os.write(fd, bytes([0,52,18,0]))
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK)
        subprocess.run([out], pass_fds=(fd,), env=os.environ | {"CLYTH_ARCH_MAPPING_FD": str(fd)}, check=True)
    finally:
        os.close(fd)
    app.write_text(app.read_text().replace("    owner=null;\n    return 0;",
                                          "    owner=null;\n    return bytes.read(0);"))
    rejects("record contains an expired view", *args)


def projected_probes(run, rejects, exe, work):
    source = work / "packets.clyth"
    source.write_text("""struct Packet {
    Vector<uint8> bytes;
    Vector<uint8> scratch;
    int32 status;
}
view<Vector<uint8>> payload(view<Packet> packet) {
    return packet.bytes;
}
""")
    module = work / "packets.cmod"
    compile_module = ("build-module", source, "--name", "packets", "-o", module)
    run(exe, *compile_module)
    app = work / "projected.clyth"
    out = work / "projected"
    args = ("build", app, "--module", f"packets={module}", "-o", out)
    program = """import packets
int32 main() {
    Packet packet=new Packet();
    packet.bytes=[23];
    packet.scratch=[9];
    view<Vector<uint8>> bytes=payload(packet);
    ACTION
    return cast<int32>(bytes[0])-23;
}
"""
    for action in ("packet.status=1;", "packet.scratch=[11];"):
        app.write_text(program.replace("ACTION", action))
        run(exe, *args)
        run(out)
    for action in ("packet.bytes=[17];", "packet=null;"):
        app.write_text(program.replace("ACTION", action))
        rejects("CLY2101", *args)
    original = source.read_text()
    source.write_text(original.replace("return packet.bytes;", "return packet.scratch;"))
    run(exe, *compile_module)
    app.write_text(program.replace("ACTION", "packet.scratch=[2];"))
    rejects("CLY2101", *args)
    source.write_text(original)


def arena_probes(run, rejects, exe, cc, work, manifest):
    source = HERE / "arena-buffer.clyth"
    module = work / "arena.cmod"
    selection = ("--target-library", manifest)
    run(exe, "build-module", source, "--name", "arena", "-o", module, *selection)
    provider = work / "arena-provider.o"
    run(cc, "-DCLYTH_ARENA_PROBE", "-c", HERE / "arena-provider.c", "-o", provider)
    app = work / "arena-app.clyth"
    out = work / "arena-app"
    args = ("build", app, "--module", f"arena={module}", "--link-object", provider, "-o", out, *selection)
    program = """import arena
int32 exercise(int32 mode,int32 count) {
    MemoryArena arena=new MemoryArena();
    ArenaBytes first=allocateBytes(arena,count,23);
    ArenaBytes second=allocateBytes(arena,count,5);
    view<ArenaBytes> readFirst=observeBytes(first);
    if (readFirst.read(0)+second.read(0)!=28) { return 1; }
    if (mode==1) { return 0; }
    if (mode==2) { raise ArenaError.Probe("test exceptional cleanup"); }
    if (mode==3) { ArenaBytes failed=allocateBytes(arena,-1,0); return 2; }
    if (readFirst.read(count-1)+second.read(count-1)!=0) { return 3; }
    return 0;
}
int32 main() {
    try { return exercise(MODE,COUNT); }
    catch (ArenaError.Probe e) { return MODE-2; }
    catch (ArenaError.Allocation e) { return MODE-3; }
}
"""
    for mode, count in ((0,8), (1,8), (2,8), (3,8), (0,12)):
        app.write_text(program.replace("MODE", str(mode)).replace("COUNT", str(count)))
        run(exe, *args)
        result = subprocess.run([out], capture_output=True, text=True, check=True)
        blocks = 1 if count == 8 else 2
        assert result.stderr == (f"arena acquired=1 reclaimed=1 blocks={blocks} "
                                 f"freed={blocks} reservations=2\n"), result.stderr
        (work / f"arena-exit-{mode}-{count}.txt").write_text(result.stderr)
    app.write_text("""import arena
bool rejectsAt(view<ArenaBytes> bytes,int32 offset,string expected) {
    try { int32 ignored=bytes.read(offset); }
    catch (ArenaError.Bounds e) { return e.message==expected; }
    return false;
}
int32 main() {
    MemoryArena arena=new MemoryArena();
    ArenaBytes bytes=allocateBytes(arena,8,23);
    ArenaBytes wide=new ArenaBytes(arena,2147483647,4);
    ArenaBytes malformed=new ArenaBytes(arena,7,4);
    if (!rejectsAt(bytes,-1,"byte offset outside arena view")) { return 1; }
    if (!rejectsAt(bytes,8,"byte offset outside arena view")) { return 2; }
    if (!rejectsAt(wide,1,"byte offset outside arena view")) { return 3; }
    if (!rejectsAt(malformed,1,"byte offset outside arena storage")) { return 4; }
    if (malformed.read(0)!=0) { return 5; }
    return 0;
}
""")
    run(exe, *args)
    result = subprocess.run([out], capture_output=True, text=True, check=True)
    assert result.stderr == "arena acquired=1 reclaimed=1 blocks=1 freed=1 reservations=1\n", result.stderr
    app.write_text("""import arena
ArenaBytes escape() {
    MemoryArena arena=new MemoryArena();
    return allocateBytes(arena,8,23);
}
int32 main() { return escape().read(0); }
""")
    rejects("returned view outlives local backing", *args)
    app.write_text("""import arena
int32 main() {
    MemoryArena arena=new MemoryArena();
    ArenaBytes region=allocateBytes(arena,8,23);
    view<ArenaBytes> alias=observeBytes(region);
    arena=null;
    return alias.read(0);
}
""")
    rejects("record contains an expired view", *args)


def arena_codegen(run, exe, cc, work, manifest):
    provider = work / "arena-uninstrumented.o"
    run(cc, "-c", HERE / "arena-provider.c", "-o", provider)
    fills = (23, 5, 9, 11)
    arena_lines = ["    MemoryArena arena=new MemoryArena();"]
    owned_lines = []
    arena_reads = []
    owned_reads = []
    for i, first in enumerate(fills):
        name = f"bytes{i}"
        arena_lines.append(f"    ArenaBytes {name}=allocateBytes(arena,count,{first});")
        owned_lines.extend((f"    uint8[] {name}=new uint8[](count);", f"    {name}[0]={first};"))
        arena_reads.extend((f"{name}.read(0)", f"{name}.read(count-1)"))
        owned_reads.extend((f"cast<int32>({name}[0])", f"cast<int32>({name}[count-1])"))

    def workload(lines, reads):
        return "\nint32 sumBytes(int32 count) {\n" + "\n".join(lines) + (
            "\n    return " + "+".join(reads) + ";\n}\n"
        )

    inputs = {
        "arena": (HERE / "arena-buffer.clyth").read_text() + workload(arena_lines, arena_reads),
        "owned": workload(owned_lines, owned_reads),
    }
    # The selected target's clock canary is odd, but the native call is opaque
    # to LLVM at application build time. This gives four bytes per reservation.
    main = f"""
int32 main() {{
    int32 count=3+cast<int32>(monotonicNanos()%2);
    return sumBytes(count)-{sum(fills)};
}}
"""
    for name, program in inputs.items():
        stem = "codegen-" + name
        source = work / f"{stem}.clyth"
        source.write_text(program + main)
        ir = work / f"{stem}.ll"
        exe_path = work / stem
        extra = ("--link-object", provider) if name == "arena" else ()
        run(exe, "build", source, "-o", exe_path, "--emit-llvm", ir, "--target-library", manifest, *extra)
        run(exe_path)
        for spec, suffix in (((), ".s"), (("-emit-llvm",), ".opt.ll")):
            run(cc, "-S", "-Wno-override-module", *spec, ir, "-o", work / (stem+suffix))
    for spec, suffix in (((), ".s"), (("-emit-llvm",), ".opt.ll")):
        run(cc, "-S", *spec, HERE / "arena-provider.c", "-o", work / ("codegen-provider"+suffix))
    counted = work / "codegen-arena-counted"
    run(exe, "build", work / "codegen-arena.clyth", "-o", counted,
        "--target-library", manifest, "--link-object", work / "arena-provider.o")
    evidence = subprocess.run([counted], capture_output=True, text=True, check=True).stderr
    assert evidence == "arena acquired=1 reclaimed=1 blocks=1 freed=1 reservations=4\n", evidence
    (work / "codegen-arena-counts.txt").write_text(evidence)


def join_probes(run, rejects, exe, work):
    path = work / "conditional-join.clyth"
    out = work / "conditional-join"
    program = """int32 drops=0;
struct Counted {
    int32 value;
    void on_free() { drops=drops+1; }
}
int32 exercise(int32 choice) {
    Counted owner=new Counted();
    owner.value=7;
    view<Counted> alias=owner;
    if (choice==0) { owner=null; }
    return 0;
}
int32 main() {
    if (exercise(0)!=0 || drops!=1) { return 1; }
    if (exercise(1)!=0 || drops!=2) { return 2; }
    return 0;
}
"""
    path.write_text(program)
    run(exe, "build", path, "-o", out, "--emit-llvm", work / "conditional-join.ll")
    run(out)
    for binding in ("owner", "alias"):
        path.write_text(program.replace("return 0;\n}", f"return {binding}.value-7;\n}}", 1))
        rejects("conditional owner release requires a terminal literal return", "build", path, "-o", out)
    path.write_text(program.replace("{ owner=null; }", "{ owner.value=7; }")
                    .replace("return 0;\n}", "return alias.value-7;\n}", 1))
    run(exe, "build", path, "-o", out)
    run(out)


def share_probes(run, rejects, exe, work):
    helper = work / "share-helper.clyth"
    helper.write_text("""module-semantics: copy-by-default
int32 drops=0;
struct Counter {
    int32 value;
    int32 spare;
    void on_free() { drops=drops+1; }
}
int32 cleanupCount() { return drops; }
void setCounter(view<Counter> counter,int32 value) {
    mutates_scalar counter.value;
    counter.value=value;
}
view<Counter> inspect(view<Counter> counter) {
    return counter;
}
""")
    module = work / "share_helper.cmod"
    run(exe, "build-module", helper, "--name", "share_helper", "-o", module)
    app = work / "share-app.clyth"
    out = work / "share-app"
    args = ("build", app, "--module", f"share_helper={module}", "-o", out)
    program = """module-semantics: share-by-default
import share_helper
int32 exercise() {
    Counter owner=new Counter();
    Counter first=owner;
    Counter second=owner;
    view<Counter> observed=inspect(owner);
    first.value=7;
    if (second.value!=7 || observed.value!=7) { return 1; }
    setCounter(second,8);
    if (first.value!=8 || observed.value!=8) { return 2; }
    first=null;
    if (owner.value!=8 || second.value!=8 || cleanupCount()!=0) { return 3; }
    return 0;
}
int32 main() {
    if (exercise()!=0 || cleanupCount()!=1) { return 1; }
    return 0;
}
"""
    app.write_text(program)
    run(exe, *args)
    run(out)
    for mode, binding in (("share-by-default", "arg"), ("copy-by-default", "view arg")):
        forwarded = f"""module-semantics: {mode}
import share_helper
view<Counter> relayParam(view<Counter> arg) {{
    Counter alias={binding};
    alias.value=19;
    return alias;
}}
int32 main() {{
    Counter owner=new Counter();
    view<Counter> seen=relayParam(owner);
    return seen.value-19;
}}
"""
        app.write_text(forwarded)
        run(exe, *args)
        run(out)
        app.write_text(forwarded.replace("return seen.value", "owner=null; return seen.value"))
        if mode == "share-by-default":
            run(exe, *args)
            run(out)
        else:
            rejects("CLY2101", *args)
        ordinary_path = f"""module-semantics: {mode}
struct Position {{ int32 x; int32 y; }}
struct Path {{
    Vector<Position> points;
    constructor(Vector<Position> initial) {{ this.points=initial.transfer(); }}
}}
int32 main() {{
    Vector<Position> initial=new Vector<Position>();
    initial.push(new Position());
    Path owner=new Path(initial);
    Path alias={binding.replace("arg", "owner")};
    view<Position> point=alias.points[0];
    point.x=19;
    return owner.points[0].x-19;
}}
"""
        app.write_text(ordinary_path)
        run(exe, *args)
        run(out)
        app.write_text(ordinary_path.replace("return owner.points[0].x-19", "owner=null; return point.x-19"))
        if mode == "share-by-default":
            run(exe, *args)
            run(out)
        else:
            rejects("CLY2101", *args)
    app.write_text("""module-semantics: share-by-default
import share_helper
view<Counter> escape() {
    Counter owner=new Counter();
    Counter alias=owner;
    return inspect(alias);
}
int32 main() { return 0; }
""")
    rejects("returned view outlives local backing", *args)
    app.write_text("""module-semantics: share-by-default
import share_helper
int32 moveThenRenew() {
    Counter owner=new Counter();
    owner.value=7;
    Counter alias=owner;
    Counter moved=owner.transfer();
    moved=new Counter();
    moved.value=9;
    return alias.value*10+moved.value;
}
int32 main() { if (moveThenRenew()!=79 || cleanupCount()!=2) { return 1; } return 0; }
""")
    run(exe, *args)
    run(out)
    app.write_text("""module-semantics: share-by-default
import share_helper
clythroutine readCounter(view<Counter> counter) -> int32 { return counter.value; }
int32 main() {
    Counter owner=new Counter();
    Counter alias=owner;
    Routine<int32> worker=run readCounter(alias);
    owner.value=11;
    return worker.join();
}
""")
    # The alias now identifies a live lender. The conflicting write before join is the error.
    rejects("CLY2201", *args)
    app.write_text(app.read_text().replace("readCounter(alias)", "readCounter(owner)")
                   .replace("owner.value=11", "alias.value=11"))
    rejects("requires immediate join", *args)

    app.write_text("""module-semantics: share-by-default
struct PlainCounter { int32 value; }
clythroutine consume(PlainCounter owner) -> void {}
int32 main() {
    PlainCounter owner=new PlainCounter();
    PlainCounter alias=owner;
    Routine<void> worker=run consume(owner.transfer());
    worker.join();
    return alias.value;
}
""")
    rejects("CLY2101", *args)

    original = helper.read_text()
    relay = work / "mutation-relay.cmod"
    relay_source = work / "mutation-relay.clyth"
    relay_source.write_text("""import share_helper
void forward(view<Counter> object,int32 value) { setCounter(object,value); }
""")
    run(exe, "build-module", relay_source, "--name", "mutation_relay", "-o", relay,
        "--module", f"share_helper={module}")
    app.write_text(program.replace("import share_helper", "import share_helper\nimport mutation_relay")
                   .replace("setCounter(second,8);", "forward(second,8);"))
    relay_args = (*args, "--module", f"mutation_relay={relay}")
    run(exe, *relay_args)
    run(out)
    helper_args = ("build-module", helper, "--name", "share_helper", "-o", module)
    for statement in ("counter=null;", "counter.spare=value;", "inspect(counter);"):
        helper.write_text(original.replace("counter.value=value;", statement))
        rejects("mutates_scalar body must only assign", *helper_args)
    helper.write_text(original.replace("mutates_scalar counter.value;", "mutates_scalar counter.spare;")
                      .replace("counter.value=value;", "counter.spare=value;"))
    run(exe, *helper_args)
    rejects("Missing or mismatched dependency of mutation_relay", *relay_args)
    helper.write_text(original)
    run(exe, *helper_args)
    run(exe, *relay_args)
    run(out)


def collection_binding_probes(run, rejects, exe, work):
    program = """module-semantics: MODE
struct Row { int32 value; }
int32 main() {
    Vector<int32> a=[3];
    Vector<int32> b=BORROW a;
    Vector<int32> c=a.deepCopy();
    b[0]=9;
    b.reserve(256); b.push(11);
    if (a[0]!=9 || a.size()!=2 || a[1]!=11 || c[0]!=3 || c.size()!=1) { return 1; }
    Vector<int32> second=[7]; b=second; b[0]=5;
    if (a[0]!=9 || second[0]!=5) { return 2; }
    Map<int32,int32> m=new Map<int32,int32>(); m.put(1,3);
    Map<int32,int32> other=BORROW m; Map<int32,int32> copied=m.deepCopy();
    other.put(1,9);
    Map<int32,int32> m2=new Map<int32,int32>(); other=m2; other.put(2,8);
    if (m.get(1)!=9 || copied.get(1)!=3 || m.contains_key(2) || m2.get(2)!=8) { return 3; }
    Set<int32> s=new Set<int32>(); s.add(1);
    Set<int32> names=BORROW s; Set<int32> snapshot=s.deepCopy();
    names.remove(1);
    Set<int32> s2=new Set<int32>(); names=s2; names.add(8);
    if (s.contains(1) || !snapshot.contains(1) || s.contains(8) || !s2.contains(8)) { return 4; }
    Vector<Row> rows=new Vector<Row>(); rows.push(new Row());
    Vector<Row> also=BORROW rows;
    view<Row> item=also[0]; item.value=7;
    int32 n=0;
    while (n<40) { also.push(new Row()); n=n+1; }
    if (rows[0].value!=7 || item.value!=7 || also.size()!=41) { return 5; }
    Vector<Row> more=new Vector<Row>();
    Vector<Row> remove=BORROW more;
    remove.push(new Row()); remove.clear();
    if (more.size()!=0 || item.value!=7) { return 6; }
    INVALIDATE
    return 0;
}
"""
    for mode, spelling in (("copy-by-default", "view"), ("share-by-default", "")):
        for case, line in (("pass", ""), ("old-vector", "second=null; return b[0]-5;"),
                           ("old-row", "rows.clear(); return item.value;"),
                           ("old-row-alias", "also.clear(); return item.value;"),
                           ("old-map", "m2=null; return other.get(2)-8;"),
                           ("old-set", "s2=null; return names.size()-1;")):
            text = program.replace("MODE", mode).replace("BORROW", spelling)
            if line:
                text = text.replace("INVALIDATE\n    return 0;", line)
            else:
                text = text.replace("INVALIDATE", "")
            source = work / f"collection-{mode}-{case}.clyth"
            source.write_text(text)
            args = ("build", source, "-o", source.with_suffix(""))
            if line and not (mode == "share-by-default" and "=null;" in line):
                rejects("CLY2101", *args)
            else:
                run(exe, *args)
                run(source.with_suffix(""))
    source = work / "collection-plain-copy.clyth"
    source.write_text("""int32 main() {
    Vector<int32> a=[3]; Vector<int32> b=a; b[0]=9;
    Map<int32,int32> m=new Map<int32,int32>(); Map<int32,int32> n=m; n.put(1,2);
    Set<int32> s=new Set<int32>(); Set<int32> t=s; t.add(1);
    if (a[0]!=3 || m.size()!=0 || s.size()!=0) { return 1; } return 0;
}
""")
    run(exe, "build", source, "-o", source.with_suffix(""))
    run(source.with_suffix(""))

    # get() still returns an independent owned value. Only assignment of the
    # table binding changes default behavior.
    managed = """module-semantics: MODE
struct Entry : Protocols(Hashable,Equalable,Copyable<Entry>) {
    int32 id; string label;
    uintptr hash() { return hash_value(this.id); }
    bool equals(auto other) { return this.id==other.id && this.label==other.label; }
    Entry deepCopy() { Entry item=new Entry(); item.id=this.id; item.label=this.label; return item; }
}
int32 main() {
    Entry key=new Entry(); key.id=4; key.label="key";
    Entry value=new Entry(); value.label="first";
    Map<Entry,Entry> rows=new Map<Entry,Entry>(); rows.putCopy(key,value);
    Map<Entry,Entry> alias=BORROW rows; Map<Entry,Entry> snapshot=rows.deepCopy();
    value.label="next"; alias.putCopy(key,value);
    Entry result=rows.get(key); Entry earlier=snapshot.get(key);
    if (result.label!="next" || earlier.label!="first") { return 1; }
    result.label="private";
    Entry stored=alias.transfer(key);
    if (rows.size()!=0 || stored.label!="next") { return 2; }
    Set<Entry> keys=new Set<Entry>(); keys.add(key);
    Set<Entry> names=BORROW keys; Set<Entry> saved=keys.deepCopy();
    names.remove(key);
    if (keys.contains(key) || !saved.contains(key)) { return 3; }
    return 0;
}
"""
    for mode, borrow in (("copy-by-default", "view"), ("share-by-default", "")):
        src = work / f"collection-managed-{mode}.clyth"
        src.write_text(managed.replace("MODE", mode).replace("BORROW", borrow))
        run(exe, "build", src, "-o", src.with_suffix(""))
        run(src.with_suffix(""))

    projected = """module-semantics: MODE
struct Bag { Vector<int32> values; Vector<int32> names; }
int32 main() {
    Bag owner=new Bag();
    owner.values.push(7); owner.names.push(1);
    Vector<int32> field=owner.values;
    Vector<int32> sibling=owner.names;
    field[0]=9;
    if (owner.values[0]!=EXPECTED) { return 1; }
    Vector<int32> replacement=[2];
    owner.values=replacement;
    if (owner.values[0]!=2 || sibling[0]!=1) { return 2; }
    READ
    return 0;
}
"""
    for mode, expected in (("copy-by-default", 7), ("share-by-default", 9)):
        for read in (False, True):
            src = work / f"collection-projection-{mode}-{read}.clyth"
            src.write_text(projected.replace("MODE", mode).replace("EXPECTED", str(expected))
                           .replace("READ", "if (field[0]!=9) { return 3; }" if read else ""))
            args = ("build", src, "-o", src.with_suffix(""))
            if read and mode == "share-by-default":
                rejects("CLY2101", *args)
            else:
                run(exe, *args)
                run(src.with_suffix(""))


def related_branch_probes(run, rejects, exe, work):
    fixture = """module-semantics: MODE
struct Box { int32 value; }
bool sharedFlag=true;
void flip() { sharedFlag=false; }
int32 exercise(bool flag) {
    Box owner=new Box(); owner.value=7;
    Box old=BORROW owner;
    if (flag) { owner=new Box(); }
    if (!flag) { return old.value; }
    return owner.value;
}
int32 main() { return exercise(false)+exercise(true)-7; }
"""
    loop = """module-semantics: MODE
struct Box { int32 value; }
int32 exercise(int32 count,bool flag) {
    Box owner=new Box(); owner.value=7;
    Box before=BORROW owner;
    int32 i=0; int32 result=9; int32 observed=0;
    while (i<count) {
        Box current=BORROW owner;
        observed=current.value;
        if (flag) { owner=new Box(); }
        if (!flag) { result=current.value; }
        flag=false;
        i=i+1;
    }
    return result;
}
int32 main() {
    if (exercise(0,true)!=9 || exercise(1,true)!=9 || exercise(3,true)!=0 || exercise(2,false)!=7) { return 1; }
    return 0;
}
"""
    for mode, borrow in (("copy-by-default", "view"), ("share-by-default", "")):
        cases = {
            "paired": (fixture, ""),
            "same-guard": (fixture.replace("if (!flag)", "if (flag)"), "CLY2101"),
            "changed": (fixture.replace("if (!flag)", "flag=false; if (!flag)"), "CLY2101"),
            "changed-inside": (fixture.replace("{ owner=new Box(); }", "{ owner=new Box(); flag=false; }"), "CLY2101"),
            "flipped-by-call": (fixture.replace("if (flag)", "if (sharedFlag)")
                                .replace("if (!flag)", "flip(); if (!sharedFlag)"), "CLY2101"),
            "loop": (loop, ""),
            "loop-earlier-generation": (loop.replace("result=current.value", "result=before.value"), "CLY2101"),
        }
        for case, (text, diagnostic) in cases.items():
            if mode == "share-by-default" and case in ("same-guard", "changed", "changed-inside", "flipped-by-call"):
                # Both original reads see 7 even when the predicate changes.
                # Copy-mode views still require proof of a preserving path.
                diagnostic = ""
                text = text.replace("exercise(false)+exercise(true)-7", "exercise(false)+exercise(true)-14")
            src = work / f"related-{mode}-{case}.clyth"
            src.write_text(text.replace("MODE", mode).replace("BORROW", borrow))
            args = ("build", src, "-o", src.with_suffix(""))
            if diagnostic:
                rejects(diagnostic, *args)
            else:
                run(exe, *args)
                run(src.with_suffix(""))


def conditional_clear_probes(run, rejects, exe, work):
    library = """struct Row { int32 value; }
view<Row> first(view<Vector<Row>> rows) { return rows[0]; }
void maybeClear(view<Vector<Row>> rows,bool erase) { if (erase) { rows.clear(); } }
"""
    helper = work / "row-effects.clyth"
    helper.write_text(library)
    module = work / "row_effects.cmod"
    run(exe, "build-module", helper, "--name", "row_effects", "-o", module)
    body = """
struct Saved { view<Row> row; constructor(view<Row> input) { this.row=input; } }
int32 exercise(bool erase) {
    Vector<Row> rows=new Vector<Row>(); rows.push(new Row());
    Vector<Row> peer=new Vector<Row>(); peer.push(new Row());
    peer[0].value=13; rows[0].value=7;
    Vector<Row> descriptor=BORROW rows;
    view<Row> other=peer[0];
    view<Row> original=first(rows);
    Saved saved=new Saved(original);
    maybeClear(rows,erase);
    if (other.value!=13) { return 1; }
    if (erase) { if (descriptor.size()!=0) { return 2; } }
    else { if (descriptor[0].value!=7) { return 3; } }
    READ
    return 0;
}
int32 main() { return exercise(false)+exercise(true); }
"""
    for imported in (True, False):
        bindings = ("--module", f"row_effects={module}") if imported else ()
        prefix = "import row_effects\n" if imported else library
        for mode, borrow in (("copy-by-default", "view"), ("share-by-default", "")):
            for case, statement, diagnostic in (
                ("ok", "", ""), ("stale", "return original.value;", "CLY2101"),
                ("stale-record", "return saved.row.value;", "record contains an expired view"),
            ):
                src = work / f"clear-{imported}-{mode}-{case}.clyth"
                src.write_text(f"module-semantics: {mode}\n" + prefix +
                               body.replace("BORROW", borrow).replace("READ", statement))
                args = ("build", src, *bindings, "-o", src.with_suffix(""))
                if diagnostic:
                    rejects(diagnostic, *args)
                else:
                    run(exe, *args)
                    run(src.with_suffix(""))


def consuming_call_probes(run, rejects, exe, work):
    body = """struct Payload { Vector<int32> data; }
clythroutine discard(Payload input) -> void {}
"""
    helper = work / "discard.clyth"
    helper.write_text(body)
    module = work / "disposer.cmod"
    run(exe, "build-module", helper, "--name", "disposer", "-o", module)
    for local in (False, True):
        imports = () if local else ("--module", f"disposer={module}")
        for mode, borrow in (("copy-by-default", "view "), ("share-by-default", "")):
            prefix = body if local else "import disposer\n"
            program = f"module-semantics: {mode}\n" + prefix + """
struct Kept { view<Vector<int32>> field; constructor(view<Vector<int32>> v) { this.field=v; } }
int32 main() {
    Payload owner=new Payload();
    owner.data.push(11);
    Payload alias=BORROWowner;
    view<Vector<int32>> field=alias.data;
    Kept saved=new Kept(field);
    if (saved.field[0]!=11) { return 1; }
    Routine<void> worker=run discard(owner.transfer());
    worker.join();
    return READ;
}
"""
            for read, diagnostic in (("0", ""), ("alias.data[0]", "CLY2101"), ("field[0]", "CLY2101"),
                                     ("saved.field[0]", "record contains an expired view")):
                source = work / f"consume-{local}-{mode}-{read.split('[')[0]}.clyth"
                source.write_text(program.replace("BORROW", borrow).replace("READ", read))
                binary = source.with_suffix("")
                args = ("build", source, *imports, "-o", binary)
                if diagnostic:
                    rejects(diagnostic, *args)
                else:
                    run(exe, *args)
                    run(binary)


def share_join_probes(run, rejects, exe, work):
    helper = work / "share-helper.clyth"
    original = helper.read_text() + """
view<Counter> choose(view<Counter> counter,view<Counter> spare) {
    return counter;
}
"""
    helper.write_text(original)
    dep = work / "share_helper.cmod"
    helper_args = ("build-module", helper, "--name", "share_helper", "-o", dep)
    run(exe, *helper_args)
    middle = work / "share-bridge.clyth"
    middle.write_text("""module-semantics: share-by-default
import share_helper
view<Counter> bridge(view<Counter> counter,view<Counter> spare) {
    return choose(counter,spare);
}
""")
    bridge = work / "share_bridge.cmod"
    bridge_args = ("build-module", middle, "--name", "share_bridge", "-o", bridge,
                   "--module", f"share_helper={dep}")
    run(exe, *bridge_args)
    app = work / "shared-join.clyth"
    out = work / "shared-join"
    args = ("build", app, "--module", f"share_helper={dep}", "--module", f"share_bridge={bridge}", "-o", out)
    program = """module-semantics: share-by-default
import share_helper
import share_bridge
int32 exercise(int32 condition) {
    Counter spare=new Counter();
    Counter owner=new Counter();
    Counter alias=owner;
    view<Counter> observed=bridge(owner,spare);
    if (condition==0) { ACTION }
    ELSE
    return RESULT;
}
int32 main() {
    if (exercise(0)!=0 || cleanupCount()!=2) { return 1; }
    if (exercise(1)!=0 || cleanupCount()!=4) { return 2; }
    return 0;
}
"""
    preserve = program.replace("ACTION", "alias.value=7;").replace("ELSE", "else { owner.value=7; }")
    preserve = preserve.replace("RESULT", "alias.value+observed.value-14")
    app.write_text(preserve)
    run(exe, *args)
    run(out)
    for result in ("alias.value", "observed.value"):
        app.write_text(program.replace("ACTION", "owner=null;").replace("ELSE", "").replace("RESULT", result))
        run(exe, *args)
        run(out)
        renewed = program.replace("ACTION", "owner=new Counter(); owner.value=17;").replace("ELSE", "")
        renewed = renewed.replace("RESULT", result).replace("Count()!=2", "Count()!=3").replace("Count()!=4", "Count()!=5")
        app.write_text(renewed)
        if result == "alias.value":
            run(exe, *args)
            run(out)
        else:
            # A forwarded view alone is not a direct whole-owner witness.
            rejects("CLY2101", *args)
    helper.write_text(original.replace("return counter;\n}\n", "return spare;\n}\n") if original.count("return counter;")==1
                      else original.rsplit("return counter;",1)[0]+"return spare;\n}\n")
    run(exe, *helper_args)
    app.write_text(preserve)
    rejects("Missing or mismatched dependency of share_bridge", *args)
    run(exe, *bridge_args)


def typed_arena_probes(run, rejects, exe, cc, work, manifest):
    helper = work / "typed-position-helper.clyth"
    helper.write_text("""module-semantics: copy-by-default
struct Position { int32 x; int32 y; }
void setX(view<Position> position,int32 value) {
    mutates_scalar position.x;
    position.x=value;
}
view<Position> inspect(view<Position> position) {
    return position;
}
""")
    module = work / "typed_position.cmod"
    selection = ("--target-library", manifest)
    run(exe, "build-module", helper, "--name", "typed_position", "-o", module, *selection)
    relay_source = work / "typed-position-relay.clyth"
    relay_source.write_text("""import typed_position
view<Position> forward(view<Position> position) {
    return inspect(position);
}
""")
    relay = work / "typed_relay.cmod"
    run(exe, "build-module", relay_source, "--name", "typed_relay", "-o", relay,
        "--module", f"typed_position={module}", *selection)
    arena = work / "arena.cmod"
    app = work / "typed-arena-app.clyth"
    out = work / "typed-arena-app"
    args = ("build", app, "--module", f"arena={arena}", "--module", f"typed_position={module}",
            "--module", f"typed_relay={relay}", "--link-object", work / "arena-provider.o", "-o", out, *selection)
    program = """module-semantics: share-by-default
import arena
import typed_position
import typed_relay
exception Check { Stop }
int32 exercise(int32 mode) {
    MemoryArena arena=new MemoryArena();
    if (architectureArenaReserve(arena,1,0)!=0) { return 4; }
    view<Position> original=arenaPosition(arena,41,19);
    Position first=original;
    Position second=original;
    view<Position> observed=forward(first);
    if (observed.x!=41 || observed.y!=19) { return 1; }
    if (architectureArenaReserve(arena,20,5)<0) { return 2; }
    setX(first,42);
    if (second.x!=42 || observed.x!=42 || second.y!=19 || observed.y!=19) { return 3; }
    if (mode==1) { return 0; }
    if (mode==2) { raise Check.Stop("typed arena unwind"); }
    return 0;
}
int32 main() {
    try { return exercise(MODE); }
    catch (Check.Stop e) { return MODE-2; }
}
"""
    for mode in range(3):
        # On the qualified little-endian target the Position begins at offset
        # four, after a one-byte reservation and three bytes of alignment.
        # Read that original location after growth and the cross-module write.
        check_address = ("if (architectureArenaRead(arena,4,8,0)!=42 || "
                         "architectureArenaRead(arena,4,8,4)!=19) { return 5; }")
        app.write_text(program.replace("MODE", str(mode)).replace(
            "    if (mode==1)", "    " + check_address + "\n    if (mode==1)"))
        run(exe, *args)
        result = subprocess.run([out], capture_output=True, text=True, check=True)
        expected = "arena acquired=1 reclaimed=1 blocks=2 freed=2 reservations=3\n"
        assert result.stderr == expected, result.stderr
        (work / f"typed-arena-exit-{mode}.txt").write_text(result.stderr)
    app.write_text(program.replace("MODE", "0"))
    ir = work / "typed-arena-app.ll"
    run(exe, *args, "--emit-llvm", ir)
    run(cc, "-S", "-emit-llvm", "-Wno-override-module", ir, "-o", work / "typed-arena-app.opt.ll")
    codegen_helper = work / "typed-position-codegen.clyth"
    codegen_helper.write_text(helper.read_text() + "int32 main() { return 0; }\n")
    helper_ir = work / "typed-position-helper.ll"
    run(exe, "emit-llvm", codegen_helper, "-o", helper_ir, *selection)
    (work / "typed-arena-passing.clyth").write_text(program.replace("MODE", "0"))
    run(cc, "-S", "-emit-llvm", "-Wno-override-module", helper_ir, "-o", work / "typed-position-helper.opt.ll")
    with (work / "typed-position-unit.o").open("wb") as output:
        subprocess.run(["ar", "p", module, "unit.o"], stdout=output, check=True)
    with (work / "typed-position-unit.s").open("w") as output:
        subprocess.run(["objdump", "-d", work / "typed-position-unit.o"], stdout=output, check=True)

    app.write_text("""module-semantics: share-by-default
import typed_position
import typed_relay
view<Position> escape() {
    MemoryArena arena=new MemoryArena();
    view<Position> original=arenaPosition(arena,41,19);
    Position alias=original;
    return forward(alias);
}
int32 main() { return 0; }
""")
    rejects("returned view outlives local backing", *args)
    for binding in ("alias", "observed"):
        app.write_text(f"""module-semantics: share-by-default
import typed_position
import typed_relay
int32 main() {{
    MemoryArena arena=new MemoryArena();
    view<Position> original=arenaPosition(arena,41,19);
    Position alias=original;
    view<Position> observed=forward(alias);
    arena=null;
    return {binding}.x;
}}
""")
        rejects("CLY2101", *args)
    app.write_text("""struct Position { int32 x; int32 y; void on_free() {} }
int32 main() {
    MemoryArena arena=new MemoryArena();
    view<Position> position=arenaPosition(arena,1,19);
    return position.x;
}
""")
    rejects("arenaPosition requires Position with int32 x and y and no constructor or destructor", *args)

    for field in ("Vector<int32> trail;", "Map<int32,int32> tags;", "Set<int32> flags;", "Child child;"):
        managed = "struct Child { int32 n; }\nstruct Position { int32 x; int32 y; " + field + "}\n"
        app.write_text(managed + """int32 main() {
    MemoryArena arena=new MemoryArena();
    view<Position> position=arenaPosition(arena,1,19);
    return position.x;
}
""")
        rejects("arenaPosition cannot place records with owned fields", *args)
        label = field.split()[-1].rstrip(";")
        (work / f"arena-managed-{label}.clyth").write_text(app.read_text())

    control = work / "managed-control.clyth"
    control.write_text("""struct Child { int32 n; }
struct Payload {
    Vector<int32> trail;
    Map<int32,int32> tags;
    Set<int32> flags;
    Child child;
}
int32 main() {
    Payload owner=new Payload();
    view<Payload> first=owner;
    view<Payload> second=owner;
    first.trail.push(42);
    first.tags.put(3,7);
    first.flags.add(9);
    first.child.n=11;
    if (second.trail[0]!=42 || second.tags.get(3)!=7 || !second.flags.contains(9) || second.child.n!=11) {
        return 1;
    }
    return 0;
}
""")
    run(exe, "build", control, "-o", work / "managed-control")
    run(work / "managed-control")
    shared_control = work / "managed-shared.clyth"
    shared_control.write_text("module-semantics: share-by-default\n" + control.read_text()
                       .replace("view<Payload> first", "Payload first"))
    run(exe, "build", shared_control, "-o", work / "managed-shared")
    run(work / "managed-shared")


def inferred_view_probes(run, rejects, exe, work):
    source = work / "inferred-view.clyth"
    program = """module-semantics: copy-by-default
struct Counter : Protocols(Copyable<Counter>) {
    int32 value;
    Counter deepCopy() { Counter copy=new Counter(); copy.value=this.value; return copy; }
}
int32 main() {
    Counter b=new Counter();
    b.value=2;
    Counter independent=b;
    Counter a=view b;
    Counter c=view a;
    c.value=9;
    if (a.value!=9 || b.value!=9 || independent.value!=2) { return 1; }
    a=null;
    return c.value-9;
}
"""
    source.write_text(program)
    app = work / "inferred-view"
    run(exe, "build", source, "-o", app)
    run(app)
    expired = work / "inferred-view-expired.clyth"
    expired.write_text(program.replace("    return c.value-9;", "    b=null;\n    return c.value-9;"))
    rejects("CLY2101", "build", expired, "-o", work / "inferred-view-expired")

    for mode, borrow in (("copy-by-default", "Counter alias=view current;"),
                         ("share-by-default", "Counter alias=current;")):
        replacement = f"""module-semantics: {mode}
int32 drops=0;
struct Counter {{
    int32 value;
    void on_free() {{ drops=drops+1; }}
}}
int32 replaceOwner() {{
    Counter current=new Counter();
    current.value=11;
    {borrow}
    current=new Counter();
    current.value=27;
    if (drops!=1 || current.value!=27) {{ return 1; }}
    return 0;
}}
int32 main() {{ if (replaceOwner()!=0 || drops!=2) {{ return 2; }} return 0; }}
"""
        source = work / f"replace-owner-{mode}.clyth"
        source.write_text(replacement)
        app = source.with_suffix("")
        run(exe, "build", source, "-o", app)
        run(app)
        expired = source.with_stem(source.stem + "-expired")
        expired.write_text(replacement.replace("if (drops!=1 || current.value!=27)",
                                               "if (drops!=0 || alias.value!=11 || current.value!=27)"))
        if mode == "share-by-default":
            run(exe, "build", expired, "-o", app)
            run(app)
        else:
            rejects("CLY2101", "build", expired, "-o", work / "replace-owner-expired")


def copy_elision_probe(run, exe, cc, work):
    source = work / "copy-elision.clyth"
    source.write_text("""module-semantics: copy-by-default
struct Plain : Protocols(Copyable<Plain>) {
    int32 value;
    Plain deepCopy() { Plain result=new Plain(); result.value=this.value; return result; }
}
struct Observable : Protocols(Copyable<Observable>) {
    int32 value;
    Observable deepCopy() {
        emitText("copy called");
        Observable result=new Observable();
        result.value=this.value;
        return result;
    }
}
int32 main() {
    int32 n=cast<int32>(monotonicNanos()%10);
    Plain source=new Plain();
    source.value=n;
    Plain plain=source;
    Observable effect=new Observable();
    effect.value=n;
    Observable observed=effect;
    string text="a\\0b";
    if (textByte(text,1)!=0 || plain.value!=n || observed.value!=n) { return 1; }
    return 0;
}
""")
    app = work / "copy-elision"
    llvm = work / "copy-elision.ll"
    optimized = work / "copy-elision.opt.ll"
    run(exe, "build", source, "-o", app, "--emit-llvm", llvm)
    assert subprocess.check_output([app]) == b"copy called"
    run(cc, "-S", "-emit-llvm", "-Wno-override-module", llvm, "-o", optimized)
    raw_main = re.search(r"define[^\n]*@k\.result\.main\(.*?\n}", llvm.read_text(), re.S)[0]
    opt_main = re.search(r"define[^\n]*@f\.main\(.*?\n}", optimized.read_text(), re.S)[0]
    assert "call i32 @text.peek(" in raw_main and "call ptr @text.clone(" not in raw_main
    assert "call ptr @f.Plain.deepCopy(" in raw_main and "call ptr @f.Observable.deepCopy(" in raw_main
    assert "@f.Plain.deepCopy(" not in opt_main and "%T.Plain" not in opt_main
    assert "@clyth_emitText(" in opt_main



def selected_access_probes(run, rejects, exe, work):
    """A getter follows the selected address. A fresh owned result can retain the prior job in share mode."""
    def case(label, code, stale=False):
        path = work / (label + ".clyth")
        path.write_text(code)
        args = ("build", path, "-o", path.with_suffix(""))
        if stale:
            rejects("CLY2101", *args)
        else:
            run(exe, *args)
            run(path.with_suffix(""))

    selector = """struct Box<T> {
    private T value;
    constructor(T n) { this.value = n; }
    T get() { return this.value; }
}
int32 main() {
    Box<int32> a = new Box<int32>(1);
    Box<int32> b = new Box<int32>(5);
    view<Box<int32>> selected = a;
    int32 first = selected.get();
    if (first == 1) {
        selected = b;
    }
    int32 second = selected.get();
    return first + second + selected.get() - 11;
}
"""
    replacement = """struct Job {
    private int32 value;
    constructor(int32 n) { this.value = n; }
    int32 read() { return this.value; }
}
Job build(int32 n) {
    return new Job(n);
}
int32 main() {
    Job job = new Job(1);
    view<Job> alias = job;
    job;
    alias;
    int32 before = alias.read();
    job = build(12);
    job;
    int32 result = job.read();
    if (before == 1) {
        job = build(33);
    }
    job;
    return result + job.read() - 45;
}
"""
    for style in ("share", "short", "full"):
        header = "module-semantics: share-by-default\n" if style == "share" else ""
        def alias(kind, name, owner):
            if style == "full":
                return f"view<{kind}> {name} = {owner};"
            marker = "view " if style == "short" else ""
            return f"{kind} {name} = {marker}{owner};"

        src = header + selector.replace("view<Box<int32>> selected = a;", alias("Box<int32>", "selected", "a"))
        case("get-" + style, src)
        case("keep-" + style, src.replace("== 1", "== 2").replace("- 11", "- 3"))
        for dead in ("a", "b"):
            case("drop-" + dead + style, src.replace("int32 second", dead + " = null;\n    int32 second"), style != "share")
            case("drop-replace-" + dead + style, src.replace("int32 second", dead + " = new Box<int32>(8);\n    int32 second"), style != "share")
        computed = src.replace("private T value;", "private T value; private int32 extra;") \
            .replace("this.value = n;", "this.value = n; this.extra = 2;") \
            .replace("return this.value;", "return (this.value + this.extra) * 2 - 1;")
        # a.get() = 5, b.get() = 13. Reads must use the selected object.
        computed = computed.replace("== 1", "== 5").replace("- 11", "- 31")
        case("calculate-" + style, computed)
        case("calculate-keep-" + style, computed.replace("== 5", "== 8").replace("- 31", "- 15"))
        case("calculate-literal-" + style, src.replace("return this.value;", "return this.value + 0;"))
        for dead in ("a", "b"):
            case("calculate-drop-" + dead + style, computed.replace("int32 second", dead + " = null;\n    int32 second"), style != "share")
            case("calculate-drop-replace-" + dead + style, computed.replace("int32 second", dead + " = new Box<int32>(8);\n    int32 second"), style != "share")
        for tag, body, call in (
            ("operand", "T get(int32 add) { return this.value + add; }", "get(0)"),
            ("local", "T get() { int32 n = this.value + 2; int32 m = n - 2; return m; }", "get()"),
            ("comparison", "bool get() { return this.value > 2 && this.value < 7; }", "get()"),
        ):
            probe = src.replace("T get() { return this.value; }", body).replace("selected.get()", "selected." + call)
            if tag == "comparison":
                probe = probe.replace("int32 first", "bool first").replace("first == 1", "!first").replace("int32 second", "bool second").replace("return first + second + selected.get() - 11;", "if (!first && second && selected.get()) { return 0; } return 1;")
            case(tag + "-" + style, probe)
            case(tag + "-expired-" + style, probe.replace("    }\n    " + ("bool" if tag == "comparison" else "int32") + " second", "    }\n    b = new Box<int32>(8);\n    " + ("bool" if tag == "comparison" else "int32") + " second"), style != "share")
        for variant, expr in (("direct", "new Job(33)"), ("factory", "build(33)")):
            src = header + replacement.replace("view<Job> alias = job;", alias("Job", "alias", "job")).replace("build(33)", expr)
            tag = "commit-" + variant + style
            case(tag, src)
            case(tag + "-arithmetic", src.replace("this.value = n;", "this.value = (n + 1) * 2;").replace("== 1", "== 4").replace("- 45", "- 94"))
            case(tag + "-keep", src.replace("== 1", "== 2").replace("- 45", "- 24"))
            previous = src.replace("int32 result", alias("Job", "previous", "job") + "\n    int32 result")
            previous = previous.replace("result + job.read()", "result + previous.read()").replace("- 45", "- 24")
            case(tag + "-previous", previous, style != "share")


def joined_owner_construction_probes(run, exe, work):
    fixture = """exception JoinError { Stop }
int32 created=0;
int32 stopAt=0;
int32 dropped=0;
struct Witness {
    Vector<int32> data;
    int32 id;
    constructor() {
        created=created+1;
        this.id=created;
        this.data.push(created);
        if (created==stopAt) { raise JoinError.Stop("constructor failed"); }
    }
    void on_free() { dropped=dropped*10+this.id; }
}
int32 exercise(bool change) {
    Witness owner=new Witness();
    if (change) { owner=new Witness(); }
    ALIAS
    if (fresh.data[0]!=created) { return 1; }
    return 0;
}
int32 main() {
    if (exercise(false)!=0 || dropped!=1) { return 1; }
    created=0;
    dropped=0;
    if (exercise(true)!=0 || dropped!=12) { return 2; }
    created=0;
    dropped=0;
    stopAt=2;
    try { return exercise(true)+3; }
    catch (JoinError.Stop e) {
        if (e.message=="constructor failed" && dropped==1 && created==2) { return 0; }
    }
    return 4;
}
"""
    for mode, alias in (("copy-by-default", "Witness fresh=view owner;"),
                        ("share-by-default", "Witness fresh=owner;")):
        name = f"joined-owner-constructor-{mode}"
        source = work / (name + ".clyth")
        source.write_text("module-semantics: " + mode + "\n" + fixture.replace("ALIAS", alias))
        app = work / name
        run(exe, "build", source, "-o", app)
        run(app)

        sequential = source.with_stem(name + "-two-owners")
        aliases = ("Witness first=view left; Witness second=view right;"
                   if mode == "copy-by-default" else "Witness first=left; Witness second=right;")
        sequential.write_text(source.read_text().split("int32 main() {", 1)[0] + """int32 pair(bool change) {
    Witness left=new Witness();
    Witness right=new Witness();
    if (change) { left=new Witness(); }
    if (change) { right=new Witness(); }
    ALIASES
    if (first.id!=3 || second.id!=4) { return 1; }
    return 0;
}
int32 main() {
    if (pair(true)!=0 || dropped!=1243) { return 1; }
    created=0;
    dropped=0;
    stopAt=4;
    try { return pair(true)+3; }
    catch (JoinError.Stop e) {
        if (e.message=="constructor failed" && dropped==123 && created==4) { return 0; }
    }
    return 4;
}
""".replace("ALIASES", aliases))
        app = sequential.with_suffix("")
        run(exe, "build", sequential, "-o", app)
        run(app)

        together = source.with_stem(name + "-combined-owners")
        together.write_text(sequential.read_text().replace(
            "if (change) { left=new Witness(); }\n    if (change) { right=new Witness(); }",
            "if (change) { left=new Witness(); right=new Witness(); } else { left=new Witness(); }"
        ).replace("if (first.id!=3 || second.id!=4)", "if (first.id!=3 || (change && second.id!=4) || (!change && second.id!=2))"
        ).replace("    if (pair(true)!=0 || dropped!=1243)", """    if (pair(false)!=0 || dropped!=123) { return 5; }
    created=0;
    dropped=0;
    if (pair(true)!=0 || dropped!=1243)"""))
        app = together.with_suffix("")
        run(exe, "build", together, "-o", app)
        run(app)

        between = source.with_stem(name + "-throwing-helper")
        between.write_text(together.read_text().split("int32 main() {", 1)[0]
                           .replace("int32 pair(bool change)", """void stopBetween(view<Witness> arg) {
    if (arg.id==3) { raise JoinError.Stop("between"); }
}
int32 pair(bool change)""").replace("left=new Witness(); right=new Witness();",
                                    "left=new Witness(); stopBetween(left); right=new Witness();")
                           + """int32 main() {
    try { return pair(true)+1; }
    catch (JoinError.Stop e) {
        if (e.message=="between" && dropped==123 && created==3) { return 0; }
    }
    return 2;
}
""")
        run(exe, "build", between, "-o", between.with_suffix(""))
        run(between.with_suffix(""))

        transfer = source.with_stem(name + "-transfer")
        transfer.write_text(source.read_text().split("int32 main() {", 1)[0] + """Witness select(bool change) {
    Witness candidate=new Witness();
    if (change) { candidate=new Witness(); }
    return candidate;
}
int32 main() {
    Witness selected=select(true);
    if (selected.id!=2 || dropped!=1) { return 1; }
    selected=null;
    if (dropped!=12) { return 2; }
    Witness current=new Witness();
    if (created==3) { current=new Witness(); }
    view<Witness> alias=current;
    Witness moved=current.transfer();
    if (alias.id!=4 || moved.id!=4 || dropped!=123) { return 3; }
    alias=null;
    moved=null;
    if (dropped!=1234) { return 4; }
    return 0;
}
""")
        app = transfer.with_suffix("")
        run(exe, "build", transfer, "-o", app)
        run(app)


def arena_share_boundary(run, rejects, exe, work, manifest):
    # The descriptor and the backing arena have separate lifetimes.
    app = work / "arena-share-minimal.clyth"
    app.write_text("""module-semantics: share-by-default
import arena
int32 main() {
    MemoryArena arena=new MemoryArena();
    ArenaBytes bytes=allocateBytes(arena,4,23);
    ArenaBytes alias=bytes;
    return alias.read(0)-23;
}
""")
    out = work / "arena-share"
    args = ("build", app, "--module", f"arena={work / 'arena.cmod'}", "--target-library", manifest,
            "--link-object", work / "arena-provider.o", "-o", out)
    run(exe, *args)
    run(out)
    stale = app.with_stem("arena-share-expired")
    stale.write_text(app.read_text().replace("    return alias.read", "    arena=null;\n    return alias.read"))
    rejects("record contains an expired view", "build", stale, *args[2:])


def arena_path_probes(run, rejects, exe, cc, work, manifest):
    app = work / "lexical-path.clyth"
    out = work / "lexical-path"
    provider = work / "arena-provider.o"
    args = ("build", app, "-o", out, "--target-library", manifest, "--link-object", provider)
    definitions = """
exception PathError { Failed, Stop }
struct Position { int32 x; int32 y; }
struct Path {
    Vector<Position> points;
    constructor(bool fail) {
        view<Vector<Position>> buffer=this.points;
        buffer.push(new Position());
        if (fail) { raise PathError.Failed("after vector allocation"); }
    }
}
"""
    program = definitions + """
int32 exercise(int32 mode) {
    MemoryArena arena=new MemoryArena();
    Path path=arenaPath(arena,mode==3);
    ALIASES
    view<Vector<Position>> writer=first.points;
    view<Vector<Position>> reader=second.points;
    writer.push(new Position());
    if (reader.size()!=2) { return 1; }
    if (mode==1) { return 0; }
    if (mode==2) { raise PathError.Stop("exercise unwind"); }
    return 0;
}
int32 main() {
    try { return exercise(MODE); }
    catch (PathError.Failed e) { return MODE-3; }
    catch (PathError.Stop e) { return MODE-2; }
}
"""
    sdk = exe.parent.parent
    for shared in (False, True):
        aliases = "Path first=path; Path second=path;" if shared else "view<Path> first=path; view<Path> second=path;"
        header = "module-semantics: share-by-default\n" if shared else ""
        for mode in range(4):
            app.write_text(header + program.replace("ALIASES", aliases).replace("MODE", str(mode)))
            ir = work / f"path-{int(shared)}-{mode}.ll"
            run(exe, *args, "--emit-llvm", ir)
            run(out)
            # Redirect only the actual generated directory-buffer free, then
            # run the same generated program with the order/count probe.
            raw = ir.read_text()
            begin = raw.index("define internal void @storage.drop(")
            end = raw.index("\n}", begin)
            body = raw[begin:end]
            assert body.count("call void @free(ptr %data)") == 1
            instrumented = ir.with_suffix(".audit.ll")
            instrumented.write_text(raw[:begin] + body.replace("@free(ptr %data)",
                "@clyth_arch_path_buffer_free(ptr %data)") + raw[end:] +
                "\ndeclare void @clyth_arch_path_buffer_free(ptr)\n")
            audited = work / "path-audited"
            run(cc, "-Wno-override-module", instrumented, sdk / "lib/platform.o", sdk / "lib/standard.o",
                provider, sdk / "lib/allocator.o", "-Wl,--gc-sections", "-o", audited)
            result = subprocess.run([audited], capture_output=True, text=True, check=True)
            expected = "path vector buffer freed\narena acquired=1 reclaimed=1 blocks=1 freed=1 reservations=1\n"
            assert result.stderr == expected, result.stderr
            ir.with_suffix(".txt").write_text(result.stderr)

    app.write_text("module-semantics: share-by-default\n" + definitions + """
int32 main() {
    MemoryArena arena=new MemoryArena();
    Path path=arenaPath(arena,false);
    Path first=path;
    Path second=path;
    view<Vector<Position>> writer=first.points;
    view<Vector<Position>> reader=second.points;
    view<Position> original=writer[0];
    original.x=41;
    GROW
    if (reader.size()!=33 || original.x!=41) { return 1; }
    original.x=42;
    return reader[0].x-42;
}
""")
    app.write_text(app.read_text().replace("    GROW", "\n".join(["    writer.push(new Position());"] * 32)))
    (work / "path-stable-element.clyth").write_text(app.read_text())
    # Managed Vector growth moves its pointer table, while each Position
    # allocation is stable. Test the actual destructive operation separately.
    run(exe, *args, "--emit-llvm", work / "path-stable-element.ll")
    run(out)
    app.write_text(app.read_text().replace("    original.x=42;", "    path.points=new Vector<Position>();\n    original.x=42;"))
    rejects("CLY2101", *args)
    app.write_text(definitions + """
int32 main() {
    MemoryArena arena=new MemoryArena();
    Path path=arenaPath(arena,false);
    arena=null;
    return 0;
}
""")
    rejects("arenaPath pins its arena", *args)
    app.write_text(definitions + """
int32 main() {
    MemoryArena arena=new MemoryArena();
    Path path=arenaPath(arena,false);
    Vector<Path> moved=new Vector<Path>();
    moved.push(path);
    return 0;
}
""")
    rejects("arena Path cannot transfer out of its lexical binding", *args)


def project_semantics_probes(run, rejects, exe, work):
    project = work / "semantics-project"
    project.mkdir()
    config = project / "project.json"

    def configure(mode):
        settings = {"BuildTool": "Clyth"}
        if mode is not None:
            settings["ModuleSemantics"] = mode
        write_json(config, {"ProjectName": "semantics-probe", "Entry": "main.clyth", "Build": settings})

    assignment = """struct Counter : Protocols(Copyable<Counter>) {
    int32 value;
    Counter deepCopy() { Counter copy=new Counter(); copy.value=this.value; return copy; }
}
int32 observeAssignment() {
    Counter a=new Counter();
    a.value=2;
    Counter b=a;
    b.value=9;
    return a.value;
}
"""
    main = project / "main.clyth"
    main_body = "int32 main() { return observeAssignment(); }\n"
    generated = work / "new project"
    run(exe, "new", generated)
    generated_config = generated / "project.json"
    assert json.loads(generated_config.read_bytes())["Build"]["ModuleSemantics"] == "copy-by-default"
    initial_config = digest(generated_config)
    rejects("File exists", "new", generated)
    assert digest(generated_config) == initial_config
    generated_out = work / "generated-app"
    run(exe, "build", generated, "-o", generated_out)
    assert subprocess.check_output([generated_out], text=True) == "Hello, world!\n"
    (generated / "main.clyth").write_text(assignment + main_body)
    run(exe, "build", generated, "-o", generated_out)
    assert subprocess.run([generated_out]).returncode == 2

    main.write_text(assignment + main_body)
    out = project / "application"
    build = ("build", project, "-o", out)

    def check(expected):
        run(exe, *build)
        assert subprocess.run([out]).returncode == expected
        return json.loads(out.with_suffix(".target.json").read_bytes())

    configure(None)
    copy = check(2)
    old_binary = digest(out)
    configure("copy-by-default")
    assert check(2)["semanticInputSha256"] == copy["semanticInputSha256"]
    configure("share-by-default")
    share = check(9)
    assert copy["moduleSemantics"] == "copy-by-default" and share["moduleSemantics"] == "share-by-default"
    assert copy["semanticInputSha256"] != share["semanticInputSha256"]
    assert digest(out) != old_binary
    assert check(9)["semanticInputSha256"] == share["semanticInputSha256"]
    configure(None)
    assert check(2)["semanticInputSha256"] == copy["semanticInputSha256"]
    assert digest(out) == old_binary
    configure("share-by-default")
    main.write_text("module-semantics: copy-by-default\n" + assignment + main_body)
    assert check(2)["moduleSemantics"] == "copy-by-default"
    configure("copy-by-default")
    main.write_text("module-semantics: share-by-default\n" + assignment + main_body)
    assert check(9)["moduleSemantics"] == "share-by-default"

    # A directory compilation has one resolved mode, with no source offsets
    # added to the individual files in its manifest.
    main.write_text(assignment + main_body)
    (project / "sources.txt").write_text("main.clyth\n")
    configure("share-by-default")
    run(exe, "build", project, "-o", out)
    assert subprocess.run([out]).returncode == 9

    module_source = project / "assignment.clyth"
    module_source.write_text(assignment)
    module = project / "assignment.cmod"
    module_args = ("build-module", module_source, "--name", "assignment", "-o", module)
    configure("copy-by-default")
    run(exe, *module_args)
    old = digest(module)
    mode = subprocess.check_output(["ar", "p", module, "module.bind"], text=True).splitlines()[0].split()[-1]
    assert mode == "C"
    altered = project / "changed-mode.cmod"
    altered.write_bytes(module.read_bytes())
    metadata = subprocess.check_output(["ar", "p", altered, "module.bind"])
    header, newline, rest = metadata.partition(b"\n")
    changed = project / "module.bind"
    changed.write_bytes(header.removesuffix(b" C") + b" S" + newline + rest)
    run("ar", "r", altered, changed)
    main.write_text("import assignment\n" + main_body)
    rejects("Damaged Clyth module: assignment", *build, "--module", f"assignment={altered}")
    configure("share-by-default")
    main.write_text("import assignment\n" + main_body)
    run(exe, *build, "--module", f"assignment={module}")
    assert subprocess.run([out]).returncode == 2
    middle = project / "relay.clyth"
    middle.write_text("import assignment\nint32 relay() { return observeAssignment(); }\n")
    relay = project / "relay.cmod"
    run(exe, "build-module", middle, "--name", "relay", "--module", f"assignment={module}", "-o", relay)
    old_relay = digest(relay)
    run(exe, *module_args)
    assert digest(module) != old
    mode = subprocess.check_output(["ar", "p", module, "module.bind"], text=True).splitlines()[0].split()[-1]
    assert mode == "S"
    main.write_text("import assignment\nimport relay\nint32 main() { return relay(); }\n")
    rejects("Missing or mismatched dependency of relay", *build,
            "--module", f"assignment={module}", "--module", f"relay={relay}")
    run(exe, "build-module", middle, "--name", "relay", "--module", f"assignment={module}", "-o", relay)
    assert digest(relay) != old_relay
    run(exe, *build, "--module", f"assignment={module}", "--module", f"relay={relay}")
    assert subprocess.run([out]).returncode == 9
    main.write_text("import assignment\n" + main_body)
    configure("copy-by-default")
    run(exe, *build, "--module", f"assignment={module}")
    assert subprocess.run([out]).returncode == 9
    configure("invalid")
    rejects("invalid Build.ModuleSemantics", *build, "--module", f"assignment={module}")
    configure("copy-by-default")


def project_migration_probes(run, exe, work):
    # Exercise a maintained multi-module example and an existing regression
    # that deliberately depends on both implicit and explicit copies.
    example = work / "migrated-project-config"
    shutil.copytree(ROOT / "examples/project-config", example)
    app_config = example / "project.json"
    settings = {"ProjectName": "project-config", "Entry": "main.clyth", "Build": {"BuildTool": "Clyth"}}
    write_json(app_config, settings)
    module = work / "migration-config.cmod"
    run(exe, "build-module", example / "config", "--name", "config", "-o", module)
    module_before = digest(module)
    app = work / "migration-example"
    command = ("build", example, "--module", f"config={module}", "-o", app)
    run(exe, *command)
    run(app)
    settings["Build"]["ModuleSemantics"] = "share-by-default"
    write_json(app_config, settings)
    run(exe, *command)
    run(app)
    assert digest(module) == module_before

    project = work / "migrated-generic-copy"
    project.mkdir()
    original = (ROOT / "tests/conformance/generic-copy.clyth").read_text()
    source = project / "main.clyth"
    source.write_text(original)
    config = project / "project.json"
    settings = {"ProjectName": "generic-copy", "Entry": "main.clyth", "Build": {"BuildTool": "Clyth"}}
    write_json(config, settings)
    output = work / "migration-copy"
    command = ("build", project, "-o", output)
    run(exe, *command)
    run(output)
    settings["Build"]["ModuleSemantics"] = "share-by-default"
    write_json(config, settings)
    run(exe, *command)
    assert subprocess.run([output]).returncode == 3, "implicit assignment must alias number"
    old = "Box<int32> copy = number;"
    assert original.count(old) == 1
    source.write_text(original.replace(old, "Box<int32> copy = number.deepCopy();"))
    run(exe, *command)
    run(output)


def arena_map_probes(run, exe, cc, work, manifest):
    source = work / "arena-map.clyth"
    out = work / "arena-map"
    provider = work / "arena-provider.o"
    program = """module-semantics: share-by-default
exception MapProbe { Before, After }
struct Position { int32 x; int32 y; }
struct Path {
    Vector<Position> points;
    Map<int32,int32> labels;
    constructor(int32 mode) {
        view<Vector<Position>> points=this.points;
        points.push(new Position());
        if (mode==1) { raise MapProbe.Before("before map storage"); }
        this.labels.put(1,10);
        if (mode==2) { raise MapProbe.After("after map storage"); }
    }
}
int32 exercise(int32 mode) {
    MemoryArena arena=new MemoryArena();
    Path path=arenaPath(arena,mode);
    Path first=path;
    Path second=path;
    first.labels.put(1,42);
    if (second.labels.get(1)!=42) { return 1; }
    view<Vector<Position>> points=second.points;
    view<Position> saved=points[0];
    saved.x=23;
    path.labels=new Map<int32,int32>();
    if (!second.labels.empty() || saved.x!=23) { return 2; }
    first.labels.put(2,7);
    return second.labels.get(2)-7;
}
int32 main() {
    try { return exercise(MODE); }
    catch (MapProbe.Before e) { return MODE-1; }
    catch (MapProbe.After e) { return MODE-2; }
    catch (Exception e) { return MODE-3; }
}
"""
    audit = work / "arena-map-audit.o"
    audit_provider = work / "arena-map-provider.o"
    run(cc, "-c", HERE / "arena-map-audit.c", "-o", audit)
    run(cc, "-DCLYTH_ARENA_PROBE", "-DCLYTH_ARENA_MAP_AUDIT",
        "-c", HERE / "arena-provider.c", "-o", audit_provider)
    sdk = exe.parent.parent
    for mode, map_count in enumerate((2, 0, 1, 0)):
        source.write_text(program.replace("MODE", str(mode)))
        ir = work / f"path-map-{mode}.ll"
        ir.with_suffix(".clyth").write_bytes(source.read_bytes())
        run(exe, "build", source, "-o", out, "--target-library", manifest, "--link-object", provider,
            "--emit-llvm", ir)
        if mode != 3:
            run(out)
        raw = ir.read_text()
        # Count the grouped Map's backing allocation independently from
        # record descriptors and allocations emitted by other helpers.
        blocks = re.compile(r"^define [^\n]*@k\.status\.[^ (]*\.allocateBlocks\([^\n]*\n.*?^}", re.M | re.S)
        raw, matches = blocks.subn(lambda m: m[0].replace("@malloc(", "@path_audit_map_malloc("), raw)
        assert matches == 1 and "@path_audit_map_malloc(" in raw, "missing Map allocation probe"
        raw = re.sub(r"@(malloc|calloc|realloc|free|d_push)\(",
                     lambda m: "@path_audit_" + m[1].removeprefix("d_") + "(", raw)
        audited_ir = ir.with_suffix(".audit.ll")
        audited_ir.write_text(raw + "\ndeclare ptr @path_audit_map_malloc(i64)\n")
        audited = work / f"path-map-{mode}-audited"
        run(cc, "-Wno-override-module", audited_ir, sdk / "lib/platform.o", sdk / "lib/standard.o",
            audit_provider, audit, sdk / "lib/allocator.o", "-Wl,--gc-sections", "-o", audited)
        env = dict(os.environ)
        env.pop("CLYTH_PATH_FAIL_MAP", None)
        if mode == 3:
            env["CLYTH_PATH_FAIL_MAP"] = "1"
        result = subprocess.run([audited], env=env, capture_output=True, text=True)
        assert result.returncode == 0, (mode, result.returncode, result.stderr)
        assert f"vector=1/1 map={map_count}/{map_count} refused={int(mode == 3)} before arena release\n" in result.stderr, result.stderr
        assert result.stderr.endswith("arena acquired=1 reclaimed=1 blocks=1 freed=1 reservations=1\n"), result.stderr
        ir.with_suffix(".txt").write_text(result.stderr)

    configured = work / "configured-path"
    configured.mkdir()
    write_json(configured / "project.json", {"Build": {"ModuleSemantics": "share-by-default"}})
    plain = configured / "main.clyth"
    plain.write_text(program.removeprefix("module-semantics: share-by-default\n").replace("MODE", "0"))
    executable = configured / "path"
    run(exe, "build", plain, "-o", executable, "--target-library", manifest, "--link-object", provider)
    run(executable)
    receipt = json.loads(executable.with_suffix(".target.json").read_bytes())
    assert receipt["moduleSemantics"] == "share-by-default"


NESTED_PATH = """
exception NestedPathError { Construction, Unwind }
struct Position { int32 x; int32 y; }
struct PathChild { Vector<Position> positions; }
struct Path {
    Vector<Position> points;
    Map<int32,int32> labels;
    PathChild child;
    constructor(int32 mode) {
        view<Vector<Position>> points=this.points;
        points.push(new Position());
        this.labels.put(1,7);
        view<PathChild> child=this.child;
        view<Vector<Position>> positions=child.positions;
        positions.push(new Position());
        if (mode==3) { raise NestedPathError.Construction("after child vector acquisition"); }
    }
}
"""


def nested_path_audit(run, cc, work, sdk, ir, output, arena, extra_objects=()):
    source = ir.read_text()
    map_blocks = re.compile(r"^define [^\n]*@k\.status\.[^ (]*\.allocateBlocks\([^\n]*\n.*?^}", re.M | re.S)
    source, matches = map_blocks.subn(lambda m: m[0].replace("@malloc(", "@path_audit_map_malloc("), source)
    assert matches == 1 and "@path_audit_map_malloc(" in source
    source = re.sub(r"@(malloc|calloc|realloc|free|d_push)\(",
                    lambda m: "@path_audit_" + m[1].removeprefix("d_") + "(", source)
    child_drop = re.compile(r"^define internal void @drop\.PathChild\(ptr %base\) \{\n", re.M)
    source, matches = child_drop.subn(r"\g<0>  call void @path_audit_child_drop()\n", source)
    assert matches == 1
    instrumented = ir.with_suffix(".audit.ll")
    instrumented.write_text(source + "\ndeclare ptr @path_audit_map_malloc(i64)\n"
                            "declare void @path_audit_child_drop()\n")
    objects = [work / "arena-map-provider.o"] if arena else []
    run(cc, "-Wno-override-module", instrumented, sdk / "lib/platform.o", sdk / "lib/standard.o",
        *objects, *extra_objects, work / "arena-map-audit.o", sdk / "lib/allocator.o", "-Wl,--gc-sections", "-o", output)


def nested_path_probes(run, rejects, exe, cc, work, manifest):
    project = work / "nested-path"
    project.mkdir()
    write_json(project / "project.json", {"Build": {"ModuleSemantics": "share-by-default"}})
    source = project / "main.clyth"
    binary = project / "path"
    provider = work / "arena-uninstrumented.o"
    args = ("build", source, "-o", binary, "--target-library", manifest, "--link-object", provider)
    exercise = """
void exercise(int32 mode) {
    MemoryArena arena=new MemoryArena();
    Path path=arenaPath(arena,mode);
    Path first=path;
    Path second=path;
    view<PathChild> writer=first.child;
    view<PathChild> reader=second.child;
    view<Vector<Position>> positions=writer.positions;
    view<Vector<Position>> observed=reader.positions;
    view<Position> before=observed[0];
    before.x=41;
    positions.push(new Position());
    if (observed.size()!=2 || before.x!=41) { raise NestedPathError.Unwind("alias mismatch"); }
    path.labels=new Map<int32,int32>();
    if (before.x!=41 || !second.labels.empty()) { raise NestedPathError.Unwind("unrelated field"); }
    if (mode==1) { return; }
    if (mode==2) { raise NestedPathError.Unwind("after shared append"); }
}
"""
    for mode in range(4):
        main = f"""
int32 main() {{
    try {{ exercise({mode}); }}
    catch (NestedPathError.Construction e) {{
        if (e.message!="after child vector acquisition") {{ return 1; }}
        return {mode}-3;
    }}
    catch (NestedPathError.Unwind e) {{
        if (e.message!="after shared append") {{ return 1; }}
        return {mode}-2;
    }}
    if ({mode}==0 || {mode}==1) {{ return 0; }}
    return 1;
}}
"""
        program = NESTED_PATH + exercise + main
        source.write_text(program)
        (project / f"exit-{mode}.clyth").write_text(program)
        ir = project / f"exit-{mode}.ll"
        run(exe, *args, "--emit-llvm", ir)
        run(binary)
        audit = project / f"exit-{mode}-audit"
        nested_path_audit(run, cc, work, exe.parent.parent, ir, audit, True)
        result = subprocess.run([audit], capture_output=True, text=True, check=True)
        heap = 7 if mode == 3 else 10
        assert f"path heap={heap}/{heap} vector=2/2 map=1/1 refused=0 before arena release" in result.stderr, result.stderr
        assert "child drops=1\n" in result.stderr, result.stderr
        assert "arena acquired=1 reclaimed=1 blocks=1 freed=1 reservations=1" in result.stderr, result.stderr
        ir.with_suffix(".txt").write_text(result.stderr)

    source.write_text(NESTED_PATH + exercise.replace(
        "path.labels=new Map<int32,int32>();", "path.child=new PathChild();") + main)
    (project / "replace-child.clyth").write_bytes(source.read_bytes())
    rejects("CLY2101", *args)
    source.write_text(NESTED_PATH + exercise.replace(
        "path.labels=new Map<int32,int32>();", "arena=null;") + main)
    (project / "release-arena.clyth").write_bytes(source.read_bytes())
    rejects("arenaPath pins its arena", *args)
    # Ending the original binding leaves two names for the entire Path.
    # The child must still be dropped once, before its arena.
    retained = (project / "exit-0.clyth").read_text().replace(
        "path.labels=new Map<int32,int32>();", "path.labels=new Map<int32,int32>(); path=null;")
    source.write_text(retained)
    ir = project / "retained-path.ll"
    run(exe, *args, "--emit-llvm", ir)
    run(binary)
    audit = project / "retained-path-audit"
    nested_path_audit(run, cc, work, exe.parent.parent, ir, audit, True)
    result = subprocess.run([audit], capture_output=True, text=True, check=True)
    assert "path heap=10/10 vector=2/2 map=1/1 refused=0 before arena release" in result.stderr, result.stderr
    assert "child drops=1\n" in result.stderr, result.stderr
    assert "arena acquired=1 reclaimed=1 blocks=1 freed=1 reservations=1" in result.stderr, result.stderr
    ir.with_suffix(".txt").write_text(result.stderr)
    source.write_text(retained.replace("path=null;", "path=null; first=null; second=null;"))
    (project / "release-path.clyth").write_bytes(source.read_bytes())
    rejects("CLY2101", *args)
    for fail in (False, True):
        placements = "\n".join(f"    Path path{i}=arenaPath(arena,{3 if fail and i == 5 else 0});"
                                for i in range(1, 6))
        source.write_text(NESTED_PATH + f"""
int32 growingPath() {{
    MemoryArena arena=new MemoryArena();
    Path first=arenaPath(arena,0);
    view<PathChild> child=first.child;
    view<Vector<Position>> positions=child.positions;
    view<Position> before=positions[0];
    before.x=41;
{placements}
    return before.x-41;
}}
int32 main() {{
    try {{
        return growingPath()+{int(fail)};
    }} catch (NestedPathError.Construction e) {{
        return {int(not fail)};
    }}
}}
""")
        name = "growth-failure" if fail else "growth"
        (project / f"{name}.clyth").write_bytes(source.read_bytes())
        ir = project / f"{name}.ll"
        run(exe, *args, "--emit-llvm", ir)
        run(binary)
        audit = project / f"{name}-audit"
        nested_path_audit(run, cc, work, exe.parent.parent, ir, audit, True)
        result = subprocess.run([audit], capture_output=True, text=True, check=True)
        assert result.stderr == (
            "path heap=42/42 vector=12/12 map=6/6 refused=0 before arena release\n"
            "child drops=6\n"
            "arena acquired=1 reclaimed=1 blocks=2 freed=2 reservations=6\n"
        ), result.stderr
        ir.with_suffix(".txt").write_text(result.stderr)
    source.write_bytes((project / "exit-0.clyth").read_bytes())


def bulk_position_probes(run, rejects, exe, cc, work, arena_target):
    target = work / "bulk-position-target"
    shutil.copytree(arena_target, target)
    sdk = exe.parent.parent
    shutil.copyfile(sdk / "lib/standard.o", target / "native")
    with (target / "prelude").open("ab") as stream:
        for name in ("position-slice.clyth", "owned-position-array.clyth"):
            stream.write(b"\n" + (HERE / name).read_bytes())
    manifest = target / "manifest.json"
    write_json(manifest, json.loads(manifest.read_bytes()) | dict(
        implementation="position-slice-canary", prelude=digest(target / "prelude"), native=digest(target / "native")))
    approvals = sdk / "target-approvals.json"
    write_json(approvals, [*json.loads(approvals.read_bytes()), digest(manifest)])

    evidence = work / "bulk-position"
    evidence.mkdir()
    helper = evidence / "helper.clyth"
    helper.write_text("""
view<PositionSlice> forward(view<PositionSlice> source) {
    return source;
}
int64 inspect(view<PositionSlice> source,int32 index) {
    return cast<int64>(source.xAt(index))*3+cast<int64>(source.yAt(index))*5;
}
""")
    module = evidence / "position_helper.cmod"
    run(exe, "build-module", helper, "--name", "position_helper", "-o", module, "--target-library", manifest)
    app = evidence / "main.clyth"
    out = evidence / "main"
    args = ("build", app, "-o", out, "--module", f"position_helper={module}", "--target-library", manifest,
            "--link-object", work / "arena-provider.o")
    program = """import position_helper
int32 main() {
    MemoryArena arena=new MemoryArena();
    if (architectureArenaReserve(arena,1,99)!=0) { return 1; }
    PositionSlice batch=new PositionSlice(arena,3,false);
    batch.append(2,3);
    view<PositionSlice> borrowed=forward(batch);
    if (inspect(borrowed,0)!=21) { return 2; }
    try {
        if (inspect(borrowed,1)==0) { return 3; }
        return 4;
    } catch (PositionSliceError.Bounds e) {
        if (e.message!="position is not initialized") { return 5; }
    }
    batch.append(4,5);
    batch.append(6,7);
    if (architectureArenaReserve(arena,136,0)<0) { return 6; }
    if (inspect(borrowed,2)!=53) { return 7; }
    try {
        batch.append(1,1);
        return 8;
    } catch (PositionSliceError.Bounds e) { return 0; }
}
"""
    app.write_text(program)
    (evidence / "accepted.clyth").write_text(program)
    run(exe, *args, "--emit-llvm", evidence / "accepted.ll")
    result = subprocess.run([out], capture_output=True, text=True, check=True)
    assert "reservations=3" in result.stderr, result.stderr
    (evidence / "accepted.txt").write_text(result.stderr)
    simple = """import position_helper
int32 main() {
    MemoryArena arena=new MemoryArena();
    PositionSlice batch=new PositionSlice(arena,3,false);
    batch.append(2,3);
    view<PositionSlice> borrowed=forward(batch);
    INVALIDATE
    return cast<int32>(inspect(borrowed,0))-21;
}
"""
    for label, invalidation in (("release", "arena=null;"), ("reset", "arenaReset(arena);")):
        program = simple.replace("INVALIDATE", invalidation)
        app.write_text(program)
        (evidence / f"reject-{label}.clyth").write_text(program)
        rejects("record contains an expired view", *args)
    program = simple.replace("INVALIDATE", "arenaReset(arena);").replace(
        "return cast<int32>(inspect(borrowed,0))-21;",
        "PositionSlice fresh=new PositionSlice(arena,1,false); fresh.append(7,2); return fresh.xAt(0)*3+fresh.yAt(0)*5-31;")
    app.write_text(program)
    run(exe, *args)
    run(out)
    app.write_text(simple.replace("int32 main()", "view<PositionSlice> escape()").replace(
        "INVALIDATE", "").replace("return cast<int32>(inspect(borrowed,0))-21;", "return borrowed;") +
        "int32 main() { return 0; }\n")
    rejects("returned view outlives local backing", *args)
    app.write_text("""PositionSlice escape() {
    MemoryArena arena=new MemoryArena();
    PositionSlice batch=new PositionSlice(arena,1,false);
    return batch;
}
int32 main() { return 0; }
""")
    rejects("returned view outlives local backing", *args)
    app.write_text("""int32 main() {
    MemoryArena arena=new MemoryArena();
    PositionSlice batch=new PositionSlice(arena,1,false);
    arenaReset(arena);
    PositionSlice fresh=new PositionSlice(arena,1,false);
    batch.append(2,3);
    return 0;
}
""")
    rejects("record contains an expired view", *args)
    for kind, setup in (
        ("OwnedPositionArray", "OwnedPositionArray batch=new OwnedPositionArray(2);"),
        ("PositionSlice", "MemoryArena arena=new MemoryArena(); PositionSlice batch=new PositionSlice(arena,2,false);"),
    ):
        program = f"""int32 main() {{
    {setup}
    batch.append(1,2);
    batch.append(3,4);
    batch.rewind();
    batch.append(5,6);
    if (batch.xAt(0)!=5 || batch.yAt(0)!=6) {{ return 1; }}
    try {{ return batch.xAt(1)+20; }}
    catch (PositionSliceError.Bounds e) {{ return 0; }}
}}
"""
        (evidence / f"{kind}-rewind.clyth").write_text(program)
        app.write_text(program)
        run(exe, *args)
        run(out)
    app.write_text("""int32 main() {
    OwnedPositionArray original=new OwnedPositionArray(1);
    OwnedPositionArray copy=original;
    return 0;
}
""")
    rejects("does not implement requested Copyable", *args)
    app.write_text("""int32 main() {
    MemoryArena arena=new MemoryArena();
    try { PositionSlice batch=new PositionSlice(arena,3,false); }
    catch (PositionSliceError.Allocation e) { return 0; }
    return 1;
}
""")
    run(exe, *args)
    result = subprocess.run([out], env=os.environ | {"CLYTH_POSITION_FAIL_RESERVE": "1"},
                            capture_output=True, text=True, check=True)
    assert result.stderr == "arena acquired=1 reclaimed=1 blocks=0 freed=0 reservations=0\n", result.stderr
    (evidence / "allocation-failure.txt").write_text(result.stderr)
    app.write_text("""int32 main() {
    MemoryArena arena=new MemoryArena();
    PositionSlice empty=new PositionSlice(arena,0,false);
    try { if (empty.yAt(0)==0) { return 1; } }
    catch (PositionSliceError.Bounds e) {
        try { PositionSlice tooLarge=new PositionSlice(arena,268435455,false); }
        catch (PositionSliceError.Size sizeError) { return 0; }
    }
    return 2;
}
""")
    run(exe, *args)
    run(out)


def grouped_position_probes(run, exe, cc, work, direct=False, deferred=False):
    lane = "deferred-position" if deferred else ("direct-position" if direct else "grouped-position")
    target = work / f"{lane}-target"
    shutil.copytree(work / "bulk-position-target", target)
    sdk = exe.parent.parent
    with (target / "prelude").open("ab") as stream:
        stream.write(b"\nstruct intrinsic_EnableLocalBatchPlacement {}\n")
        if direct:
            stream.write(b"struct intrinsic_EnableDirectLocalBatch {}\n")
        if deferred:
            stream.write(b"struct intrinsic_EnableDeferredLocalBatchFill {}\n")
    manifest = target / "manifest.json"
    write_json(manifest, json.loads(manifest.read_bytes()) | dict(
        implementation=lane + "-canary", prelude=digest(target / "prelude")))
    approvals = sdk / "target-approvals.json"
    write_json(approvals, [*json.loads(approvals.read_bytes()), digest(manifest)])
    evidence = work / lane
    evidence.mkdir()
    source = evidence / "proof.clyth"
    kernel = (HERE / "position-batch.clyth").read_text().split("int32 main()", 1)[0]
    main = "int32 main() { return cast<int32>(positionBatch(8,0))-364; }\n"
    append_fault = """int32 main() {
        try { int64 result=positionBatch(80,0); return 1; }
        catch (Exception e) { return 0; }
    }
"""
    # One element has been removed from the directory and has its own drop.
    # The scalar read by itself is harmless, but the transfer defeats grouping.
    cut = kernel.index("    int64 checksum=0;")
    escaping = kernel[:cut] + "    Position removed=positions.transfer(0);\n    return cast<int64>(removed.x);\n}\n"
    append_failure = {"CLYTH_GROUP_FAIL_APPEND": "1"}
    if direct:
        append_failure["CLYTH_GROUP_FAIL_RESERVE"] = "1"
    variants = (
        ("normal", kernel + main, True, {}),
        ("early", kernel.replace("    int64 checksum=0;", "    if (seed==0) { return 364; }\n    int64 checksum=0;") + main, True, {}),
        ("fallback", kernel + main, True, {"CLYTH_GROUP_FAIL_RESERVE": "1"}),
        ("partial", kernel + append_fault, True, append_failure),
        ("independent", escaping + "int32 main() { return cast<int32>(positionBatch(8,0)); }\n", False, {}),
    )
    if deferred:
        throwing = """exception FillProbe { Stop }
int32 seed(int32 index) {
    if (index==2) { raise FillProbe.Stop("during initialization"); }
    return index+1;
}
""" + kernel.replace("p.x=index+seed;", "p.x=seed(index);") + """
int32 main() {
    try { int64 value=positionBatch(8,0); return 1; }
    catch (FillProbe.Stop e) {
        if (e.message!="during initialization") { return 2; }
        return 0;
    }
}
"""
        early_fill = kernel.replace("        index=index+1;",
                                    "        if (index==2) { return 364; }\n        index=index+1;", 1)
        observed_prefix = kernel.replace("        Position p=new Position();",
                                         "        if (positions.size()!=index) { return -1; }\n"
                                         "        Position p=new Position();", 1)
        variants += (
            ("throwing-fill", throwing, True, {}),
            ("early-fill", early_fill + main, False, {}),
            ("observed-prefix", observed_prefix + main, False, {}),
        )
    args = ("--target-library", manifest, "--link-object", work / "arena-uninstrumented.o")
    lib = sdk / "lib"
    for name, program, grouped, faults in variants:
        source.write_text(program)
        (evidence / f"{name}.clyth").write_text(program)
        binary = evidence / name
        ir = binary.with_suffix(".ll")
        run(exe, "build", source, "-o", binary, "--emit-llvm", ir, *args)
        if not faults:
            run(binary)
        raw = ir.read_text()
        assert ("%local.batch = alloca ptr" in raw) == grouped, name
        fill = re.search(r"^  %batch\.view\.\d+ = getelementptr %T\.Position,ptr ", raw, re.M)
        deferred_case = deferred and grouped and name!="throwing-fill"
        assert bool(fill) == deferred_case, name
        opt = ir.with_suffix(".opt.ll")
        run(cc, "-S", "-emit-llvm", "-Wno-override-module", ir, "-o", opt)
        body = re.compile(r"^define [^\n]*@(?:k\.result\.positionBatch|dir\.cleanup\.\d+|dir\.append)\([^\n]*\n.*?^}", re.M | re.S)
        audit = body.sub(lambda m: m[0].replace("@malloc(", "@clyth_arch_grouped_positions_malloc(")
                         .replace("@free(", "@clyth_arch_grouped_positions_free(")
                         .replace("@d_push(", "@clyth_arch_grouped_positions_push("), raw)
        audited = ir.with_suffix(".audit.ll")
        audited.write_text(audit + "\ndeclare ptr @clyth_arch_grouped_positions_malloc(i64)\n"
                           "declare void @clyth_arch_grouped_positions_free(ptr)\n"
                           "declare void @clyth_arch_grouped_positions_push(ptr,ptr)\n")
        audit_binary = binary.with_suffix(".audit")
        run(cc, "-Wno-override-module", audited, lib / "platform.o", lib / "standard.o",
            work / "arena-provider.o", lib / "allocator.o", "-Wl,--gc-sections", "-o", audit_binary)
        result = subprocess.run([audit_binary], env=os.environ | faults, capture_output=True, text=True, check=True)
        if name=="fallback":
            expected = "grouped positions=0/0 separate=8/8"
        elif name=="partial" and direct:
            expected = "grouped positions=0/0 separate=65/65"
        elif name=="early-fill":
            expected = "grouped positions=0/0 separate=3/3"
        elif name in ("independent", "observed-prefix"):
            # Taking the element out of the directory uses a separate raw free
            # in the function, also covered by the audit above.
            expected = "grouped positions=0/0 separate=8/8"
        else:
            expected = "grouped positions=1/1 separate=0/0"
        assert expected in result.stderr, (name, result.stderr)
        if direct and name in ("normal", "early", "throwing-fill"):
            assert "directory growth calls=0" in result.stderr, result.stderr
        if name in ("fallback", "independent", "early-fill", "observed-prefix") or (name=="normal" and not direct):
            assert "directory growth calls=1" in result.stderr, result.stderr
        binary.with_suffix(".txt").write_text(result.stderr)

    source.write_text("""struct Position { int32 x; int32 y; }
int32 localPosition(int32 value) {
    Position point=new Position();
    point.x=value;
    return point.x;
}
int32 main() { return localPosition(17)-17; }
""")
    (evidence / "stack.clyth").write_bytes(source.read_bytes())
    output = evidence / "stack"
    stack_ir = output.with_suffix(".ll")
    run(exe, "build", source, "-o", output, "--emit-llvm", stack_ir, *args)
    run(output)
    raw = stack_ir.read_text().split("@k.result.localPosition(", 1)[1].split("\n}", 1)[0]
    assert "alloca %T.Position" in raw and "@malloc" not in raw

    # Read the same logical object through two names, visit the last object
    # before the first, and verify that the virtual directory exposes size.
    indexed = kernel[:cut] + """    int32 other=count-1;
    view<Position> last=positions[other];
    view<Position> first=positions[0];
    view<Position> again=positions[other];
    return cast<int64>(last.x+again.y+first.x+positions.size());
}
int32 main() { return cast<int32>(positionBatch(8,3))-32; }
"""
    (evidence / "indices.clyth").write_text(indexed)
    source.write_text(indexed)
    run(exe, "build", source, "-o", output, *args)
    run(output)
    checked = kernel[:cut] + """    view<Position> outside=positions[seed];
    return cast<int64>(outside.x);
}
int32 main() {
    try { int64 value=positionBatch(8,8); return 1; }
    catch (Exception upper) {
        if (upper.message!="directory index out of range") { return 2; }
    }
    try { int64 value=positionBatch(8,-1); return 3; }
    catch (Exception lower) {
        if (lower.message!="directory index out of range") { return 4; }
    }
    return 0;
}
"""
    (evidence / "bounds.clyth").write_text(checked)
    source.write_text(checked)
    run(exe, "build", source, "-o", output, *args)
    run(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portable-sdk", type=Path, help="extracted qualified Clyth 1.0.0 portable SDK")
    parser.add_argument("--baseline-sdk", type=Path, help="prefix of a source-built qualified Clyth 1.0.0 SDK")
    parser.add_argument("--self-host", action="store_true", help="verify two successive experimental compiler generations")
    parser.add_argument("--default-target-manifest", type=Path, help="independently built target to install in the candidate")
    parser.add_argument("--default-target-sha256", help="reviewed SHA-256 of that exact manifest")
    parser.add_argument("--sdk-output", type=Path, help="only build the two verified self-host generations in a fresh directory")
    options = parser.parse_args()
    if bool(options.default_target_manifest) != bool(options.default_target_sha256):
        parser.error("supply both --default-target-manifest and --default-target-sha256")
    release = json.loads((ROOT / "tests/release/v1-array-types.json").read_bytes())
    baseline = ROOT / "dist/clythc"
    if options.portable_sdk:
        baseline = options.portable_sdk / "lib/clyth/releases" / release["release"] / "bin/clythc"
    if options.baseline_sdk:
        baseline = options.baseline_sdk / "bin/clythc"
    baseline = baseline.resolve(strict=True)
    for path in ("bin/clythc", "libexec/frontend", "lib/platform.o", "lib/standard.o", "lib/allocator.o"):
        if digest(baseline.parents[1] / path) != release["assets"][path]:
            raise SystemExit(f"unqualified V1.0.0 SDK member: {path}")
    AREA.mkdir(parents=True, exist_ok=True)
    if options.sdk_output:
        work = options.sdk_output.resolve()
        work.mkdir()
    else:
        work = Path(tempfile.mkdtemp(dir=AREA))
    sdk = work / "clyth-experimental"
    shutil.copytree(baseline.parents[1], sdk, symlinks=True,
                    ignore=shutil.ignore_patterns("zig"))
    arch = os.uname().machine
    (sdk / "zig").symlink_to((baseline.parents[1] / "zig").resolve(), target_is_directory=True)
    cc = sdk / "libexec/zig-c.sh"
    env = os.environ | {"TMPDIR": str(work), "ZIG_GLOBAL_CACHE_DIR": str(AREA / "zig-global"),
                        "ZIG_LOCAL_CACHE_DIR": str(AREA / "zig-local"), "CLYTH_ZIG_TARGET": arch + "-linux-musl",
                        "CLYTH_PRODUCTION_LTO": "off"}

    def run(*args):
        subprocess.run(args, cwd=work, env=env, check=True)

    ir = work / "frontend.ll"
    sources = work / "selfhost"
    copy_frontend(sources)
    target_inputs = work / "target-inputs"
    run(sys.executable, "-B", HERE / "target-library.py", "--prepare-stdlib-inputs", ROOT, target_inputs)
    run(baseline, "emit-llvm", sources, "-o", ir)
    lib = sdk / "lib"
    # The pinned host keeps its allocator. Build the v1.1 target's private
    # copy from the very same upstream sources. Full small-object pages move
    # out of the search queue immediately, subject to mimalloc's adaptive
    # cross-thread reuse policy. Smaller slices and an initial reservation
    # of 128 MiB reduce unused space before a new region is touched. Keep
    # small-page metadata out of the payload so a full page holds an exact
    # number of power-of-two blocks. Node sizes and the malloc ABI stay fixed.
    mi = ROOT / "third-party/mimalloc"
    allocator = lib / "allocator.o"
    run(cc, "-g0", "-DNDEBUG", "-DMI_STATIC_LIB", "-DMI_MALLOC_OVERRIDE",
        "-DMI_DEFAULT_PAGE_FULL_RETAIN=0", "-DMI_ARENA_SLICE_SHIFT=15",
        "-DMI_DEFAULT_ARENA_RESERVE=131072", "-DMI_OPT_FREE_SMALL=0", "-I" + str(mi / "include"), "-I" + str(mi / "src"),
        "-ffunction-sections", "-fdata-sections", "-c", ROOT / "runtime/allocator.c", "-o", allocator)
    run(ROOT / "scripts/audit_no_gnu_abi.sh", allocator)
    run(cc, "-g0", "-fno-builtin", "-pthread", ROOT / "tests/conformance/allocator-abi.c",
        allocator, "-o", work / "allocator-abi")
    run(work / "allocator-abi")
    link_frontend(run, cc, lib, ir, sdk / "libexec/frontend")
    shutil.copy2(HERE / "target-library.py", sdk / "libexec")
    run(sys.executable, "-B", HERE / "openssl/provider.py", cc, arch + "-linux-musl", lib / "openssl")
    target = sdk / "targets/stdlib/1.1.0"
    if options.default_target_manifest:
        run(sys.executable, "-B", HERE / "target-library.py", "--stage-default-target",
            options.default_target_manifest.resolve(strict=True), options.default_target_sha256,
            arch + "-linux-musl", "1.1.0", target)
    else:
        run(sys.executable, "-B", HERE / "target-library.py", "--build-target-library", target_inputs, cc,
            arch + "-linux-musl", "1.1.0", target)
    prelude = (target / "prelude").read_bytes()
    frozen = ROOT / "stdlib"
    frozen_prelude = b"\n".join((frozen / name).read_bytes() for name in (frozen / "sources.txt").read_text().splitlines())
    if hashlib.sha256(frozen_prelude).hexdigest() != release["prelude_sha256"]:
        raise ValueError("published V1 prelude differs from the qualified input")
    if b"intrinsic_struct " in prelude:
        raise ValueError("rev2 target library still declares a privileged struct")

    default = json.loads((target / "manifest.json").read_bytes())
    (sdk / "target-library.json").symlink_to("targets/stdlib/1.1.0/manifest.json")
    # Existing native audit and CDB entry points can find this SDK's target
    # object at the familiar path without a second bundled copy.
    (lib / "standard.o").unlink()
    (lib / "standard.o").symlink_to("../targets/stdlib/1.1.0/native")
    source = (target_inputs / "runtime/platform.c").read_text()
    start = source.index("uint64_t clyth_nativeMonotonicNanos(void) {")
    end = source.index("\n}", start) + 2
    replacement = "uint64_t clyth_nativeMonotonicNanos(void) { return UINT64_C(123456789); }"
    (work / "platform.c").write_text(source[:start] + replacement + source[end:] +
                                     "\n" + (ROOT / "runtime/routines.c").read_text())
    variant = work / "alternate"
    variant.mkdir()
    run(cc, "-g0", "-ffunction-sections", "-fdata-sections", "-I" + str(ROOT / "runtime"),
        "-I" + str(ROOT / "third-party/rapidhash"), "-c", work / "platform.c", "-o", variant / "native")
    (variant / "prelude").write_bytes(prelude)
    shutil.copy2(target / "notices", variant)
    manifest = variant / "manifest.json"
    write_json(manifest, default | dict(implementation="native-link-canary", native=digest(variant / "native")))
    write_json(sdk / "target-approvals.json", [digest(manifest)])
    install_driver(sdk)
    (sdk / "bootstrap-receipt.json").rename(sdk / "host-bootstrap-receipt.json")
    write_json(sdk / "bootstrap-receipt.json", {
        "release": "v1.1.0", "status": "stable", "converged": False,
        "allocatorSha256": digest(allocator), "mimallocDefaultPageFullRetain": 0,
        "mimallocSliceShift": 15, "mimallocInitialReserveKiB": 131072, "mimallocOptFreeSmall": False,
        "bootstrapHost": release["release"], "bootstrapHostFrontendSha256": release["assets"]["libexec/frontend"],
        "frontendSha256": digest(sdk / "libexec/frontend"), "stage1LlvmSha256": digest(ir),
        "defaultTargetManifestSha256": digest(sdk / "target-library.json"),
        "compilerSources": {name: digest(sources / name) for name in
                            ["sources.txt", *(sources / "sources.txt").read_text().splitlines()]},
    })
    if options.sdk_output:
        successive_frontends(run, sdk, sources, work)
        print(work)
        return
    exe = sdk / "bin/clythc"
    probe = work / "probe.clyth"
    probe.write_text("int32 main() { if (monotonicNanos() == cast<uint64>(123456789)) { return 42; } return 0; }\n")
    before = digest(sdk / "libexec/frontend")
    for label, expected, args in (("default", 0, []), ("alternate", 42, ["--target-library", manifest])):
        output = work / label / "probe"
        output.parent.mkdir(exist_ok=True)
        run(exe, "build", probe, "-o", output, *args)
        assert subprocess.run([output]).returncode == expected
        metadata = json.loads(output.with_suffix(".target.json").read_bytes())
        assert metadata["compiler"] == before
    assert before == digest(sdk / "libexec/frontend")
    module = work / "number.clyth"
    module.write_text("int32 number() { return 7; }\n")
    binding = work / "number.cmod"
    run(exe, "build-module", module, "--name", "numbers", "-o", binding)
    consumer = work / "consumer.clyth"
    consumer.write_text("import numbers\nint32 main() { return number()-7; }\n")
    program = work / "consumer"
    args = ("build", consumer, "-o", program, "--module", f"numbers={binding}")
    run(exe, *args, "--target-library", manifest)
    run(program)

    revised = work / "revised"
    shutil.copytree(variant, revised)
    with (revised / "prelude").open("ab") as stream:
        stream.write(b"\nint32 architecturePreludeProbe() { return 219; }\n"
                     b"int32 architectureMappedRead(view<DMABuffer> owner,int32 offset) { return intrinsic_MappedRead(owner,offset); }\n")
    revised_manifest = revised / "manifest.json"
    write_json(revised_manifest, default | dict(implementation="external-prelude-canary",
               prelude=digest(revised / "prelude"), native=digest(revised / "native")))
    write_json(sdk / "target-approvals.json", [digest(manifest), digest(revised_manifest)])
    probe.write_text("int32 main() { return architecturePreludeProbe()-219; }\n")
    mapped_provider = work / "mapped-provider.o"
    run(cc, "-c", HERE / "mapped-provider.c", "-o", mapped_provider)
    run(exe, "build", probe, "-o", program, "--target-library", revised_manifest, "--link-object", mapped_provider)
    run(program)

    diagnostic_count = 0

    def rejects(message, *args):
        nonlocal diagnostic_count
        result = subprocess.run([exe, *args], cwd=work, env=env, capture_output=True, text=True)
        assert result.returncode and message in result.stderr, result.stderr
        diagnostic_count += 1
        (work / f"rejection-{diagnostic_count}.txt").write_text(result.stderr)

    bad_target = work / "incompatible-target"
    shutil.copytree(variant, bad_target)
    bad_manifest = bad_target / "manifest.json"
    write_json(bad_manifest, default | {"abi": "unsupported"})
    write_json(sdk / "target-approvals.json", [digest(manifest), digest(revised_manifest), digest(bad_manifest)])
    rejects("incompatible target abi", "check", probe, "--target-library", bad_manifest)
    native = variant / "native"
    hidden = native.with_suffix(".hold")
    native.rename(hidden)
    try:
        rejects("missing target payload", "check", probe, "--target-library", manifest)
    finally:
        hidden.rename(native)

    project = work / "target selection project"
    run(exe, "new", project)
    shutil.copyfile(work / "default/probe.target.json", work / "default-target-receipt.json")
    (project / "main.clyth").write_text(
        "int32 main() { if (monotonicNanos() == cast<uint64>(123456789)) { return 42; } return 0; }\n")
    for label, expected, selection in (("default", 0, ()), ("alternate", 42, ("--target-library", manifest))):
        program = project / label
        run(exe, "build", project, "-o", program, *selection)
        assert subprocess.run([program]).returncode == expected
    program = work / "consumer"

    copy = work / "copy-config.clyth"
    code = b"int32 main() { int32[] a=[1]; int32[] b=a; b[0]=2; return a[0]-1; }\n"
    copy.write_bytes(b"module-semantics: copy-by-default\n" + code)
    run(exe, "build", copy, "-o", program)
    run(program)
    copy.write_bytes(b"module-semantics: unknown\n" + code)
    rejects("unknown module semantic configuration", "build", copy, "-o", program)
    rejects("Incompatible Clyth module", *args, "--target-library", revised_manifest)
    with (revised / "prelude").open("ab") as stream:
        stream.write(b"// unapproved change\n")
    rejects("stale target payload", "check", probe, "--target-library", revised_manifest)
    (revised / "prelude").write_bytes((revised / "prelude").read_bytes().removesuffix(b"// unapproved change\n"))
    assert before == digest(sdk / "libexec/frontend")

    array_probe = work / "placement.clyth"
    array_probe.write_text("""
int32 main() {
    uint8[] bytes = new uint8[](16);
    int32 index = cast<int32>(monotonicNanos() % 32);
    if (index >= 16) { return 1; }
    bytes[index] = 23;
    return cast<int32>(bytes[7]);
}
""")
    for label, compiler in (("production", baseline), ("experimental", exe)):
        output = work / f"{label}-placement.ll"
        run(compiler, "emit-llvm", array_probe, "-o", output)
        run(cc, "-S", "-Wno-override-module", output, "-o", work / f"{label}-placement.s")
    control = (work / "production-placement.ll").read_text()
    candidate = (work / "experimental-placement.ll").read_text()
    assert " = alloca [16 x i8]" not in control and " = alloca [16 x i8]" in candidate
    run(exe, "build", HERE / "bounded-buffer.clyth", "-o", work / "bounded-buffer")
    run(work / "bounded-buffer")
    invalid = ROOT / "tests/conformance/captured-dangling.clyth"
    rejects("CLY2101", "build", invalid, "-o", work / "dangling")
    backing_probes(run, rejects, exe, cc, work, revised_manifest)
    projected_probes(run, rejects, exe, work)
    arena_target = work / "arena-target"
    shutil.copytree(variant, arena_target)
    with (arena_target / "prelude").open("ab") as stream:
        stream.write(b"""
struct MemoryArena {
    int32* memory;
    constructor() {
        memory=acquireDMARegion();
        intrinsic_OnFree(memory,releaseDMARegion);
    }
}
int32 architectureArenaReserve(view<MemoryArena> owner,int32 count,int32 first) {
    return intrinsic_ArenaReserve(owner,count,first);
}
int32 architectureArenaRead(view<MemoryArena> owner,int32 start,int32 extent,int32 offset) {
    return intrinsic_ArenaRead(owner,start,extent,offset);
}
""")
    arena_manifest = arena_target / "manifest.json"
    write_json(arena_manifest, default | dict(implementation="lexical-arena-canary",
               prelude=digest(arena_target / "prelude"), native=digest(arena_target / "native")))
    write_json(sdk / "target-approvals.json", [digest(manifest), digest(revised_manifest), digest(arena_manifest)])
    arena_probes(run, rejects, exe, cc, work, arena_manifest)
    arena_codegen(run, exe, cc, work, arena_manifest)
    join_probes(run, rejects, exe, work)
    share_probes(run, rejects, exe, work)
    run(sys.executable, "-B", HERE / "null-lifetime.py", exe, work / "null-lifetime")
    run(sys.executable, "-B", HERE / "shared-branch-release.py", exe, work / "shared-branch-release")
    run(sys.executable, "-B", HERE / "scope-proof.py", exe, work / "scope-proof")
    run(sys.executable, "-B", HERE / "exit-proof.py", exe, work / "exit-proof")
    run(sys.executable, "-B", HERE / "loop-callback.py", exe, work / "loop-callback")
    run(sys.executable, "-B", HERE / "loop-captures.py", exe, work / "loop-captures")
    run(sys.executable, "-B", HERE / "bounded-ownership.py", exe, work / "bounded-ownership")
    run(sys.executable, "-B", HERE / "linked-views.py", sdk, work / "linked-views")
    run(sys.executable, "-B", HERE / "stdlib-package/verify-native-records.py",
        "--sdk", sdk, "--work", work / "native-records")
    run(sys.executable, "-B", HERE / "vector-clear.py", sdk, work / "vector-clear")
    collection_binding_probes(run, rejects, exe, work)
    related_branch_probes(run, rejects, exe, work)
    consuming_call_probes(run, rejects, exe, work)
    conditional_clear_probes(run, rejects, exe, work)
    share_join_probes(run, rejects, exe, work)
    arena_share_boundary(run, rejects, exe, work, arena_manifest)
    typed_arena_probes(run, rejects, exe, cc, work, arena_manifest)
    arena_path_probes(run, rejects, exe, cc, work, arena_manifest)
    project_semantics_probes(run, rejects, exe, work)
    inferred_view_probes(run, rejects, exe, work)
    selected_access_probes(run, rejects, exe, work)
    joined_owner_construction_probes(run, exe, work)
    copy_elision_probe(run, exe, cc, work)
    compiler_plan_workload(run, rejects, exe, work)
    project_migration_probes(run, exe, work)
    arena_map_probes(run, exe, cc, work, arena_manifest)
    nested_path_probes(run, rejects, exe, cc, work, arena_manifest)
    bulk_position_probes(run, rejects, exe, cc, work, arena_target)
    grouped_position_probes(run, exe, cc, work)
    grouped_position_probes(run, exe, cc, work, direct=True)
    grouped_position_probes(run, exe, cc, work, direct=True, deferred=True)
    run(sys.executable, "-B", HERE / "frame-reader/verify.py", sdk, work / "frame-reader")
    if options.self_host:
        compiler = successive_frontends(run, sdk, sources, work)
        run(compiler, "build", project, "-o", work / "selfhost-project")
        run(work / "selfhost-project")
        run(sys.executable, "-B", HERE / "frame-reader/verify.py", compiler.parent.parent, work / "selfhost-frame-reader")
    selected_sdk = compiler.parent.parent if options.self_host else sdk
    if not options.default_target_manifest:
        # The checkout must supply the same text helpers as the distributed core.
        text_probe = work / "text-streams.clyth"
        text_probe.write_text(r"""int32 main() {
    writeTextFile("roundtrip.txt", "first");
    if (readTextFile("roundtrip.txt") != "first") { return 1; }
    FileStream output = new FileStream("roundtrip.txt", "wb");
    output.writeLine("second");
    output.close();
    FileStream input = new FileStream("roundtrip.txt", "rb");
    string line = input.readText(32);
    input.close();
    if (line != "second\n") { return 2; }
    return 0;
}
""")
        run(selected_sdk / "bin/clythc", "build", text_probe, "-o", work / "text-streams")
        run(work / "text-streams")
    for probe in ("owned-child", "conditional-factory", "late-borrow"):
        run(sys.executable, "-B", HERE / "frame-reader" / (probe + ".py"), selected_sdk, work / probe)
    run(sys.executable, "-B", HERE / "returned-views.py", selected_sdk / "bin/clythc", work / "returned-views")
    run(sys.executable, "-B", HERE / "share-signatures.py", selected_sdk / "bin/clythc", work / "share-signatures")
    run(sys.executable, "-B", HERE / "worker-effects.py", selected_sdk / "bin/clythc", work / "worker-effects")
    run(sys.executable, "-B", HERE / "text-concat.py", selected_sdk / "bin/clythc", work / "text-concat")
    run(sys.executable, "-B", HERE / "returned-choice.py", selected_sdk / "bin/clythc", work / "returned-choice")
    # Keep optional preludes and audit counters out of the distributable SDK.
    run(sys.executable, "-B", HERE / "scoped-store.py", selected_sdk, work / "scoped-store")
    print(work)


if __name__ == "__main__":
    main()
