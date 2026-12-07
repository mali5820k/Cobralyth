// Minimal synchronous adapter restricted to this loopback GET workload.
use std::io::{self, Read, Write};
use std::net::{TcpListener,TcpStream};
fn serve(mut client:TcpStream)->io::Result<()> {
    let mut pending=Vec::new();
    let mut buf=[0u8;2048];
    loop {
        if let Some(end)=pending.windows(4).position(|s|s==b"\r\n\r\n") {
            if !pending.starts_with(b"GET / HTTP/1.1\r\n") {
                client.write_all(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")?;
                return Ok(())
            }
            pending.drain(..end+4);
            client.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 13\r\nContent-Type: text/plain\r\n\r\nHello, World!")?;
        } else {
            let n=client.read(&mut buf)?;if n==0 || pending.len()+n>8192 {return Ok(())}
            pending.extend_from_slice(&buf[..n]);
        }
    }
}
fn main()->io::Result<()> {
    let port=std::env::args().nth(1).unwrap().parse::<u16>().unwrap();
    for client in TcpListener::bind(("127.0.0.1",port))?.incoming(){serve(client?)?;} Ok(())
}
