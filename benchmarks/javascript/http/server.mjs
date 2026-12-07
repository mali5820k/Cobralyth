import http from 'node:http';
import http2 from 'node:http2';
const backend = process.env.BENCH_PROTOCOL === 'h2' ? http2 : http;
const body = Buffer.from('Hello, World!');
backend.createServer((request,response) => {
  if (request.method !== 'GET' || request.url !== '/') {
    response.writeHead(404).end(); return;
  }
  response.writeHead(200, {'Content-Type':'text/plain','Content-Length':body.length});
  response.end(body);
}).listen(Number(process.argv[2]),'127.0.0.1');
