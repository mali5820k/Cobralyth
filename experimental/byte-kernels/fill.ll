; SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
; SPDX-License-Identifier: MIT AND Apache-2.0
; SPDX-FileCopyrightText: Ash Vardanian and StringZilla contributors. See the original CITATION.cff, DOI 10.5281/zenodo.21472333.
; Provenance (stringzilla): Bounded fill, compare implementation and candidate test input.
; See ExternalLicenses.json for revisions, original notices and license texts.
; Adapted from StringZilla's aligned vector fill in memory/haswell.h.
; Clyth writes overlapping end blocks within the caller's exact span and
; leaves the small fixed-size path as a normal LLVM memset.
define internal void @bytes.fill(ptr %p,i8 %byte,i64 %len) {
  %small = icmp ult i64 %len,64
  br i1 %small,label %ordinary,label %big
ordinary:
  call void @llvm.memset.p0.i64(ptr %p,i8 %byte,i64 %len,i1 false)
  ret void
big:
  %u = insertelement <32 x i8> poison,i8 %byte,i32 0
  %splat = shufflevector <32 x i8> %u,<32 x i8> poison,<32 x i32> zeroinitializer
  store <32 x i8> %splat,ptr %p,align 1
  %addr = ptrtoint ptr %p to i64
  %misaligned = and i64 %addr,31
  %head = sub nuw i64 32,%misaligned
  %last = sub nuw i64 %len,32
  br label %group
group:
  %offset = phi i64 [%head,%big],[%next,%group]
  %at = getelementptr i8,ptr %p,i64 %offset
  store <32 x i8> %splat,ptr %at,align 32
  %next = add nuw i64 %offset,32
  %more = icmp ult i64 %next,%last
  br i1 %more,label %group,label %finish
finish:
  %end = getelementptr i8,ptr %p,i64 %last
  store <32 x i8> %splat,ptr %end,align 1
  ret void
}
