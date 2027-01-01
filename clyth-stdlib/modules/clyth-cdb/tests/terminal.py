# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
import os,pty,select,re,termios,subprocess,sys,time,signal
m,s=pty.openpty()
saved=termios.tcgetattr(s)
def see(needle):
 data=b''; end=time.monotonic()+3
 while time.monotonic()<end:
    if select.select([m],[],[],.2)[0]:data+=os.read(m,65536)
    if needle in data:return
    if proc.poll()!=None:break
 raise AssertionError((needle,data[-250:],proc.poll()))
def send(keys,expect):
 os.write(m,keys);see(expect)
proc=subprocess.Popen([sys.argv[1],'tui',sys.argv[2],'--at','13'],stdin=s,stdout=s,stderr=s)
try:
 see(b'total = 30')
 send(b'\033[35;110R',b'INSPECT   /   Locals')
 send(b'\033[B',b'Step 14 / 20')
 send(b'\033[<64;8;11M',b'Step 11 / 20')
 send(b'\033[<0;3;6M',b'Step 1 / 20')
 send(b'\033[<0;110;34M',b'Step 20 / 20')
 send(b'\033[H',b'Step 0 / 20')
 send(b'\033[<0;38;33M',b'INSPECT   /   Stack')
 send(b'\033[17;60R',b'INSPECT   /   Stack')
 send(b'\t',b'TIMELINE')
 send(b'\033[6~',b'Step 10 / 20')
 send(b'\033[9;33R',b'Enlarge')
 send(b'\033[30;95R',b'INSPECT')
 send(b":12\x7f3\r",b"Step 13 / 20")
 send(b"4",b"INSPECT   /   Lifetime")
 send(b"3",b"INSPECT   /   Threads")
 send(b'q',b'\033[?1049l')
 assert proc.wait(timeout=2)==0 and termios.tcgetattr(s)==saved
 print('raw keys, mouse click, wheel, scrub, inspector, wide / compact / minimum layouts and tty restoration passed')
finally:
 if proc.poll()==None:proc.terminate();proc.wait(timeout=2)
proc=subprocess.Popen([sys.argv[1],'tui',sys.argv[2]],stdin=s,stdout=s,stderr=s)
try:
 see(b'TIMELINE')
 proc.terminate()
 see(b'\033[?1049l')
 assert proc.wait(timeout=2)==0 and termios.tcgetattr(s)==saved
 print('SIGTERM restored terminal settings')
finally:
 if proc.poll()==None:proc.kill();proc.wait()
os.close(m);os.close(s)
