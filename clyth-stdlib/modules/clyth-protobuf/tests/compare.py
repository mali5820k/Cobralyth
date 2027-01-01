# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Compare a separately compiled Clyth client with Google's Python Protobuf."""
from pathlib import Path
import random
import subprocess
import sys
import tempfile

from google.protobuf import __version__, descriptor_pb2, descriptor_pool, message_factory


def schema():
    file = descriptor_pb2.FileDescriptorProto(name="probe.proto", syntax="proto2")
    message = file.message_type.add(name="Sample")
    for n, kind in enumerate((4, 18, 3, 7, 6, 12, 9, 4), 1):
        message.field.add(name="f%d" % n, number=n, type=kind, label=3 if n == 8 else 1)
    pool = descriptor_pool.DescriptorPool()
    pool.Add(file)
    desc = pool.FindMessageTypeByName("Sample")
    if hasattr(message_factory, "GetMessageClass"):
        return message_factory.GetMessageClass(desc)
    return message_factory.MessageFactory(pool).GetPrototype(desc)


def cases(sample):
    yield sample()
    for x in (0, 1, 63, 64, 127, 128, 16383, 16384, 2**31, 2**32, 2**63-1, 2**63, 2**64-1):
        signed = x if x < 2**63 else x - 2**64
        yield sample(f1=x, f2=signed, f3=signed, f4=x % 2**32, f5=x, f6=b'\0\xff\0',
                     f7="\0Å水🌿", f8=[0, x, 127, 128])
    rng = random.Random(110)
    for n in range(128):
        yield sample(f1=rng.getrandbits(64), f2=rng.getrandbits(64)-2**63,
                     f3=rng.getrandbits(64)-2**63, f4=rng.getrandbits(32), f5=rng.getrandbits(64),
                     f6=rng.randbytes(n*3), f7='é' * n, f8=[rng.getrandbits(64) for _ in range(n%9)])


def compare(executable):
    sample = schema()
    with tempfile.TemporaryDirectory() as work:
        source = Path(work) / 'input.bin'
        target = Path(work) / 'output.bin'
        for count, item in enumerate(cases(sample), 1):
            expected = item.SerializeToString(deterministic=True)
            source.write_bytes(expected)
            target.unlink(missing_ok=True)
            subprocess.run([executable], cwd=work, check=True, timeout=5)
            actual = target.read_bytes()
            if actual != expected or sample.FromString(actual) != item:
                raise ValueError(f"case {count}: {expected[:80].hex()} != {actual[:80].hex()}")
    print(f"{count} messages matched Google Protobuf {__version__}")


if __name__ == "__main__":
    compare(Path(sys.argv[1]).resolve())
