#!/usr/bin/env python3
"""Translate the pinned yyjson 128-bit powers verbatim into native constants."""
from pathlib import Path
import re,hashlib
r=Path(__file__).resolve().parents[2];s=r/'ecosystem/upstream/yyjson/src/yyjson.c'
assert hashlib.sha256(s.read_bytes()).hexdigest()=='ac2e9bbb2e2d9149d90878d40506a1d624fa0b33c979a11b61075c54782c6d6a'
t=s.read_text().split('static const u64 pow10_sig_table[] = {',1)[1].split('};',1)[0]
v=[int(a,16)*2**32+int(b,16) for a,b in re.findall(r'U64\(0x([0-9A-Fa-f]+), 0x([0-9A-Fa-f]+)\)',t)]
assert len(v)==668*2
out='// Tables translated from yyjson 0.12.0, MIT. See PROVENANCE.md.\n'
for name,values in [('yy_num_pow10',v),('yy_num_pow2',[2**i for i in range(64)]),('yy_num_uint10',[10**i for i in range(20)])]:
 out+='uint64[] '+name+' = [\n'+',\n'.join('cast<uint64>(0x%016x)'%i for i in values)+'\n]\n'
out+='float64[] yy_num_double10 = ['+','.join('1e%d'%i for i in range(23))+']\n'
(r/'module-src/runtime/yyjson_clyth/src/number_tables.clyth').write_text(out)
