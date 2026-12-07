use std::collections::{HashMap, HashSet, LinkedList};
use std::time::Instant;
use std::hash::{Hash, Hasher, BuildHasherDefault};

#[derive(Default)]
struct GroupHash(u64);
impl Hasher for GroupHash {
    fn finish(&self)->u64 { self.0 }
    fn write(&mut self, bytes:&[u8]) {
        self.0=bytes.iter().fold(0u64,|v,b|v.wrapping_mul(256)+u64::from(*b));
    }
    fn write_u32(&mut self, value:u32) { self.0=u64::from(value); }
}
#[derive(PartialEq,Eq)]
struct GroupKey(i32);
impl Hash for GroupKey {
    fn hash<H:Hasher>(&self, state:&mut H) { state.write_u32(self.0 as u32/16); }
}

fn sample<const N: usize>(op: usize, seed: usize) {
    let key = |i: usize| ((i*40503+seed)&(N-1)) as i32;
    let mut a=[0i32;N];
    let mut v=Vec::new(); let mut l=LinkedList::new();
    let mut m=HashMap::new(); let mut s=HashSet::new();
    let text=[String::from("ab\0x"),String::from("ab\0y")];
    for i in 0..N {
        if op==4 {m.insert(key(i),0);}
        if op==5 {s.insert(key(i));}
        if matches!(op,8|9|14|15) {a[i]=key(i);}
    }
    let mut copy=[0i32;N];let mut real=seed as f64;
    let mut collisions=HashMap::<GroupKey,usize,BuildHasherDefault<GroupHash>>::default();
    if op==12 {collisions.reserve(N);}
    let mut sum:i64=0;
    let material = if op==16 {
        ["haystack.bin","hit.bin","miss.bin"].map(|file| std::fs::read_to_string(file).unwrap())
    } else { Default::default() };
    let start=Instant::now();
    match op {
        1=>{for i in 0..N {a[key(i) as usize]=i as i32;}
            for i in 0..N {sum+=a[key(i) as usize] as i64;}}
        2=>for i in 0..N {v.push(key(i));},
        3=>for i in 0..N {l.push_back(key(i));},
        4=>for i in 0..N {m.insert(key(i),i+1);},
        5=>for i in 0..N {sum+=(!s.contains(&(key(i)+N as i32))) as i64;},
        6=>for i in 0..N {sum+=text[(key(i)&1) as usize].find("\0x").map_or(0,|p|p+1) as i64;},
        7=>{sum=seed as i64;for _ in 0..N {sum=(sum*1664525+1013904223)%2147483647;}},
        8=>a.sort_unstable(),
        9|15=>copy=a,
        10=>for i in 0..N {l.push_front(key(i));},
        12=>for i in 0..N {collisions.insert(GroupKey(key(i)),i+1);},
        13=>for i in 0..N {real=(real+key(i) as f64)*0.5;},
        14=>{
            let mut owned=a.to_vec();
            let at=seed&(N-1);
            owned[at]=-1;
            for (i,v) in owned.iter().enumerate() {
                sum+=(*v==if i==at {-1} else {key(i)}) as i64;
            }
        }
        16=>for i in 0..N {
            let k=key(i) as usize;
            let offset=k&31;
            sum+=material[0][offset..].find(&material[1+(k&1)]).map_or(0,|at|offset+at+1) as i64;
        },
        _=>panic!("unknown operation")
    }
    let ns=start.elapsed().as_nanos();
    if op==14 {assert!((0..N).all(|i|a[i]==key(i)));}
    if op==2 {sum=v.iter().enumerate().filter(|(i,x)|**x==key(*i)).count() as i64;}
    if op==3 {sum=l.iter().enumerate().filter(|(i,x)|**x==key(*i)).count() as i64;}
    if op==4 {sum=(0..N).filter(|&i|m[&key(i)]==i+1).count() as i64;}
    if op==8 {sum=(0..N).filter(|&i|a[i]==i as i32).count() as i64;}
    if op==9 || op==15 {copy[0]=-1;for i in 0..N {sum+=(a[i]==key(i) && copy[i]==if i==0 {-1} else {key(i)}) as i64;}}
    if op==10 {sum=l.iter().enumerate().filter(|(i,x)|**x==key(N-1-i)).count() as i64;}
    if op==12 {for i in 0..N {sum+=(collisions[&GroupKey(key(i))]==i+1) as i64;}}
    if op==13 {sum=(real*1024.0) as i64;}
    println!("{} {} {}",ns,if op==1 {2*N} else {N},sum);
}
fn main() {
    let text=std::fs::read_to_string("case.input").unwrap();
    let a:Vec<usize>=text.split_whitespace().map(|s|s.parse().unwrap()).collect();
    for _ in 0..a[3] {
        match a[1] {1024=>sample::<1024>(a[0],a[2]),16384=>sample::<16384>(a[0],a[2]),_=>panic!("size")}
    }
}
