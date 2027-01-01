#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the Clyth scene renderer and its x86-64 Linux display/GPU adapter."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parent


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compiler",default="clythc")
    ap.add_argument("--musl-root",type=Path,required=True,help="musl X11, Wayland, xkbcommon and Mesa development sysroot")
    ap.add_argument("--mimalloc-source",type=Path,required=True,help="the SDK-pinned mimalloc source checkout")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--sdk-desktop-libs",type=Path,help="also build the offline GLX bridge against the existing SDK display libraries")
    args=ap.parse_args()
    compiler=Path(shutil.which(args.compiler) or args.compiler).resolve(strict=True)
    sdk=compiler.parent.parent
    if not (sdk/"libexec/zig-c.sh").is_file():
        info=subprocess.run([compiler,"--print-identity"],text=True,capture_output=True,check=True)
        prefixes=[line.removeprefix("prefix=") for line in info.stdout.splitlines() if line.startswith("prefix=")]
        if len(prefixes)!=1: ap.error("installed compiler did not resolve its SDK")
        sdk=Path(prefixes[0]).resolve(strict=True)
    root=args.musl_root.resolve(strict=True)
    out=args.out.resolve();out.mkdir(exist_ok=True,parents=True)
    tool=sdk/"libexec/zig-c.sh"
    if not tool.is_file() or not (root/"lib/ld-musl-x86_64.so.1").is_file():
        ap.error("expected the installed SDK and x86-64 musl sysroot")
    module=out/"clyth-gui.cmod"
    subprocess.run([compiler,"build-module",ROOT,"--name","clyth-gui","--no-packages","-o",module],check=True)
    subprocess.run([compiler,"build",ROOT/"tools/renderer","--no-packages","--module",f"clyth-gui={module}","-o",out/"graphics"],check=True)
    protocol=root/"usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml"
    subprocess.run(["wayland-scanner","client-header",protocol,out/"xdg-shell.h"],check=True)
    subprocess.run(["wayland-scanner","private-code",protocol,out/"xdg-shell.c"],check=True)
    env=dict(os.environ,CLYTH_ZIG_STATIC="0",CLYTH_ZIG_TARGET="x86_64-linux-musl",
             ZIG_GLOBAL_CACHE_DIR=str(out/"zig-cache"),TMPDIR=str(out))
    mi=args.mimalloc_source.resolve(strict=True)
    subprocess.run([tool,"-target","x86_64-linux-musl","-O2","-DNDEBUG","-DMI_STATIC_LIB","-fPIC",
                    "-I",mi/"include","-c",mi/"src/static.c","-o",out/"mimalloc-platform.o"],check=True,env=env)
    needed=["libX11.so.6","libwayland-client.so.0","libwayland-cursor.so.0","libwayland-egl.so.1","libxkbcommon.so.0","libEGL.so.1","libGLESv2.so.2"]
    cmd=[tool,"-target","x86_64-linux-musl","-dynamic","-std=c11","-O2","-Wall","-Wextra",
         "-fPIC","-I",mi/"include","-Werror","-Wno-unused-parameter","-Wno-misleading-indentation","-I",root/"usr/include","-I",out,
         *sorted((ROOT/"platform").glob("*.c")),out/"xdg-shell.c",out/"mimalloc-platform.o",
         *[root/"usr/lib"/n for n in needed],"-o",out/"display"]
    subprocess.run(cmd,check=True,env=env)
    # The SDK's C compiler produces DWARF containing the absolute build path.
    # Ship the same executable when the presenter is built in a different directory.
    subprocess.run(["strip","--strip-all",out/"display"],check=True)
    if args.sdk_desktop_libs:
        libs=args.sdk_desktop_libs.resolve(strict=True)
        # The compositor supplies a complete keymap. Use only four pinned
        # client libraries with the SDK musl loader, without a Mesa driver.
        wl_libs=["libwayland-client.so.0","libwayland-cursor.so.0","libxkbcommon.so.0","libffi.so.8"]
        wl=out/"wayland"
        wl.mkdir(exist_ok=True)
        pinned=json.loads((ROOT/"platform/wayland-runtime.json").read_bytes())
        if set(pinned)!=set(wl_libs): raise SystemExit("Incomplete Wayland runtime manifest")
        for name in wl_libs:
            src=root/"usr/lib"/name
            if hashlib.sha256(src.read_bytes()).hexdigest()!=pinned[name]["sha256"]:
                raise SystemExit("Wayland runtime mismatch: "+name)
            shutil.copyfile(src,wl/name)
        bridge=[tool,"-target","x86_64-linux-musl","-dynamic","-std=c11","-O2","-Wall","-Wextra","-Werror",
             "-Wno-unused-parameter","-Wno-misleading-indentation","-DCLYTH_SDK_SHM","-fPIC",
             "-I",mi/"include","-I",root/"usr/include","-I",out,
             *[ROOT/"platform"/name for name in ("device.c","process.c","wayland.c")],out/"xdg-shell.c",
             out/"mimalloc-platform.o",*[wl/name for name in wl_libs],"-o",out/"display-shm"]
        subprocess.run(bridge,check=True,env=env)
        subprocess.run(["strip","--strip-all",out/"display-shm"],check=True)
        subprocess.run([libs/"ld-musl-x86_64.so.1","--library-path",wl,"--list",out/"display-shm"],check=True)
        glx=[tool,"-target","x86_64-linux-musl","-dynamic","-std=c11","-O2","-Wall","-Wextra","-Werror",
             "-Wno-unused-parameter","-Wno-misleading-indentation","-DCLYTH_SDK_GLX","-fPIC","-I",mi/"include","-I",root/"usr/include",
             *[ROOT/"platform"/name for name in ("device.c","process.c","x11.c")],out/"mimalloc-platform.o",
             libs/"libX11.so.6",libs/"libGL.so.1","-Wl,--allow-shlib-undefined","-o",out/"display-glx"]
        subprocess.run(glx,check=True,env=env)
        subprocess.run(["strip","--strip-all",out/"display-glx"],check=True)
        linked=subprocess.check_output(["readelf","-dW",out/"display-glx"],text=True)
        if any(x in linked for x in ("libc.so.6","libEGL","libSDL","libwayland","libxkbcommon")):raise SystemExit("Unexpected offline bridge dependency")
        (out/"offline-native-dependencies.txt").write_text(linked)
    headers=subprocess.check_output(["readelf","-lW",out/"display"],text=True)
    deps=subprocess.check_output(["readelf","-dW",out/"display"],text=True)
    if "/lib/ld-musl-x86_64.so.1" not in headers or "libc.so.6" in deps:
        raise SystemExit("Wrong libc ABI on platform adapter")
    (out/"native-dependencies.txt").write_text(deps)
    shutil.copyfile(ROOT/"assets/inter-atlas.gray",out/"inter-atlas.gray")
    print("Built",out/"graphics","and",out/"display")


if __name__=="__main__":
    main()
