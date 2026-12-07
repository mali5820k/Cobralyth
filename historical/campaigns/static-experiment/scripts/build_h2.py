#!/usr/bin/env python3
import argparse,os,json,re,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--debug-ownership',action='store_true');p.add_argument('--compiler',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--work',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];a.work.mkdir(parents=True,exist_ok=True)
types='H2SendVector,H2PullVector,H2WriteBatch,H2Request,H2HpackHeader,H2HpackBlock,H2Generator,H2HpackText,H2HpackEntry'
owners='H2Socket.writeBatch,H2SendVector.pull,H2SendVector.owner,H2WriteBatch.pull,H2Http1Connection.request,H2Http2Stream.request,H2Http2Stream.decoded,H2Request.generator,H2HpackHeader.name,H2HpackHeader.value,H2HpackEntry.name,H2HpackEntry.value,H2HpackBlock.method,H2HpackBlock.authority,H2HpackBlock.path,H2HpackBlock.protocolName,H2HpackBlock.expect,H2HpackBlock.datagram'
rows=[]
for lane in ['control','experiment']:
 e=dict(os.environ,CLYTH_STATIC_OWNERSHIP_DEBUG='1' if a.debug_ownership and lane=='experiment' else '0',CLYTH_HOME=str(r),CLYTH_DISTRIBUTION_ROOT=str(r),CLYTH_ZIG=str(a.zig.resolve()),CLYTH_CORE_IR='1',CLYTH_PRODUCTION_LTO='off',CLYTH_KEEP_TEMP='1',CLYTH_EXPERIMENT_STATIC_TYPES=types if lane=='experiment' else '',CLYTH_EXPERIMENT_STATIC_OWNERS=owners if lane=='experiment' else '',CLYTH_EXPERIMENT_STATIC_SHARED_TYPES='H2HpackText' if lane=='experiment' else '')
 log=a.work/(lane+'-build.log');exe=a.work/lane
 with log.open('w') as f:q=subprocess.run([str(a.compiler.resolve()),'build',str(r/'static-experiment/tests/h2_server.clyth'),'--mecc=true','-j4','-o',str(exe)],env=e,stdout=f,stderr=subprocess.STDOUT,timeout=300)
 assert q.returncode==0,log.read_text()[-5000:]
 build=re.findall('temporary build directory: (.+)',log.read_text())[-1];rows.append(dict(lane=lane,build=build,executable=str(exe.resolve()),types=e['CLYTH_EXPERIMENT_STATIC_TYPES'],owners=e['CLYTH_EXPERIMENT_STATIC_OWNERS']))
 (a.work/'builds.json').write_text(json.dumps(rows,indent=2));print(lane,build,flush=True)
