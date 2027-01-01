# SPDX-License-Identifier: MIT
"""Pass the directory containing initdb and postgres, followed by one or more compiled test programs."""
from pathlib import Path
import os, socket, secrets, subprocess as sp, sys, tempfile, time
bin=Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
    cwd=Path(temp)
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=str(s.getsockname()[1])
    password=cwd/'password'
    password.write_text(secrets.token_hex(16))
    password.chmod(0o600)
    sp.run([bin/'initdb','--no-locale','-E','UTF8','-U','tester','--pwfile',password,'--auth=scram-sha-256','-D','database'],cwd=cwd,check=True,stdout=sp.DEVNULL)
    with (cwd/'server.log').open('w') as output:
        server=sp.Popen([bin/'postgres','-D','database','-h','127.0.0.1','-p',port,'-k',''],cwd=cwd,stdout=output,stderr=output)
        try:
            for _ in range(200):
                if server.poll() is not None:raise RuntimeError((cwd/'server.log').read_text())
                if 'ready to accept connections' in (cwd/'server.log').read_text():break
                time.sleep(.05)
            else: raise TimeoutError()
            for name in sys.argv[2:]:
                sp.run([Path(name).resolve(),port],cwd=cwd,check=True,timeout=60)
        finally:
            server.terminate()
            server.wait(timeout=15)
