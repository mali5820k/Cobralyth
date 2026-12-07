// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Independent diagnostic adapter. Rust sorts private indices with its original
// library kernels. Publication moves only handles after checking the bijection.
#[no_mangle]
pub unsafe extern "C" fn handle_sort(p:*mut *const u8,n:usize,kind:u32,mode:u32) {
    let handles=slice::from_raw_parts_mut(p,n);
    let mut order: Vec<u32>=(0..n as u32).collect();
    if kind==1 {
        dispatch(&mut order,mode,|a,b| {
            let x=&*handles[*a as usize].cast::<Row>();
            let y=&*handles[*b as usize].cast::<Row>();
            x.key.cmp(&y.key)
        });
    } else {
        dispatch(&mut order,mode,|a,b| {
            let x=&*handles[*a as usize].cast::<Text>();
            let y=&*handles[*b as usize].cast::<Text>();
            slice::from_raw_parts(x.bytes,x.len as usize).cmp(slice::from_raw_parts(y.bytes,y.len as usize))
        });
    }
    let mut stage=Vec::with_capacity(n);
    let mut seen=vec![0u8;n];
    for index in order {
        let i=index as usize;
        assert_eq!(seen[i],0);seen[i]=1;stage.push(handles[i]);
    }
    handles.copy_from_slice(&stage);
}
