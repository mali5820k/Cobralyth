use http_body_util::Full;
use hyper::{body::{Bytes, Incoming}, server::conn::{http1, http2}, service::service_fn, Request, Response};
use hyper_util::rt::{TokioExecutor, TokioIo};
use std::{convert::Infallible,env};
async fn handle(req: Request<Incoming>) -> Result<Response<Full<Bytes>>, Infallible> {
    let ok = req.method() == hyper::Method::GET && req.uri().path() == "/";
    Ok(Response::builder().status(if ok {200} else {404})
        .header("content-type", "text/plain")
        .body(Full::new(Bytes::from_static(if ok {b"Hello, World!"} else {b""}))).unwrap())
}
fn main() -> std::io::Result<()> {
    let port: u16 = env::args().nth(1).unwrap().parse().unwrap();
    let h2 = env::var("BENCH_PROTOCOL").as_deref() == Ok("h2");
    let workers = env::var("BENCH_WORKERS").unwrap_or("1".into()).parse().unwrap();
    tokio::runtime::Builder::new_multi_thread().worker_threads(workers).enable_all().build()?.block_on(async {
        let listener = tokio::net::TcpListener::bind(("127.0.0.1", port)).await?;
        loop {
            let (socket, _) = listener.accept().await?;
            socket.set_nodelay(true)?;
            tokio::spawn(async move {
                let io = TokioIo::new(socket);
                if h2 { let _ = http2::Builder::new(TokioExecutor::new()).serve_connection(io, service_fn(handle)).await; }
                else { let _ = http1::Builder::new().serve_connection(io, service_fn(handle)).await; }
            });
        }
    })
}
