"""Exercise the production OG continuation budget through the public CLI."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess


def fixture(count, mode):
    choices = []
    for i in range(count - 1):
        # Writing then restoring the binding creates distinct COW tables with
        # the same backing facts. Allocating instead makes the paths distinct.
        body = "other = new Entry()" if mode == "distinct" else "view = blank; view = right"
        choices.append(f"if right.count == {i} {{ {body} }}")
    return """int64 entries_destroyed = 0
int64 counters_destroyed = 0
struct Entry { Left* parent; int64 value; on_free(){entries_destroyed+=1} }
struct Left { Entry* cache }
struct Right { int64 count; on_free(){counters_destroyed+=1} }

bool populate(Left* left, Right* right) {
    Right* view = right
    Right* blank
    Entry* other
    """ + " else ".join(choices) + """
    Entry* entry = new Entry()
    entry.value = view.count
""" + ("    entry.parent = left\n" if mode == "promotion" else "") + (
        "    if other != null { other.value = 9 }\n" if mode == "distinct" else ""
    ) + """    left.cache = entry
    return left.cache == entry
}
int32 main() {
    {
        Left* left = new Left()
        {
            Right* right = new Right()
            right.count = 7
            if !populate(left, right) { return 1 }
        }
        if counters_destroyed != 1 || entries_destroyed != """ + ("1" if mode == "distinct" else "0") + """ { return 2 }
        Entry* backing = left.cache
        if backing == null || backing.value != 7 { return 3 }
""" + ("        if backing.parent != left || backing.parent.cache != backing { return 4 }\n"
       if mode == "promotion" else "") + """    }
    if entries_destroyed != """ + ("2" if mode == "distinct" else "1") + """ { return 5 }
    return 0
}
"""


def invoke(command, log, env, expected):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, timeout=90, env=env)
    log.write_text(result.stdout)
    assert result.returncode == expected, (log, result.returncode)
    audits = [json.loads(line.removeprefix("OG_AUDIT ")) for line in result.stdout.splitlines()
              if line.startswith("OG_AUDIT ")]
    assert audits, f"missing shutdown audit in {log}"
    assert all(not audit[key] for audit in audits
               for key in ("liveEntities", "liveRegions", "dynamicGuards")), log
    return result.stdout, audits[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", type=Path, required=True)
    parser.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, CLYTH_OWNERSHIP_MODE="og", CLYTH_OG_AUDIT="1")
    for key, directory in (("TMPDIR", "tmp"), ("XDG_CACHE_HOME", "cache"),
                           ("ZIG_LOCAL_CACHE_DIR", "zig-local-cache"),
                           ("ZIG_GLOBAL_CACHE_DIR", "zig-global-cache")):
        path = work / directory
        path.mkdir(exist_ok=True)
        env[key] = str(path)
    for count, mode in ((63, "independent"), (64, "independent"), (65, "independent"),
                        (65, "promotion"), (63, "distinct"), (64, "distinct"), (65, "distinct")):
        stem = f"paths-{count}-{mode}"
        source = work / f"{stem}.clyth"
        llvm = work / f"{stem}.ll"
        binary = work / stem
        source.write_text(fixture(count, mode))
        command = [str(args.compiler.resolve()), "build", str(source), "--mecc=true", "-j4"]
        rejected = mode == "distinct" and count > 64
        log, _ = invoke(command + ["--emit-llvm-ir", "-o", str(llvm)],
                        work / f"{stem}-ir.log", env, 2 if rejected else 0)
        if rejected:
            assert "MECC OG lifetime path budget exceeded" in log
            assert not llvm.exists()
        else:
            body = re.search(r"^define \w+ @populate\(([^\n]+)\) \{\n(.*?)^}", llvm.read_text(), re.M | re.S)
            assert body, f"missing populate in {llvm}"
            promoted = mode == "promotion"
            assert re.findall(r"%estate\.\d+", body[1]) == (["%estate.0"] if promoted else [])
            assert ("@clyth_estate_adopt(ptr %estate.0," in body[2]) == promoted
            invoke(command + ["-o", str(binary)], work / f"{stem}-build.log", env, 0)
            _, audit = invoke([str(binary)], work / f"{stem}-run.log", env, 0)
            assert audit["entitiesCreated"] == audit["entitiesDestroyed"] == (4 if mode == "distinct" else 3)
            if mode != "distinct":
                assert audit["regionsCreated"] == (2 if promoted else 3)
        print(f"{stem} passed", flush=True)


if __name__ == "__main__":
    main()
