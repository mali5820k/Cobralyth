# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
import grpc, subprocess, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

both = threading.Barrier(2, timeout=5)
closed = threading.Event()
completed = []

def chat(requests, ctx):
    assert next(requests) == b'ready'
    both.wait()
    yield b'go'
    data = next(requests)
    assert data == bytes((i+data[0])%256 for i in range(220000))
    yield data
    assert list(requests) == [b'']
    completed.append(data[0])
    yield b''

def fail(requests, ctx):
    assert list(requests) == [b'open']
    yield b'partial'
    ctx.abort(grpc.StatusCode.INVALID_ARGUMENT, 'rejected after first response')

def stop(requests, ctx):
    assert next(requests) == b'ready'
    assert ctx.add_callback(closed.set)
    yield b'go'
    closed.wait(4)

server = grpc.server(ThreadPoolExecutor(max_workers=4),
                     options=[('grpc.http2.bdp_probe', 0)])
server.add_generic_rpc_handlers((grpc.method_handlers_generic_handler('workshop.Events', {
    'Chat': grpc.stream_stream_rpc_method_handler(chat),
    'Fail': grpc.stream_stream_rpc_method_handler(fail),
    'Stop': grpc.stream_stream_rpc_method_handler(stop),
}),))
port = server.add_insecure_port('127.0.0.1:0')
server.start()
try:
    subprocess.run([Path(sys.argv[1]).resolve(), str(port)], check=True, timeout=15)
    assert sorted(completed) == [1, 2]
    assert closed.wait(2)
    print('Two concurrent bidirectional calls, large messages, half-close, late status and cancellation passed')
finally:
    server.stop(0).wait()
