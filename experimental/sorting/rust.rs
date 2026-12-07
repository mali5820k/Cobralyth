// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (sort-glidesort): Unmodified upstream Rust crate as a stable control
// Provenance (sort-rust-core): Installed slice sort_by and sort_unstable_by controls, default build
// See ExternalLicenses.json for revisions, original notices and license texts.
// Original benchmark adapters. The pinned external crate and installed standard
// library supply the algorithms. See PROVENANCE.md for their notices.
use std::{cmp::Ordering, slice};
#[repr(C)]
pub struct Row { key: i32, id: u32, payload: [u64; 2] }
#[repr(C)]
pub struct Text { bytes: *const u8, len: u32, id: u32 }

fn dispatch<T, F: FnMut(&T,&T)->Ordering>(a: &mut [T], mode: u32, cmp: F) {
    match mode {
        0 => glidesort::sort_by(a, cmp),
        1 => a.sort_by(cmp),
        2 => a.sort_unstable_by(cmp),
        _ => unreachable!()
    }
}
#[no_mangle]
pub unsafe extern "C" fn rust_sort(p:*mut u8, n:usize, kind:u32, mode:u32) {
    match kind {
        0 => dispatch(slice::from_raw_parts_mut(p.cast::<i32>(),n),mode,i32::cmp),
        1 => dispatch(slice::from_raw_parts_mut(p.cast::<Row>(),n),mode,|a,b| a.key.cmp(&b.key)),
        2 => dispatch(slice::from_raw_parts_mut(p.cast::<Text>(),n),mode,|a,b| {
            slice::from_raw_parts(a.bytes,a.len as usize).cmp(slice::from_raw_parts(b.bytes,b.len as usize))
        }),
        _ => unreachable!()
    }
}
