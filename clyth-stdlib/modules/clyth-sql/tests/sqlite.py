# SPDX-License-Identifier: MIT
import sqlite3,subprocess,sys,tempfile
from pathlib import Path
for size in (512,4096,65536):
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        p=Path(temp)/'fixture.db'
        c=sqlite3.connect(p)
        c.execute(f'PRAGMA page_size={size}')
        c.execute('create table items(id integer,label text,bin blob,opt text,score integer)')
        c.executemany('insert into items values(?,?,?,?,?)',[(i-444,'café',b'a\0b',None,-1234567890123) for i in range(900)])
        c.execute('create table large(data text)')
        c.execute('insert into large values(?)',('xy'*40000,))
        c.commit()
        c.close()
        bad=bytearray(p.read_bytes())
        bad[108:110]=b'\0\1'
        (p.parent/'bad.db').write_bytes(bad)
        for exe in sys.argv[1:]:
            subprocess.run([Path(exe).resolve()],cwd=temp,check=True,timeout=20)
