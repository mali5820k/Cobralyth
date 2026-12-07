// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// SPDX-FileCopyrightText: Copyright (c) 2022 Martin Leitner-Ankerl <martin.ankerl@gmail.com>
// Provenance (tables-unordered-dense): same integer hash as scalar.clyth for hashbrown matched control
// Provenance (tables-wyhash-lineage): same scalar mixer for the matched SwissTable control
// Provenance (tables-hashbrown): hashbrown 0.17.2 HashMap and HashSet, standard global allocator plus matched custom BuildHasher; no structural Clyth port
// See ExternalLicenses.json for revisions, original notices and license texts.
// Rust standard RandomState with SwissTable, including out-of-the-box hashing.
use std::{fs,time::Instant};
#[cfg(not(fold_control))]
use std::collections::{HashMap,HashSet};
#[cfg(fold_control)]
use hashbrown::{HashMap,HashSet};
#[cfg(fold_control)]
#[derive(Default)]
struct Fold(u64);
#[cfg(fold_control)]
impl std::hash::Hasher for Fold {
    // Adapted from unordered_dense v4.8.1 (MIT). See ANKERL-LICENSE.txt.
    fn write_i32(&mut self, value:i32) {
        let product=(value as i64 as u64 as u128)*11400714819323198485u128;
        self.0=(product as u64)^((product>>64) as u64);
    }
    fn finish(&self)->u64 { self.0 }
    fn write(&mut self, _: &[u8]) { panic!("control accepts only i32 keys"); }
}

fn main() {
    let input=fs::read("keys.bin").unwrap();
    assert!(!input.is_empty() && input.len()%8==0);
    let keys:Vec<i32>=input.chunks_exact(4).map(|p|i32::from_le_bytes(p.try_into().unwrap())).collect();
    let n=keys.len()/2; let mut phases=Vec::new();
    macro_rules! timed { ($body:block)=>{{let start=Instant::now();$body;phases.push(start.elapsed().as_nanos());}} }
    #[cfg(not(fold_control))] let mut map=HashMap::new();
    #[cfg(fold_control)] let mut map=HashMap::with_hasher(std::hash::BuildHasherDefault::<Fold>::default());
    timed!({for (i,&k) in keys[..n].iter().enumerate(){map.insert(k,i as i32);}});
    timed!({for (i,&k) in keys[..n].iter().enumerate(){map.insert(k,(i+1) as i32);}});
    let mut sum=0i64;
    timed!({for k in &keys[..n]{sum+=map[k] as i64;}});
    let mut misses=0usize;
    timed!({for k in &keys[n..]{misses+=(!map.contains_key(k)) as usize;}});
    assert_eq!((map.len(),misses,sum),(n,n,(n*(n+1)/2) as i64));
    for (i,k) in keys[..n].iter().enumerate(){assert_eq!(map[k],(i+1) as i32);}
    let mut removed=0;
    timed!({for k in &keys[..n]{removed+=map.remove(k).is_some() as usize;}});
    assert!(map.is_empty() && removed==n);
    #[cfg(not(fold_control))] let mut set=HashSet::new();
    #[cfg(fold_control)] let mut set=HashSet::with_hasher(std::hash::BuildHasherDefault::<Fold>::default()); let mut added=0;let mut hits=0;let mut absent=0;let mut erased=0;
    timed!({for &k in &keys[..n]{added+=set.insert(k) as usize;}});
    timed!({for k in &keys[..n]{hits+=set.contains(k) as usize;}});
    timed!({for k in &keys[n..]{absent+=(!set.contains(k)) as usize;}});
    timed!({for k in &keys[..n]{erased+=set.remove(k) as usize;}});
    assert_eq!((set.len(),added,hits,absent,erased),(0,n,n,n,n));
    for ns in phases{println!("{ns} {n}");}
}
