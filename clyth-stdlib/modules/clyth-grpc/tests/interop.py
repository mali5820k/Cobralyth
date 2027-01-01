# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
from concurrent import futures
from pathlib import Path
import grpc,subprocess,sys,tempfile

received=[]
def echo(raw,ctx):
    received.append(raw)
    if raw==b'bad':ctx.abort(grpc.StatusCode.INVALID_ARGUMENT,'invalid')
    return raw

server=grpc.server(futures.ThreadPoolExecutor(max_workers=2))
service=grpc.method_handlers_generic_handler('workshop.Events',{'Echo':grpc.unary_unary_rpc_method_handler(echo)})
server.add_generic_rpc_handlers((service,))
port=server.add_insecure_port('127.0.0.1:0')
server.start()
try:
    client=Path(sys.argv[1]).resolve()
    first=Path(sys.argv[2]).read_bytes() if len(sys.argv)>2 else bytes.fromhex('08960112057265616479')
    with tempfile.TemporaryDirectory() as td:
        for payload in (first,b'',b'\x00\xff'*7000,b'bad'):
            Path(td,'event.bin').write_bytes(payload)
            Path(td,'reply.bin').unlink(missing_ok=True)
            result=subprocess.run([client,str(port)],cwd=td,capture_output=True,timeout=8)
            if payload==b'bad':
                assert result.returncode==4 and b'gRPC status 3' in result.stdout,result
            else:
                assert result.returncode==0,result
                assert Path(td,'reply.bin').read_bytes()==payload
            assert received[-1]==payload
    assert len(received)==4
    print('gRPC',grpc.__version__,'four calls passed')
finally:
    server.stop(0).wait()
