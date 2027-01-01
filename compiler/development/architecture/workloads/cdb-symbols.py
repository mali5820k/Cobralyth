#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Check the installed optimized companion against a separate ordinary build."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sdk = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    source = sdk / 'share/clyth/examples/cdb-workshop/native.clyth'
    shutil.copyfile(source, root / source.name)

    def run(*args, error=None):
        result = subprocess.run(args, cwd=root, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, timeout=120)
        if error is None:
            assert result.returncode == 0, result.stdout
        else:
            assert result.returncode != 0 and error in result.stdout, result.stdout
        return result.stdout

    run(sdk / 'bin/clyth', 'build', source.name, '-o', 'normal')
    selections = [item for line in ('6','11','13','19','21') for item in ('--line',line)]
    print(run(sdk / 'bin/cdb-build-debug', source.name, '--symbols', *selections,
              '-o', 'optimized').strip())
    normal = (root / 'normal').read_bytes()
    assert normal == (root / 'optimized').read_bytes()
    print('Both executables', len(normal), 'bytes', hashlib.sha256(normal).hexdigest())
    run('./optimized')
    symbols = root / 'optimized.debug'
    meta = json.loads((root / 'optimized.cdb.json').read_text())
    assert meta['sourceSha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert meta['mappedLines'] == [19,21], meta['mappedLines']
    print('DWARF', symbols.stat().st_size, 'bytes', run('llvm-dwarfdump', '--verify', symbols).splitlines()[-1])
    lines = run('readelf','--debug-dump=decodedline','--wide',symbols)
    pc = next(row.split()[2] for row in lines.splitlines() if row.split()[:2] == [source.name,'21'])
    resolve = [sdk / 'bin/cdb-debug','--resolve','optimized']
    answer = run(*resolve, pc)
    assert 'native.clyth:21' in answer, answer
    print(pc, answer.strip())
    run(*resolve, '0x0', error='outside executable code')
    symbols.write_bytes(symbols.read_bytes()+b'x')
    run(*resolve, pc, error='receipt disagree')
    print('Rejected out-of-range PC and mismatched debug file.')

    # The same release compiler should retain the launch and join call sites.
    tool = sdk / 'bin/cdb-build-debug'
    print(run(tool,source.name,'--symbols','--watch','19:units','--watch','21:due','-o','auto'))
    assert normal == (root / 'auto').read_bytes()
    listing = run(sdk/'bin/cdb-debug','--lines','auto')
    print(listing.strip())
    pcs = {int(row.split()[0].split(':')[1]):row.split()[1] for row in listing.splitlines()}
    assert all(pcs[n].startswith('0x') for n in (5,12,19,20,21))
    assert pcs[11]=='unavailable'
    for n,term in [(19,'units: constant 3'),(21,'due: location DW_OP_reg')]:
        info=run(sdk/'bin/cdb-debug','--resolve','auto',pcs[n])
        print(info.strip())
        assert term in info and f'native.clyth:{n}' in info
    run('llvm-dwarfdump','--verify','auto.debug')
    run('./auto')
    print('Automatic companion', (root/'auto.debug').stat().st_size, 'bytes')
    (root/'later.clyth').write_text("""int32 main() {
    Vector<int32> data = [4, 7];
    int32 count = data.size();
    if (count == 2) {
        emitNumber(data[1]);
    }
    emitByte(10);
    return 0;
}
""")
    run(sdk/'bin/clyth','build','later.clyth','-o','vector-ref')
    print(run(tool,'later.clyth','--symbols','--watch','4:count','-o','vector'))
    assert (root/'vector-ref').read_bytes()==(root/'vector').read_bytes()
    assert run('./vector').strip()=='7'
    assert json.loads((root/'vector.cdb.json').read_text())['mappedLines']==[5,7]
    print('Second optimized executable identical. Vector example printed 7.')
