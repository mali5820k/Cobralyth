# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
import grpc, subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
calls=[]
def batch(iterator,ctx):
    data=list(iterator)
    calls.append(data)
    if data:
        ctx.send_initial_metadata((("trace-padding","~"*21000),))
        yield from data
        yield b'c'*120000
server=grpc.server(ThreadPoolExecutor(max_workers=2))
server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler('workshop.Events',{'Batch':grpc.stream_stream_rpc_method_handler(batch)}),))
port=server.add_insecure_port('127.0.0.1:0')
server.start()
try:
    subprocess.run([Path(sys.argv[1]).resolve(),str(port)],check=True,timeout=10)
    assert calls==[[b'alpha',b'',b'b'*40000],[]],calls
finally:
    server.stop(0).wait()
