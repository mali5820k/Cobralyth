#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Select an explicitly approved target library for the v1.1.0 SDK driver."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def installed_target(pin):
    if not isinstance(pin, str) or not re.fullmatch(r"[a-f0-9]{64}", pin):
        raise ValueError("expected a lowercase SHA-256 target library manifest pin")
    data = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local/share"))
    if not data.is_absolute():
        raise ValueError("XDG_DATA_HOME must be an absolute path")
    return data / "clyth/targets" / pin / "manifest.json"


def payloads(resolved, directory):
    names = ["prelude", "native"]
    if "notices" in resolved:
        names.append("notices")
    for name in names:
        payload = directory / name
        if not payload.is_file():
            raise ValueError(f"missing target payload: {payload}")
        data = payload.read_bytes()
        if not data or digest(data) != resolved[name]:
            raise ValueError("stale target payload: " + name)
        if name == "notices":
            bundle = json.loads(data)
            if bundle.get("schemaVersion") != 1 or not isinstance(bundle.get("components"), list):
                raise ValueError("invalid target library notices")
        yield name, data


def compatible(sdk, selected):
    default = json.loads((sdk / "target-library.json").read_bytes())
    for key in ("schema", "target", "abi", "semantics"):
        if selected[key] != default[key]:
            raise ValueError("incompatible target " + key)
    features = selected.get("requiredCompilerFeatures", [])
    if not isinstance(features, list) or any(item != "approved-stdlib-records" for item in features):
        raise ValueError("unsupported target library compiler feature")


def install_target(sdk, manifest, pin):
    """An explicit install with an independently supplied pin grants prelude trust."""
    destination = installed_target(pin)
    raw = manifest.read_bytes()
    if digest(raw) != pin:
        raise ValueError("target library manifest does not match the supplied SHA-256")
    selected = json.loads(raw)
    compatible(sdk, selected)
    destination.parent.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent.parent) as temp:
        staged = Path(temp) / "target"
        staged.mkdir()
        for name, data in payloads(selected, manifest.parent):
            (staged / name).write_bytes(data)
        (staged / "manifest.json").write_bytes(raw)
        try:
            staged.rename(destination.parent)
        except OSError:
            if not destination.is_file() or destination.read_bytes() != raw:
                raise
            for _ in payloads(selected, destination.parent):
                pass
    print(destination)


def enclosing_project(source):
    if not source:
        return None
    folder = source if source.is_dir() else source.parent
    for parent in (folder, *folder.parents):
        config = parent / "project.json"
        if config.is_file():
            return config
        if (parent / "package.json").is_file():
            # A manually copied or locked package has its own semantic defaults,
            # even when its source directory is nested inside a consumer project.
            return None
    return None


def project_target(source):
    config = enclosing_project(source)
    if config:
        setting = read_project(config).get("Build", {})
        return installed_target(setting["StandardLibrary"]) if "StandardLibrary" in setting else None
    return None


def package_target(sdk, source, args):
    # The driver checks all option arities again on the final application.
    options = iter(args)
    selected = None
    flags = {"--stdin", "--buffers-stdin", "--optimization-remarks", "--warnings-as-errors"}
    for name in options:
        if name in flags:
            continue
        value = next(options, None)
        if value is None:
            raise ValueError(f"{name} requires a value")
        if name == "--target-library":
            if selected is not None:
                raise ValueError("duplicate --target-library")
            selected = Path(value)
    path = selected or project_target(source.resolve()) or sdk / "target-library.json"
    print(path.resolve(strict=True))


# The private row result in this exact implementation is zero on a miss and
# addresses the mapped scalar on a hit. Matching public names or installing
# a compatible target cannot establish its private representation.
QUALIFIED_GROUPED_ROW_PRELUDES = frozenset({
    "5b0e7d4b7a67bca61ca92ac028489b450b337c1b8cb77bc8371d605b7ba9fb50",
    "9925fdb865e8f9c411d603f32cd9d34820eadf2d1f0b65d4e7e384a70e5cce48",
    "4a4506cf8a04a5edfd8e0f95da4b1620a178e4235ca516b135e75754fc85bfde",
    "80f683822fa56dab645a205d6559f067abc2b68890e923b1e454c1de4f8b8ac4",
})


def check_package_members(folder):
    # Validate logical package names and relative members. The filesystem
    # prefix belongs to the user, and can contain spaces.
    metadata = folder / "package.json"
    if not metadata.is_file():
        return
    package = json.loads(metadata.read_bytes())
    name = package.get("name")
    if not isinstance(name, str) or not name or any(c.isspace() for c in name):
        raise ValueError("expected a package name without whitespace")
    resources = package.get("resources", [])
    if not isinstance(resources, list):
        raise ValueError("expected a list of package resources")
    inventory = folder / "sources.txt"
    paths = inventory.read_bytes().decode("utf-8").split("\n") if inventory.is_file() else []
    for path in paths + resources:
        if not isinstance(path, str) or any(c.isspace() for c in path):
            raise ValueError(f"package paths cannot contain whitespace: {path!r}")


def select(sdk, work, manifest, source=None):
    if source and source.is_dir():
        check_package_members(source)
    default = (sdk / "target-library.json").resolve(strict=True)
    automatic = project_target(source) if not manifest else None
    path = Path(manifest) if manifest else (automatic or default)
    if automatic and not automatic.is_file():
        raise ValueError(f"project target library is not installed: {automatic.parent.name}")
    raw = path.read_bytes()
    pin = digest(raw)
    if automatic and pin != automatic.parent.name:
        raise ValueError("installed target library differs from the project pin")
    if path.resolve() != default and pin != digest(default.read_bytes()):
        approval = json.loads((sdk / "target-approvals.json").read_bytes())
        if pin not in approval:
            installed = installed_target(pin)
            if not installed.is_file() or installed.read_bytes() != raw:
                raise ValueError("target manifest is not approved by this v1.1.0 SDK")
    resolved = json.loads(raw)
    compatible(sdk, resolved)
    for name, data in payloads(resolved, path.parent):
        (work / {"native": "native.o", "notices": "target-licenses.json"}.get(name, name)).write_bytes(data)
    grouped_query = resolved["prelude"] in QUALIFIED_GROUPED_ROW_PRELUDES
    flags = ["--qualified-grouped-row-v1"] if grouped_query else []
    (work / "frontend-flags").write_text("".join(flag + "\n" for flag in flags))
    resolved["compilerSelectedOptimizations"] = ["grouped-row-v1"] if grouped_query else []
    resolved["manifestSha256"] = pin
    resolved["compiler"] = digest((sdk / "libexec/frontend").read_bytes())
    resolved["compilerRelease"] = "v1.1.0"
    resolved["releaseStatus"] = "stable"
    # Imported generic code can observe the prelude's bodies. Keep their
    # revision in the interface key until semantic compatibility is provable.
    key = digest(" ".join(resolved[k] for k in ("compiler", "target", "abi", "semantics", "prelude")).encode())
    resolved["moduleCompatibility"] = key
    (work / "target.json").write_text(json.dumps(resolved, sort_keys=True, indent=2) + "\n")
    print(key)


STDLIB_VERSION = "1.1.0"
TARGET_CONTRACT = {"schema": 2, "abi": "v1-linux-musl", "semantics": "v1-copy",
                   "runtimeFeatures": ["tcp-connect-ipv4", "secret-file-read", "utc-clock", "linux-pidfd-children", "linux-termios", "dns-ipv4", "linux-duplex-child", "openssl-4.1", "crypto-providers-1"],
                   "requiredCompilerFeatures": ["approved-stdlib-records"]}


def prepare_inputs(root, destination):
    """Stage a rev2 source tree without changing the published V1 sources."""
    destination.mkdir(parents=True)
    core = root / "clyth-stdlib/core"
    staged = destination / "clyth-stdlib/core"
    shutil.copytree(core / "src", staged / "src")
    for name in ("sources.txt", "ExternalLicenses.json"):
        shutil.copy2(core / name, staged / name)
    shutil.copytree(root / "runtime", destination / "runtime")
    shutil.copytree(root / "stdlib", destination / "stdlib")
    shutil.copy2(root / "ExternalLicenses.json", destination)
    (destination / "third-party").mkdir()
    (destination / "third-party/rapidhash").symlink_to((root / "third-party/rapidhash").resolve())
    frontend = destination / "compiler/selfhost"
    frontend.mkdir(parents=True)
    for name in ("net_adapters.clyth", "native_adapters.clyth"):
        shutil.copy2(root / "compiler/selfhost" / name, frontend)
    for name in ("ipv4-connect.patch", "secret-file-utc.patch", "child-process.patch", "terminal-lease.patch", "ipv4-resolver.patch", "child-duplex.patch", "grouped-insertion.patch", "record-candidate.patch", "integer-growth.patch", "openssl-abi.patch", "text-streams.patch"):
        patch = Path(__file__).resolve().with_name(name)
        subprocess.run(["patch", "--quiet", "--batch", "--fuzz=0", "-p1", "-i", patch],
                       cwd=destination, check=True)


    with (destination / "stdlib/secret_bytes.clyth").open("ab") as stream:
        stream.write(Path(__file__).with_name("openssl").joinpath("stream.clyth").read_bytes())


def stdlib_licenses(root):
    upstream = json.loads((root / "ExternalLicenses.json").read_bytes())
    original = {**upstream["projectLicense"], "id": "clyth-stdlib@" + STDLIB_VERSION,
                "revision": STDLIB_VERSION, "upstream": "https://github.com/mali5820k/clyth-stdlib",
                "scope": "Original native Clyth modules, checked ABI adapters, target packaging and tests."}
    components = []
    local = {}
    for row in upstream["components"]:
        parts = [r for r in row["derivedComponents"] if r["path"].startswith("stdlib/")]
        if not parts:
            continue
        # The global upstream id must retain the same license record when used
        # by both the SDK and a package. clythp rejects conflicting records for
        # the same id. Repository-local paths and scopes live alongside it.
        record = {k: row[k] for k in ("id", "revision", "spdx", "credits", "upstream",
                  "sourceHeaderNotices", "licenseFiles", "pinnedSourceUrl", "implementationSections",
                  "publicConsumers") if k in row}
        local[row["id"]] = {
            "licensePaths": ["licenses/" + row["id"] + "/" + Path(f["path"]).name for f in row["licenseFiles"]],
            "derivedComponents": [{**r, "path": "src/" + r["path"][len("stdlib/"):]} for r in parts],
            "implementationSections": [
                {**r, "clythPath": "src/" + r["clythPath"][len("stdlib/"):]}
                for r in row.get("implementationSections", ()) if r["clythPath"].startswith("stdlib/")
            ],
        }
        components.append(record)
    return {"schemaVersion": 1, "projectLicense": original, "components": components,
            "implementationProvenance": local}


def notice_payload(registry):
    # Keep the package MIT notice compatible with clythp's generated release
    # companion. Detailed attribution accompanies the source distribution.
    project = {k: registry["projectLicense"][k] for k in ("id", "credits", "spdx", "licenseFiles")}
    notices = sorted([project, *registry["components"]], key=lambda row: row["id"])
    bundle = {"schemaVersion": 1, "components": notices}
    return (json.dumps(bundle, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def target_sources(root):
    """Import the maintained V1 source once, preserving its frozen byte identity."""
    stdlib = root / "stdlib"
    sources = (stdlib / "sources.txt").read_text().splitlines()
    if sorted(sources) != sorted(str(p.relative_to(stdlib)) for p in stdlib.rglob("*.clyth")):
        raise ValueError("invalid standard-library inventory")
    original = {name: (stdlib / name).read_bytes() for name in sources}
    # Only declaration keywords change. Native pointer acquisition records
    # retain their explicitly registered constructor cleanup contracts.
    updated = {name: re.sub(rb"(?m)^intrinsic_struct ", b"struct ", data)
               for name, data in original.items()}
    return original, updated


def build_target_library(root, compiler, target, version, output):
    if not version or not all(part.isdecimal() for part in version.split(".")):
        raise ValueError("expected a numeric standard-library version")
    runtime = root / "runtime"
    core = root / "clyth-stdlib/core"
    sources = (core / "sources.txt").read_text().splitlines()
    if sorted(sources) != sorted(str(p.relative_to(core)) for p in (core / "src").rglob("*.clyth")):
        raise ValueError("invalid standard-library inventory")
    prelude = b"\n".join((core / name).read_bytes() for name in sources)
    output.mkdir(parents=True)
    (output / "prelude").write_bytes(prelude)
    notices = notice_payload(json.loads((core / "ExternalLicenses.json").read_bytes()))
    (output / "notices").write_bytes(notices)
    # The native target implementation contains no host frontend or seed input.
    translation = (runtime / "platform.c").read_bytes() + b"\n" + (runtime / "routines.c").read_bytes()
    subprocess.run([compiler, "-x", "c", "-g0", "-ffunction-sections", "-fdata-sections",
                    "-I" + str(runtime), "-I" + str(root / "third-party/rapidhash"),
                    "-c", "-", "-o", output / "native"], input=translation, check=True)
    manifest = {**TARGET_CONTRACT, "version": version, "target": target, "implementation": "clyth-stdlib",
                "prelude": digest(prelude), "native": digest((output / "native").read_bytes()),
                "notices": digest(notices)}
    (output / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")


def stage_default(manifest, pin, architecture, version, output):
    """Select an independently built target before bootstrapping the new SDK."""
    raw = manifest.read_bytes()
    if not re.fullmatch("[0-9a-f]{64}", pin) or digest(raw) != pin:
        raise ValueError("default target manifest differs from the supplied pin")
    selected = json.loads(raw)
    expected = {**TARGET_CONTRACT, "target": architecture, "version": version}
    for key, value in expected.items():
        if selected.get(key) != value:
            raise ValueError("incompatible default target " + key)
    if "notices" not in selected:
        raise ValueError("a distribution target must supply its notices")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / "target"
        staged.mkdir()
        for name, data in payloads(selected, manifest.parent):
            (staged / name).write_bytes(data)
        (staged / "manifest.json").write_bytes(raw)
        staged.rename(output)


MODES = {"copy-by-default": "C", "share-by-default": "S"}
DEFAULT_LEGACY_SEMANTICS = "copy-by-default"
DEFAULT_NEW_SEMANTICS = "copy-by-default"


def read_project(config):
    project = json.loads(config.read_bytes())
    if not isinstance(project, dict) or not isinstance(project.get("Build", {}), dict):
        raise ValueError(f"invalid project Build configuration: {config}")
    return project


def new_project(destination):
    # A new default must never modify an established project.
    destination = destination.absolute()
    project = {
        "ProjectName": destination.name,
        "ProjectType": "Program",
        "Version": "0.1.0",
        "Entry": "main.clyth",
        "Build": {"BuildTool": "Clyth", "ModuleSemantics": DEFAULT_NEW_SEMANTICS},
    }
    destination.mkdir()
    (destination / "project.json").write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
    (destination / "sources.txt").write_text("main.clyth\n", encoding="utf-8")
    (destination / "main.clyth").write_text(
        'int32 main() {\n    emitText("Hello, world!\\n");\n    return 0;\n}\n',
        encoding="utf-8",
    )


def project_entry(folder):
    config = folder / "project.json"
    entry = read_project(config).get("Entry")
    if (not isinstance(entry, str) or not entry.endswith(".clyth") or ".." in entry
            or any(c in entry for c in "\r\n\0") or Path(entry).is_absolute()):
        raise ValueError(f"project Entry must be a relative Clyth source path: {config}")
    # The build driver verifies the resolved entry stays inside the project.
    print(entry)


def normalize_module(source, output, explicit):
    """Blank a source override without changing diagnostic byte offsets."""
    data = source.read_bytes()
    # Clyth lexes // comments and blank lines as trivia. Only recognize a
    # directive before the first declaration, including in CRLF source.
    directive = re.match(rb"(?:(?:[ \t]*(?://[^\r\n]*)?\r?\n))*[ \t]*(module-semantics:[^\r\n]*)", data)
    if directive:
        start, end = directive.span(1)
        mode = data[start:end].partition(b":")[2].partition(b"//")[0].strip().decode("ascii")
        if mode not in MODES:
            raise ValueError("unknown module semantic configuration")
        if explicit.exists() and explicit.read_text() != mode:
            raise ValueError("conflicting module semantic configurations in one compilation unit")
        explicit.write_text(mode)
        data = data[:start] + b" " * (end - start) + data[end:]
    output.write_bytes(data)


def module_mode(original, work, destinations):
    inherited = DEFAULT_LEGACY_SEMANTICS
    config = enclosing_project(original)
    if config:
        if config.resolve() in destinations:
            raise ValueError(f"output overwrites project configuration: {config}")
        project = read_project(config)
        inherited = project.get("Build", {}).get("ModuleSemantics", inherited)
        if not isinstance(inherited, str) or inherited not in MODES:
            raise ValueError(f"invalid Build.ModuleSemantics in {config}")
    explicit = work / "explicit-mode"
    mode = explicit.read_text() if explicit.exists() else inherited
    receipt = work / "target.json"
    target = json.loads(receipt.read_bytes())
    target["moduleSemantics"] = mode
    receipt.write_text(json.dumps(target, sort_keys=True, indent=2) + "\n")
    print(MODES[mode])


def write_interface(source, ir, output):
    """Bind the checked return sets into the existing hashed module interface."""
    data = source.read_bytes()
    paths = {}
    for line in ir.read_bytes().splitlines():
        if line.startswith(b"; kite.worker "):
            start = int(line.split()[2])
            if start in paths or start < 0 or data[start:start+1] != b"{":
                raise ValueError("invalid worker effect location")
            paths[start] = (start, b" __kite_worker_safe ")
        if line.startswith(b"; kite.return "):
            _, _, offset, end, effect, *items = line.split()
            implicit = effect == b"borrowed"
            if implicit:
                if not items:
                    raise ValueError("missing inferred result effect")
                effect, *items = items
            start, stop = int(offset), int(end)
            if (effect not in (b"preserves", b"unknown") or stop < start or data[stop:stop+1] != b"}"
                    or not items or start in paths or start < 1 or data[start-1:start] != b"{"
                    or not all(re.fullmatch(rb"[0-9]+(?:\.[A-Za-z_][A-Za-z_0-9]*)?", i) for i in items)):
                raise ValueError("invalid inferred return contract")
            prefix = b"preserves " if effect == b"preserves" else b""
            if implicit:
                prefix = b"borrowed " + prefix
            paths[start] = (stop, b" __kite_returns " + prefix + b" ".join(items) + b"; ")
    # The frontend supplies both delimiters in source bytes. Never parse
    # comments, strings or nested Clyth blocks in the packaging driver.
    chunks = []
    cursor = 0
    for start, (stop, summary) in sorted(paths.items()):
        if start < cursor:
            raise ValueError("overlapping result summaries")
        chunks.extend((data[cursor:start], summary))
        cursor = stop
    chunks.append(data[cursor:])
    output.write_bytes(b"".join(chunks))


def semantic_receipt(work, archives):
    receipt = work / "target.json"
    target = json.loads(receipt.read_bytes())
    parts = [digest((work / "units").read_bytes()), *[digest(p.read_bytes()) for p in archives]]
    target["semanticInputSha256"] = digest(" ".join(parts).encode())
    receipt.write_text(json.dumps(target, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    try:
        if sys.argv[1] == "--new-project":
            new_project(Path(sys.argv[2]))
        elif sys.argv[1] == "--install-target":
            install_target(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
        elif sys.argv[1] == "--package-target":
            package_target(Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:])
        elif sys.argv[1] == "--build-target-library":
            _, _, root, compiler, target, version, output = sys.argv
            build_target_library(Path(root), Path(compiler), target, version, Path(output))
        elif sys.argv[1] == "--prepare-stdlib-inputs":
            prepare_inputs(Path(sys.argv[2]), Path(sys.argv[3]))
        elif sys.argv[1] == "--stage-default-target":
            _, _, manifest, pin, target, version, output = sys.argv
            stage_default(Path(manifest), pin, target, version, Path(output))
        elif sys.argv[1] == "--project-entry":
            project_entry(Path(sys.argv[2]))
        elif sys.argv[1] == "--normalize-module":
            normalize_module(*map(Path, sys.argv[2:]))
        elif sys.argv[1] == "--module-mode":
            module_mode(Path(sys.argv[2]), Path(sys.argv[3]), {Path(p).resolve() for p in sys.argv[4:] if p})
        elif sys.argv[1] == "--write-interface":
            write_interface(*map(Path, sys.argv[2:]))
        elif sys.argv[1] == "--semantic-receipt":
            semantic_receipt(Path(sys.argv[2]), map(Path, sys.argv[3:]))
        else:
            select(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3],
                   Path(sys.argv[4]) if len(sys.argv) > 4 else None)
    except (ValueError, OSError, KeyError, TypeError) as error:
        sys.exit(f"clythc: {error}")
