#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Build the constrained HTTP/1.1 listener and exercise real IPv4 loopback connections."""
import argparse
from contextlib import closing
import hashlib
import http.client
import json
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import time

PKG = Path(__file__).resolve().parents[1]



def qualify(out, sdk, tls):
    def build(*args):
        subprocess.run([sdk, *args, '--no-packages'], cwd=out, check=True)
    build('build-module', tls, '--name', 'c-openssl', '-o', 'c-openssl.cmod')
    bindings = ['--module', 'c-openssl=c-openssl.cmod']
    build('build-module', PKG, '--name', 'clyth-http', *bindings, '-o', 'clyth-http.cmod')
    build('build', PKG/'examples/web/service.clyth', *bindings, '--module', 'clyth-http=clyth-http.cmod', '-o', 'service')
    with socket.socket() as reserve:
        reserve.bind(('127.0.0.1', 0))
        port = reserve.getsockname()[1]
    cases = []
    def connect():
        return socket.create_connection(('127.0.0.1', port), timeout=4)
    def request(line, *fields, body=b''):
        return line + b'\r\n' + b''.join(field + b'\r\n' for field in fields) + b'\r\n' + body
    def receive(conn, method):
        response = http.client.HTTPResponse(conn, method=method)
        response.begin()
        return response.status, response.headers, response.read()
    def exchange(name, data, status, body=None, method='GET'):
        with connect() as conn:
            conn.sendall(data)
            code, fields, content = receive(conn, method)
            assert code == status, (name, code, fields, content)
            if body is not None:
                assert content == body, (name, content, body)
            if fields['Connection'] == 'close':
                assert conn.recv(1) == b'', name
        cases.append(name)
        return fields
    def get(target):
        return request(b'GET ' + target + b' HTTP/1.1', b'Host: example.test')
    with (out/'http1-service.log').open('wb') as logs, subprocess.Popen([out/'service', '--http1', str(port)],
                                                                       cwd=out, stdout=logs, stderr=logs) as server:
        try:
            deadline = time.monotonic()+6
            while True:
                try:
                    with connect():
                        break
                except OSError:
                    if server.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError(f'listener unavailable: {(out/"http1-service.log").read_text()}')
                    time.sleep(.03)
            with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=3)) as client:
                client.request('POST', '/echo', b'{"items": [1, 2]}', {'Content-Type': 'application/json'})
                response = client.getresponse()
                assert (response.status, response.read(), response.headers['Content-Type']) == (200, b'{"items":[1,2]}', 'application/json')
                cases.append('python-http.client-json')
            exchange('routing', get(b'/hello/A%2FB?x=y'), 200, b'Hello A%2FB')
            exchange('query', get(b'/query?first=1&second=2'), 200, b'first=1&second=2')
            exchange('missing-route', get(b'/missing'), 404, b'Not Found')
            exchange('handler-exception', get(b'/fail'), 500, b'Internal Server Error')
            rejected = exchange('provisional-headers-discarded', get(b'/bad-response'), 500)
            assert rejected['x-provisional'] is None
            fields = exchange('repeated-response-fields', get(b'/redirect'), 303)
            assert len(fields.get_all('set-cookie')) == 2 and fields['location'] == '/hello/Ada'
            assert exchange('204-no-length', get(b'/empty'), 204, b'')['content-length'] is None
            hs = exchange('head-would-be-length', request(b'HEAD /hello/Ada HTTP/1.1', b'host: localhost'), 200, b'', 'HEAD')
            assert hs['content-length'] == '9'
            exchange('middleware', request(b'GET /hello/A HTTP/1.1', b'HoST: example.test:8080', b'X-Paused: yes'), 503)
            exchange('repeated-request-fields', request(b'GET /parts HTTP/1.1', b'Host: localhost', b'x-Part: left', b'X-PART:\tright\t'), 200, b'leftright')
            binary = bytes(range(256))*4096
            frame = request(b'POST /bytes HTTP/1.1', b'Host: localhost', b'Content-Length: 1048576')
            with connect() as pending:
                pending.sendall(frame[:-1])
                exchange('independent-peer-during-fragment', get(b'/hello/Second'), 200, b'Hello Second')
                time.sleep(.02)
                pending.sendall(frame[-1:]+binary[:97])
                time.sleep(.02)
                pending.sendall(binary[97:])
                code, fields, body = receive(pending, 'POST')
                assert code == 200 and body == binary and int(fields['content-length']) == len(body)
                cases.append('fragmented-header-body-exact-1MiB-binary')
            with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=4)) as client:
                parts = [binary[:4369], binary[4369:4441], binary[4441:]]
                client.request('POST', '/bytes', iter(parts), encode_chunked=True)
                response = client.getresponse()
                assert response.status == 200 and response.read() == binary
                cases.append('python-chunked-interop-exact-limit')
            chunk_head = request(b'POST /bytes HTTP/1.1', b'Host: localhost', b'Transfer-Encoding: ChUnKeD')
            exchange('empty-chunked', chunk_head+b'00\r\n\r\n', 200, b'')
            exchange('chunk-extensions', chunk_head+b'3 ; k = "a\\" b"; flag\r\nX\0Y\r\nA;foo=one\r\n0123456789\r\n0;complete\r\n\r\n',
                     200, b'X\0Y0123456789')
            with connect() as partial:
                partial.sendall(chunk_head + b'3;ext')
                time.sleep(.02)
                partial.sendall(b'=yes\r\nA\0B\r\n2\r')
                time.sleep(.02)
                partial.sendall(b'\nCD\r\n0\r\n\r')
                time.sleep(.02)
                partial.sendall(b'\n')
                assert receive(partial, 'POST')[2] == b'A\0BCD'
                cases.append('chunk-fragmentation-across-reads')
            for name, framing, expected in [
                ('bad-chunk-size', b'g\r\n', 400), ('empty-chunk-size', b'\r\n', 400),
                ('bad-chunk-ending', b'1\r\nAxx', 400), ('oversized-chunk', b'100001\r\n', 413),
                ('invalid-chunk-extension', b'3;a="abc\r\n', 400),
                ('nonempty-trailer', b'0\r\nX-Trailer: x\r\n\r\n', 400),
                ('chunk-line-limit', b'1;'+b'x'*260, 413),
                ('chunk-count-limit', b'1\r\nx\r\n'*4097+b'0\r\n\r\n', 413),
                ('total-framing-limit', (b'1;x='+b'a'*128+b'\r\nx\r\n')*504 + b'0\r\n\r\n', 413),
            ]:
                exchange(name, chunk_head+framing, expected)
            # One read can contain the end of a chunked body and more request heads.
            # Consume all responses with one reader so its read-ahead is retained.
            with connect() as piped, piped.makefile('rb') as stream:
                last=request(b'GET /hello/Two HTTP/1.1', b'Host: localhost',
                             b'Connection: keep-alive', b'Connection: Example, cLoSe')
                piped.sendall(chunk_head+b'3\r\nabc\r\n0\r\n\r\n'+get(b'/hello/One')+last+get(b'/missing'))
                for i,expected in enumerate([b'abc', b'Hello One', b'Hello Two']):
                    assert stream.readline()==b'HTTP/1.1 200 OK\r\n'
                    headers=http.client.parse_headers(stream)
                    assert stream.read(int(headers['Content-Length']))==expected
                    assert (headers.get('Connection')=='close')==(i==2)
                assert stream.read(1)==b''
                cases.append('ordered-chunked-pipeline-and-explicit-close')
            with closing(http.client.HTTPConnection('127.0.0.1',port,timeout=3)) as client:
                client.connect()
                original=client.sock
                for method,target,payload,expect in [
                    ('HEAD','/hello/Head',None,b''),('GET','/empty',None,b''),
                    ('POST','/bytes',b'ab\x00cd',b'ab\x00cd'),('GET','/missing',None,b'Not Found'),
                    ('GET','/hello/Last',None,b'Hello Last')]:
                    client.request(method,target,payload)
                    response=client.getresponse()
                    assert response.read()==expect and not response.will_close and client.sock is original
                cases.append('reuse-one-socket-head-204-fixed-body-and-404')
            headers = [
                ('missing-host', [], 400), ('invalid-host', [b'Host: user@host'], 400),
                ('duplicate-host', [b'Host:a', b'Host:b'], 400), ('invalid-host-port', [b'Host:localhost:65536'], 400),
                ('whitespace-in-name', [b'Host : localhost'], 400), ('obs-fold', [b'Host: localhost', b' next'], 400),
                ('embedded-header-control', [b'Host: localhost', b'x-field: a\0b'], 400),
                ('invalid-content-length', [b'Host:a', b'Content-Length: -1'], 400),
                ('duplicate-content-length', [b'Host:a', b'Content-Length:0', b'Content-Length:0'], 400),
                ('list-content-length', [b'Host:a', b'Content-Length:0,0'], 400),
                ('over-limit-body', [b'Host:a', b'Content-Length:1048577'], 413),
                ('decimal-overflow', [b'Host:a', b'Content-Length:'+b'9'*60], 413),
                ('ambiguous-framing', [b'Host:a', b'Content-Length:0', b'Transfer-Encoding:chunked'], 400),
                ('unsupported-encoding', [b'Host:a', b'Transfer-Encoding:gzip, chunked'], 501),
                ('duplicate-transfer-encoding', [b'Host:a', b'Transfer-Encoding:chunked', b'Transfer-Encoding:chunked'], 400),
                ('empty-transfer-encoding', [b'Host:a', b'Transfer-Encoding:'], 400),
                ('unsupported-trailer-declaration', [b'Host:a', b'Transfer-Encoding:chunked', b'Trailer:x-check'], 501),
                ('expect', [b'Host:a', b'Expect: 100-continue'], 417),
                ('upgrade', [b'Host:a', b'Upgrade:h2c'], 501),
                ('field-count-limit', [b'Host:a']+[b'x-repeat: x']*100, 431),
            ]
            for name, headers_, status in headers:
                assert exchange(name, request(b'POST /bytes HTTP/1.1', *headers_), status)['Connection']=='close'
            exchange('head-size-limit', b'GET / HTTP/1.1\r\nHost: localhost\r\nx:'.ljust(16384, b'a'), 431)
            for name, line, status in [
                ('old-version', b'GET /hello/Ada HTTP/1.0', 505),
                ('malformed-target', b'GET /hello/%GG HTTP/1.1', 400),
                ('target-fragment', b'GET /hello/Ada#frag HTTP/1.1', 400),
                ('absolute-target', b'GET http://localhost/ HTTP/1.1', 400),
                ('invalid-request-line', b'GET  /hello/Ada HTTP/1.1', 400),
                ('invalid-method', b'G(ET /hello/Ada HTTP/1.1', 400),
            ]:
                exchange(name, request(line, b'Host: localhost'), status)
            with connect() as truncated:
                truncated.sendall(request(b'POST /bytes HTTP/1.1', b'Host:a', b'Content-Length:20', body=b'partial'))
                truncated.shutdown(socket.SHUT_WR)
                assert truncated.recv(1) == b''
                cases.append('unfinished-body-never-dispatched')
            exchange('service-still-usable', get(b'/hello/Live'), 200, b'Hello Live')
            server.send_signal(signal.SIGTERM)
            assert server.wait(timeout=4) == 0
        finally:
            if server.poll() is None:
                server.kill()
                server.wait()
    return dict(cases=cases, protocol='HTTP/1.1 origin form, persistent, fixed length or chunked with ordered responses',
                sdk=json.loads(subprocess.check_output([sdk, '--metadata']))['release'],
                serviceSha256=hashlib.sha256((out/'service').read_bytes()).hexdigest(),
                moduleSha256=hashlib.sha256((out/'clyth-http.cmod').read_bytes()).hexdigest(), gracefulExit=True)


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--compiler', type=Path, default=shutil.which('clythc'))
    parser.add_argument('--tls', type=Path, default=PKG.parent/'c-openssl', help='root of c-openssl sources')
    args=parser.parse_args()
    if not args.compiler:
        parser.error('install clythc or pass --compiler')
    out=args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    result=qualify(out,Path(args.compiler).resolve(strict=True),args.tls.resolve(strict=True))
    (out/'http1-wire.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'{len(result["cases"])} HTTP/1.1 wire cases passed.')
