# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Count executed optimized LLVM blocks in the real identifier-family application."""
import argparse
import collections
import json
import re
import subprocess
from pathlib import Path
from run import digest


def profile(sdk, source, corpus, out):
    out.mkdir(exist_ok=True, parents=True)
    cc = sdk / "libexec/zig-c.sh"
    opt = out / "families.opt.ll"
    subprocess.run([cc, "-S", "-emit-llvm", "-g0", source, "-o", opt], check=True)
    asm = out / "families.s"
    subprocess.run([cc, "-S", "-g0", source, "-o", asm], check=True)
    lines = opt.read_text().splitlines()
    blocks, output = [], []
    name = None
    body = []
    for line in lines:
        if line.startswith("define "):
            name = line.split("@", 1)[1].split("(")[0]
        if name and (line == "}" or re.match(r'^[-.\w]+:', line)):
            if body:
                blocks.append((name, body))
                # Insert after phi nodes and before the first executable instruction.
                i = next(i for i, s in enumerate(body) if s.startswith("  ") and " = phi " not in s)
                n = len(blocks)-1
                output.extend(body[:i])
                output.extend([f"  %visit.{n} = load volatile i64, ptr @hit.{n}",
                               f"  %next.{n} = add i64 %visit.{n}, 1",
                               f"  store volatile i64 %next.{n}, ptr @hit.{n}"])
                output.extend(body[i:])
                body = []
            if line == "}":
                name = None
        if name and not line.startswith("define "):
            body.append(line)
        else:
            output.append(line)
    for n in range(len(blocks)):
        output.append(f"@hit.{n} = global i64 0")
    instrument = out / "observe.ll"
    instrument.write_text("\n".join(output)+"\n")
    observer = out / "read.c"
    observer.write_text('#include <stdio.h>\n'+''.join(f'extern unsigned long long h{n} __asm__("hit.{n}");\n' for n in range(len(blocks)))+
                        '__attribute__((destructor)) static void dump(void){\n'+''.join(f'fprintf(stderr,"%llu\\n",h{n});\n' for n in range(len(blocks)))+'}\n')
    obj = out / 'observe.o'
    zig = subprocess.check_output([sdk/'libexec/resolve-zig.sh'], text=True).strip()
    subprocess.run([zig,'cc','-target','x86_64-linux-musl','-O0','-c',instrument,'-o',obj],check=True)
    exe=out/'observe'
    subprocess.run([cc,obj,observer,*(sdk/'lib'/f for f in ('platform.o','standard.o','allocator.o')),'-o',exe],check=True)
    result=subprocess.run([exe],cwd=corpus,capture_output=True,check=True)
    assert result.stdout==(corpus/'expected-index').read_bytes()
    visits=list(map(int,result.stderr.splitlines()))
    assert len(visits)==len(blocks)
    totals=collections.defaultdict(collections.Counter)
    for (name,body),n in zip(blocks,visits):
        if not n: continue
        totals[name]['instructions']+=sum(l.startswith("  ") and not l.lstrip().startswith((";","i32 ","]")) for l in body)*n
        if body[0].startswith('entry:'): totals[name]['entries']+=n
        for line in body:
            match=re.search(r'\bcall\s+[^@\n]*@([^ (]+)',line)
            if match:totals[name]['call '+match[1]]+=n
    (out/'counts.json').write_text(json.dumps(dict(source=digest(source),optimized=digest(opt),functions=totals),indent=2)+'\n')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('sdk','source','corpus','out'):p.add_argument(name,type=lambda s: Path(s).resolve())
    args=p.parse_args()
    profile(args.sdk,args.source,args.corpus,args.out)
