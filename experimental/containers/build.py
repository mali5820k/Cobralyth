# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Build isolated native provider SDKs from the qualified release. Run under Python 3."""
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
from compiler_overlay import apply
from notices import bundle
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / ".build/container-providers"
QUALIFIED = (ROOT / "dist/clythc").resolve().parents[1]
PROVIDERS = ("cc", "stc", "mlib-dict", "mlib-oa")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args, env):
    subprocess.run(args, check=True, cwd=WORK, env=env)


def build(provider, string, vector="cc"):
    WORK.mkdir(exist_ok=True, parents=True)
    prefix = WORK / (provider + ("-cstr" if string else "") + ("-"+vector+"-vec" if vector!="cc" else ""))
    for name in ("bin", "libexec", "lib", "inputs"):
        (prefix / name).mkdir(parents=True, exist_ok=True)
    for name in ("zig", "lib/standard.o", *(str(p.relative_to(QUALIFIED)) for p in
                 (QUALIFIED / "libexec").iterdir() if p.name != "frontend")):
        dest = prefix / name
        if not dest.exists():
            dest.symlink_to(QUALIFIED / name)
    shutil.copyfile(QUALIFIED / "bin/clythc", prefix / "bin/compiler-driver")
    (prefix / "bin/compiler-driver").chmod(0o755)
    shutil.copyfile(HERE / "driver.sh", prefix / "bin/clythc")
    ids = {"cc", "rapidhash"}
    if provider == "stc" or string or vector=="stc":
        ids.add("stc")
    if provider.startswith("mlib") or vector=="mlib":
        ids.add("mlib")
    attribution=bundle(ids)
    if (QUALIFIED/"libexec/notices.py").is_file():
        # Keep the distribution's complete native notices and add only the selected
        # experimental implementations. Components already in the base keep their original records.
        base=json.loads((QUALIFIED/"ExternalLicenses.json").read_text())
        supplied={entry["id"] for entry in base["components"]}
        base["components"].extend(entry for entry in attribution["components"] if entry["id"] not in supplied)
        # An experimental port may add header notices absent from the production subset.
        for port in attribution["components"]:
            if port["id"] in supplied:
                component=next(e for e in base["components"] if e["id"]==port["id"])
                component["experimentalHeaderNotices"]=port["headerNotices"]
                component["experimentalNotices"]=port["notices"]
        base["components"].sort(key=lambda e: json.dumps(e,sort_keys=True,ensure_ascii=False))
        attribution=base
    (prefix / "ExternalLicenses.json").write_text(json.dumps(attribution,sort_keys=True,ensure_ascii=False,indent=2)+"\n")
    (prefix / "bin/clythc").chmod(0o755)
    arch = platform.machine()
    zig = QUALIFIED / f"zig/{arch}-linux/zig-{arch}-linux-0.16.0/zig"
    env = dict(os.environ, CLYTH_ZIG=str(zig), CLYTH_ZIG_TARGET=f"{arch}-linux-musl",
               CLYTH_ZIG_STATIC="1", CLYTH_PRODUCTION_LTO="off")
    for key, folder in (("TMPDIR", "tmp"), ("ZIG_GLOBAL_CACHE_DIR", ".build/clythc/zig-global"),
                        ("ZIG_LOCAL_CACHE_DIR", ".build/clythc/zig-local")):
        path = WORK / folder
        path.mkdir(parents=True, exist_ok=True)
        env[key] = str(path)
    lib = ROOT / "stdlib"
    parts = []
    for name in (lib / "sources.txt").read_text().splitlines():
        source = (lib / name).read_text()
        if name == "core.clyth" and vector!="cc":
            source=(HERE/"providers"/(vector+"-vector.clyth")).read_text()
        if name == "collections/buckets.clyth" and provider != "cc":
            methods = (HERE / "providers" / (provider + ".clyth")).read_text()
            if provider.startswith("mlib"):
                methods += (HERE / "providers/mlib-probe.clyth").read_text()
            row = next(line for line in methods.splitlines() if "private uint64 rowWidth" in line)
            source = (HERE / "providers/buckets.clyth").read_text().replace("// PROVIDER ROW WIDTH", row).replace("// PROVIDER TOPOLOGY", methods.replace(row, ""))
        parts.append(source)
    if string:
        parts.append((HERE / "providers/cstr.clyth").read_text())
    prelude = "\n".join(parts).encode()
    include = prefix / "inputs/embedded.c"
    pairs = [line.split() for line in (ROOT / "compiler/seed-go/foreign.tsv").read_text().splitlines()
             if line.strip() and not line.startswith("#")]
    names = ",".join("{" + ",".join(map(json.dumps, pair)) + "}" for pair in pairs)
    include.write_text("static const unsigned char prelude[]={" + ",".join(map(str, prelude)) + "};\n"
                       "int clyth_trustedLength(void){return sizeof prelude;}\n"
                       "int clyth_trustedByte(int i){return (unsigned)i<sizeof prelude?prelude[i]:-1;}\n"
                       "static const char *const names[][2]={" + names + "};\n"
                       "int clyth_contractCount(void){return sizeof names/sizeof names[0];}\n"
                       "int clyth_contractByte(int p,int r,int i){if(p<0||p>=clyth_contractCount()||"
                       "r<0||r>1||i<0)return -1;const char*s=names[p][r];"
                       "return (unsigned)i<__builtin_strlen(s)?(unsigned char)s[i]:-1;}\n")
    cc = QUALIFIED / "libexec/zig-c.sh"
    obj = prefix / "lib/platform.o"
    run([cc, "-g0", "-ffunction-sections", "-fdata-sections", "-include", include, "-c",
         ROOT / "runtime/seed-platform.c", "-o", obj], env)
    # Regenerate compiler LLVM with exactly the public frontend. No archived compiler needed.
    compiler = ROOT / "compiler/selfhost"
    if string:
        # A private compiler delta exposes a bounded inline extent in trusted methods.
        overlay = prefix / "inputs/compiler"
        overlay.mkdir(exist_ok=True)
        shutil.copyfile(compiler / "sources.txt", overlay / "sources.txt")
        for name in (compiler / "sources.txt").read_text().splitlines():
            text = (compiler / name).read_text()
            (overlay / name).write_text(apply(name,text))
        compiler = overlay
    ir = prefix / "inputs/bootstrap.ll" if string else WORK / "bootstrap.ll"
    run([QUALIFIED / "bin/clythc", "emit-llvm", compiler, "-o", ir], env)
    exe = prefix / "libexec/frontend"
    run([cc, "-O2", "-g0", "-s", "-Wno-override-module", "-Wl,--gc-sections", ir,
         obj, prefix / "lib/standard.o", "-o", exe], env)
    (prefix / "receipt.json").write_text(json.dumps(dict(provider=provider, cstr=string, vector=vector,
        prelude=hashlib.sha256(prelude).hexdigest(), bootstrap=sha(QUALIFIED / "libexec/frontend"),
        llvm=sha(ir), platform=sha(obj), standard=sha(prefix / "lib/standard.o"), frontend=sha(exe)), indent=2)+"\n")
    return prefix / "bin/clythc"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=PROVIDERS)
    parser.add_argument("--cstr", action="store_true")
    parser.add_argument("--vector", choices=("cc","stc","mlib"),default="cc")
    args = parser.parse_args()
    print(build(args.provider, args.cstr, args.vector))
