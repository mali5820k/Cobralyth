use std::time::Instant;
use std::io::{self,Write};
fn batch(seed:i32,kind:i32)->bool {
    if kind==2 {
        let mut m=std::collections::HashMap::new();
        for i in 0..16384 {m.insert((i*40503+seed)&16383,i+1);}
        return (0..16384).all(|i| m.get(&((i*40503+seed)&16383))==Some(&(i+1)));
    }
    if kind==3 {
        let mut s=std::collections::HashSet::new();
        for i in 0..16384 {s.insert((i*40503+seed)&16383);}
        return (0..16384).all(|i| s.contains(&((i*40503+seed)&16383)));
    }
    let mut v=Vec::new();
    for i in 0..16384 {v.push((i*40503+seed)&16383);}
    v.iter().enumerate().all(|(i,x)| *x==((i as i32*40503+seed)&16383))
}
fn main(){
    let seconds:u64=std::env::args().nth(1).unwrap().parse().unwrap();
    let kind:i32=std::env::args().nth(2).unwrap_or("1".into()).parse().unwrap();
    assert!((1..=3).contains(&kind));
    let origin=Instant::now();let mut seed=173;let mut out=io::BufWriter::new(io::stdout().lock());
    for sec in 1..=seconds{
        let mut bins=[0;256]; let end=loop{
            let start=Instant::now();assert!(batch(seed, kind));let end=Instant::now();
            let mut ns=end.duration_since(start).as_nanos() as usize;let mut shift=0;
            while ns>=16 && shift<30 {ns/=2;shift+=1;}bins[(shift*8+ns).min(255)]+=1;
            seed=(seed+1)&16383;let elapsed=end.duration_since(origin).as_nanos() as u64;
            if elapsed>=sec*1000000000 {break elapsed;}
        };
        write!(out,"{}",end).unwrap();for v in bins {write!(out," {}",v).unwrap();}writeln!(out).unwrap();out.flush().unwrap();
    }
}
