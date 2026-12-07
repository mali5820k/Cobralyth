# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Exercise the public Clyth V1.0.0 server, including flow control and peer teardown."""
import argparse
from pathlib import Path
import socket
import subprocess
import sys
from contextlib import closing

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / 'benchmarks/harness/h2'))
from h2_client import frame, headers
from wire import eviction, fresh_client, pipelined
from response_headers import Inflater


def read_frame(client):
    header = client.read(9)
    return (header[3], header[4], int.from_bytes(header[5:9], 'big') & 0x7fffffff,
            client.read(int.from_bytes(header[:3], 'big')))


def check_response_headers(client):
    expected = [(b':status', b'200'), (b'server', b'h2o/2.3.0-DEV@8c95f06'),
                (b'content-type', b'text/plain'), (b'content-length', b'13')]
    with closing(Inflater()) as decoder:
        for stream, limit, head in [(1, None, False), (3, None, False), (5, 0, True),
                                    (7, None, False), (9, 4096, False)]:
            if limit is not None:
                decoder.limit(limit)
                client.socket.sendall(frame(4, 0, 0, b'\0\1' + limit.to_bytes(4, 'big')))
            request = headers()
            if head:
                request = b'\x02\x04HEAD' + request[1:]
            client.socket.sendall(frame(1, 5, stream, request))
            block, body = bytearray(), bytearray()
            seen = False
            while True:
                kind, flags, sid, data = read_frame(client)
                assert kind not in (3, 7), (kind, data.hex())
                if kind == 4 and not flags & 1:
                    client.socket.sendall(frame(4, 1, 0))
                if sid != stream:
                    continue
                if kind in (1, 9):
                    block.extend(data)
                    if flags & 4:
                        fields = decoder.decode(block)
                        assert fields[0] == expected[0] and sorted(fields) == sorted(expected), fields
                        seen = True
                if kind == 0:
                    assert seen and not head
                    body.extend(data)
                if kind in (0, 1) and flags & 1:
                    assert seen and bytes(body) == (b'' if head else b'Hello, World!')
                    break


def check(exe, log):
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    with log.open('w') as output, subprocess.Popen([exe, str(port)], stdout=output, stderr=output) as proc:
        try:
            with closing(fresh_client(proc, port, log)) as client:
                check_response_headers(client)
            with closing(fresh_client(proc, port, log)) as client:
                for extra in [0, 0, 20, 40, 0]:
                    client.request(extra)
            with closing(fresh_client(proc, port, log)) as client:
                eviction(client)
            with closing(fresh_client(proc, port, log)) as client:
                pipelined(client, 16)
            # An unrelated socket must make progress while a header block is split.
            with closing(fresh_client(proc, port, log)) as a, closing(fresh_client(proc, port, log)) as b:
                block = headers()
                a.socket.sendall(frame(1, 1, 1, block[:3]))
                b.request()
                a.socket.sendall(frame(9, 4, 1, block[3:]))
                while True:
                    kind, flags, stream, data = read_frame(a)
                    assert kind not in (3, 7)
                    if kind == 0 and flags & 1 and stream == 1:
                        assert data == b'Hello, World!'
                        break
            with closing(fresh_client(proc, port, log)) as client:
                # Three bytes of DATA may be sent before the next window update.
                client.socket.sendall(frame(4, 0, 0, b'\x00\x04' + (3).to_bytes(4,'big')) +
                                      frame(1, 5, 1, headers()))
                response = bytearray()
                while True:
                    kind, flags, stream, data = read_frame(client)
                    assert kind not in (3, 7)
                    if kind == 0 and stream == 1:
                        response.extend(data)
                        if flags & 1:
                            break
                        assert response == b'Hel'
                        client.socket.sendall(frame(8, 0, 1, (10).to_bytes(4, 'big')))
                assert response == b'Hello, World!'
            for cycle in range(4):
                with closing(fresh_client(proc, port, log)) as client:
                    for i in range(100):
                        client.request((0,20,40)[i%3])
            # Reset and close with a decoded request still pending. SIGTERM
            # must also destroy a second live connection and all of its peers.
            with closing(fresh_client(proc, port, log)) as a, closing(fresh_client(proc, port, log)) as b:
                a.socket.sendall(frame(1,4,1,headers()) + frame(3,0,1,(8).to_bytes(4,'big')))
                b.request()
                b.socket.sendall(frame(1,4,3,headers(20)))
                proc.terminate()
                assert proc.wait(10) == 0, log.read_text()
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    print('PASS: plaintext, HPACK eviction, pipeline, continuation, simultaneous connections, flow control, reset and shutdown')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('server', type=Path)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    check(args.server.resolve(), args.log.resolve())
