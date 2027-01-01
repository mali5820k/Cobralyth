# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
import subprocess,sys
cluster="--cluster" in sys.argv
expected=b"Three leaders and offsets passed\n" if cluster else (b"Clyth batch\n" if "--batch" in sys.argv else b"Clyth event\n")
broker=subprocess.Popen([sys.argv[1]]+(["--cluster"] if cluster else []),stdout=subprocess.PIPE,stdin=subprocess.PIPE,text=True)
try:
    port=broker.stdout.readline().strip().split(':')[-1]
    for index in range(3):
        res=subprocess.run([sys.argv[2],port],timeout=12,capture_output=True)
        assert res.returncode==0 and res.stdout==expected, res
    print("Three brokers, three partitions and three batches per partition passed" if cluster else "Three produce and fetch calls matched")
finally:
    broker.stdin.close()
    broker.wait(timeout=8)
