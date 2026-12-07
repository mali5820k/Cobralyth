#!/usr/bin/env python3
import argparse,json,random,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--bin',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);rng=random.Random(121032);cases=[b'',b'abc',b'\xef\xbb\xbfhello\nworld','é😀\n漢字'.encode(),b'a\0b\r\nc']+[rng.randbytes(rng.randrange(512)) for _ in range(100)];count=0
for data in cases:
 f=a.out/'input.bin';f.write_bytes(data);outputs=[subprocess.check_output([a.bin/lane,f]) for lane in ['location-oracle','location']];assert outputs[0]==outputs[1],data.hex();count+=len(data)+3
result=dict(status='PASS',documents=len(cases),positions=count,seed=121032);(a.out/'results.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
