#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Run the installed debugger, using a source-matched archive and no GDB."""
from pathlib import Path
import os
import subprocess as sp
import sys
import tempfile

sdk = Path(sys.argv[1]).resolve()
tool = sdk / 'bin/clyth'
cdb = sdk / 'bin/cdb'


def check(*argv, prompt='', expected=(), reject=False):
    run = sp.run(argv, input=prompt, stdout=sp.PIPE, stderr=sp.STDOUT,
                 text=True, timeout=150)
    if (run.returncode != 0) != reject or any(line not in run.stdout for line in expected):
        raise AssertionError((argv, run.returncode, expected, run.stdout))
    print(run.stdout, end='')


with tempfile.TemporaryDirectory() as directory:
    os.chdir(directory)
    module = Path('prices.clyth')
    module.write_text("""int32 charge(int32 units) {
    int32 cost = units * 11;
    return cost;
}
""")
    Path('cart.clyth').write_text("""import prices
int32 main() {
    int32 amount = charge(6);
    return amount - 66;
}
""")
    check(tool, 'build-module', module, '--name', 'prices', '-o', 'prices.cmod')
    build = [tool, 'build', '--debug', 'cart.clyth', '--module', 'prices=prices.cmod',
             '--debug-module', 'prices=prices.clyth', '-o']
    check(*build, 'cart')
    module.write_text(module.read_text().replace('11', '12'))
    check(*build, 'stale', expected=['does not reproduce compiled module prices'], reject=True)
    assert not Path('stale').exists()
    module.unlink()
    Path('cart.clyth').unlink()
    check(cdb, 'run', './cart',
          prompt='files\nbreakpoint add cart.clyth:3\nstart\nstep into\nstack\nshow units\n'
                 'step over\nshow cost\nstep out\nshow amount\nresume\n',
          expected=['prices.clyth:2', 'prices.charge', 'units = 6', 'cost = 66',
                    'cart.clyth:4', 'amount = 66', 'Program exit status 0'])
    Path('deep.clyth').write_text("""struct Site { int64 id; }
struct Team { Site site; int32 code; }
struct Order { Team team; int32 units;
    int32 count() {
        return this.units;
    }
}
int32 main() {
    Order order = new Order();
    Team group = new Team();
    group.site = new Site();
    group.site.id = 5000000000;
    order.team = group.transfer();
    int64 value = order.team.site.id;
    order.units = 2;
    order.team.code = 7;
    return order.units - 2;
}
""")
    check(tool, 'build', '--debug', 'deep.clyth', '-o', 'deep')
    check(cdb, 'run', './deep', prompt='breakpoint add deep.clyth:17\nstart\nshow order\n'
          'show order.team.site.id + 5\nresume\n',
          expected=['order.team.code = 7', 'order.team.site.id = 5000000000',
                    'order.team.site.id + 5 = 5000000005', 'Program exit status 0'])
    source = sdk/'share/clyth/stdlib/modules/clyth-math/examples/calculus.clyth'
    check(tool, 'build', '--debug', source, '--debug-module', 'clyth-math', '-o', 'calc')
    check(cdb, 'run', './calc',
          prompt='files\nbreakpoint add calculus.clyth:6\nstart\nstep into\nstack\nresume\n',
          expected=['binary64.clyth', 'clyth-math.mathChecked', 'Slope at 3: 6.00',
                    'Area from 0 to 1: 0.3333', 'Program exit status 0'])
