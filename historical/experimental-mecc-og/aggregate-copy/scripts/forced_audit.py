#!/usr/bin/env python3
"""Read-only audit of a fully static fixture, which need not initialize OG."""
import argparse,json,os,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--suite',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();w=a.work.resolve();w.mkdir(parents=True,exist_ok=True)
log=(a.suite/'value_copy_index_backedge-og-build.log').read_text();b=Path(re.findall(r'temporary build directory:\s*(.+)',log)[-1]);src=w/'audit.c';src.write_text('#include <stdlib.h>\nextern void og_runtime_report(void);\n__attribute__((constructor)) static void init(void){atexit(og_runtime_report);}\n');cc=[str(a.zig.resolve()),'cc','-target','x86_64-linux-musl','-O2','-fno-sanitize=all'];obj=w/'audit.o';subprocess.run(cc+['-c',str(src),'-o',str(obj)],check=True)
units=sorted(b.glob('unit-*.o'),key=lambda p:int(p.stem.split('-')[1]));objects=units+sorted(b.glob('native-*/*.o'))+[b/'clyth_mecc_runtime.o',b/'clyth_exception_runtime.o',obj];exe=w/'fixture';subprocess.run(cc+['-o',str(exe)]+list(map(str,objects)),check=True)
q=subprocess.run([str(exe)],env=dict(os.environ,CLYTH_OG_AUDIT='1'),capture_output=True,text=True,timeout=60);text=q.stdout+q.stderr;(w/'run.log').write_text(text);matches=re.findall(r'OG_AUDIT (\{[^\n]+\})',text);audit=json.loads(matches[-1]) if matches else None
ok=q.returncode==0 and audit and audit['staticEntities']==3 and all(audit[k]==0 for k in ['liveEntities','liveRegions','dynamicGuards','entitiesCreated','guardsCreated','metadataOperations'])
r=dict(status='PASS' if ok else 'FAIL',audit=audit,runtimeModified=False,method='Read-only exported report registered by a test-only constructor; no ownership behavior or runtime source changed');(w/'forced-audit.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r));raise SystemExit(not ok)
