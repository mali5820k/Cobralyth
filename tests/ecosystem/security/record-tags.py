#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Compare production record-authentication control flow for all 16 tag-mismatch positions."""
import argparse
import ctypes
import ctypes.util
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
SYMBOL = "f.tlsrecords.Tls13Records.authenticate"


def valid_wire():
    library = ctypes.util.find_library("sodium")
    if not library:
        raise SystemExit("The differential test requires a local libsodium shared library.")
    sodium = ctypes.CDLL(library)
    plaintext = b"A\x00\x17"
    header = b"\x17\x03\x03" + (len(plaintext) + 16).to_bytes(2, "big")
    output = ctypes.create_string_buffer(len(plaintext) + 16)
    size = ctypes.c_ulonglong()
    function = sodium.crypto_aead_chacha20poly1305_ietf_encrypt
    assert function(output, ctypes.byref(size), plaintext, ctypes.c_ulonglong(len(plaintext)),
                    header, ctypes.c_ulonglong(len(header)), None, bytes(range(65, 77)),
                    bytes(range(1, 33))) == 0 and size.value == len(output)
    return header + output.raw


def text_location(elf):
    headers = subprocess.check_output(["objdump", "-h", elf],text=True)
    fields = next(row.split() for row in headers.splitlines() if row.split()[1:2] == [".text"])
    return int(fields[3],16), int(fields[5],16)


def check(cli, out):
    out.mkdir(exist_ok=True, parents=True)
    sdk = cli.parents[1]
    qemu = shutil.which("qemu-x86_64-static") or shutil.which("qemu-x86_64")
    if not qemu:
        raise RuntimeError("QEMU user-mode x86-64 is required for the instruction trace")
    def run(*args):
        return subprocess.run(args, cwd=out, check=True)
    module = out / "tlsrecords.cmod"
    run(cli, "build-module", ROOT/"packages/incubator/tlsrecords", "--name", "tlsrecords", "-o", module)
    app = out / "tag"
    run(cli,"build",Path(__file__).with_name("tag.clyth").resolve(),"--module",f"tlsrecords={module}",
        "--emit-llvm","tag.ll","-o",app)
    unit = out/"records.o"
    unit.write_bytes(subprocess.check_output(["ar","p",module,"unit.o"]))
    twin = out/"tag-symbols"
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR=str(out/".build/zig-global"), ZIG_LOCAL_CACHE_DIR=str(out/".build/zig-local"))
    subprocess.run([sdk/"libexec/zig-c.sh","-g0","-Wno-override-module","-Wl,--gc-sections",
                    out/"tag.ll",sdk/"lib/platform.o",sdk/"lib/standard.o",unit,sdk/"lib/allocator.o",
                    "-o",twin], check=True,env=env)
    symbols = subprocess.check_output(["nm","-S",twin],text=True)
    address,size,_kind,_name = next(row.split() for row in symbols.splitlines()
                                    if row.split()[-1:] == [SYMBOL])
    address, size = int(address,16), int(size,16)
    text, offset = text_location(twin)
    assert text_location(app) == (text,offset)
    start = offset + address - text
    body = app.read_bytes()[start:start+size]
    assert len(body)==size and body==twin.read_bytes()[start:start+size]
    asm = subprocess.check_output(["objdump","-dr","--no-show-raw-insn","--disassemble="+SYMBOL,unit],text=True)
    assert not re.search(r"\b(memcmp|bcmp|strcmp)\b",asm)
    (out/"authenticate.asm").write_text(asm)
    digests = []
    valid = valid_wire()
    with TemporaryDirectory(dir=out) as temp:
        work = Path(temp)
        wire = work/"record"
        wire.write_bytes(valid)
        subprocess.run([app],cwd=work,check=True)
        for idx in range(16):
            changed = bytearray(valid)
            changed[len(valid)-16+idx] ^= 1
            wire.write_bytes(changed)
            log = work/"pc.trace"
            trial = subprocess.run([qemu,"-seed","42","-d","exec,nochain","-dfilter",
                                    f"{address:#x}+{size:#x}","-D",log,app],cwd=work)
            assert trial.returncode==20,(idx,trial.returncode)
            pcs = [int(m,16) for m in re.findall(r"Trace \d+: 0x[0-9a-f]+ \[[0-9a-f]+/([0-9a-f]+)/",log.read_text())]
            assert pcs and all(address<=pc<address+size for pc in pcs)
            digest = hashlib.sha256(b"".join(pc.to_bytes(8,"little") for pc in pcs)).hexdigest()
            digests.append((len(pcs),digest))
    assert len(set(digests))==1, digests
    result=dict(sdk=json.loads(subprocess.check_output([cli,"--metadata"]))["release"],
                target="x86_64-linux-musl",productionElfSha256=hashlib.sha256(app.read_bytes()).hexdigest(),
                selectedSymbol=SYMBOL,symbolSha256=hashlib.sha256(body).hexdigest(),mismatchPositions=16,
                takenBlockEntries=digests[0][0],takenBlockDigest=digests[0][1],
                erasedOwnedKeyAndIvWhileRetained=True,secondUseRejected=True,validControlAccepted=True,
                scope="Identical basic-block sequences inside the selected native authentication function for this fixed length and all one-byte tag mismatch positions. Callee paths, data-address traces, timings and other hardware require separate review.")
    (out/"tag-qualification.json").write_text(json.dumps(result,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    check(args.compiler.resolve(),args.out.resolve())
