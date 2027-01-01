# SPDX-License-Identifier: MIT
import sys,tempfile,subprocess
from pathlib import Path
for app in sys.argv[1:]:
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
        path=Path(directory)
        (path/'config.json').write_text('{"level":"info","maxBytes":14,"files":2}')
        result=subprocess.run([Path(app).resolve()],capture_output=True,cwd=path,timeout=10)
        assert (result.returncode,result.stdout,result.stderr)==(0,b'Tea & coffee 100%\n',b'one\ntwo\n'),result
        assert not (path/'events.2').exists()
        print(Path(app).name,'streams, format checks, filtering, rotation and close passed')
