; SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
; SPDX-License-Identifier: MIT AND Apache-2.0
; SPDX-FileCopyrightText: Ash Vardanian and StringZilla contributors. See the original CITATION.cff, DOI 10.5281/zenodo.21472333.
; Provenance (stringzilla): 32-byte equality and bounded byte scan from compare/haswell.h and find/haswell.h, rewritten in portable LLVM with overlapping terminal window; no raw intrinsics copied
; See ExternalLicenses.json for revisions, original notices and license texts.
; Adapted from Ash Vardanian's StringZilla v5.3.2 (Apache-2.0),
; compare/haswell.h sz_equal_haswell and find/haswell.h sz_find_byte_haswell.
; Clyth uses LLVM vectors, explicitly bounded overlapping terminal windows,
; and a musl short-input path. No architecture-specific instructions or ABI.
define internal i1 @bytes.equal.long(ptr %a,ptr %b,i64 %len) {
  %last = sub nuw i64 %len,32
  br label %loop
loop:
  %i = phi i64 [0,%0],[%next,%advance]
  %ap = getelementptr i8,ptr %a,i64 %i
  %bp = getelementptr i8,ptr %b,i64 %i
  %x = load <32 x i8>,ptr %ap,align 1
  %y = load <32 x i8>,ptr %bp,align 1
  %cmp = icmp eq <32 x i8> %x,%y
  %bits = bitcast <32 x i1> %cmp to i32
  %all = icmp eq i32 %bits,-1
  br i1 %all,label %matched,label %no
matched:
  %done = icmp eq i64 %i,%last
  br i1 %done,label %yes,label %advance
advance:
  %inc = add nuw i64 %i,32
  %past = icmp ugt i64 %inc,%last
  %next = select i1 %past,i64 %last,i64 %inc
  br label %loop
no:
  ret i1 false
yes:
  ret i1 true
}
define internal ptr @bytes.first(ptr %a,i32 %byte,i64 %len) {
  %short = icmp ult i64 %len,32
  br i1 %short,label %scalar,label %prepare
scalar:
  %p = call ptr @memchr(ptr %a,i32 %byte,i64 %len)
  ret ptr %p
prepare:
  %c = trunc i32 %byte to i8
  %one = insertelement <32 x i8> poison,i8 %c,i32 0
  %splat = shufflevector <32 x i8> %one,<32 x i8> poison,<32 x i32> zeroinitializer
  %last = sub nuw i64 %len,32
  br label %group
group:
  %i = phi i64 [0,%prepare],[%next,%advance]
  %at = getelementptr i8,ptr %a,i64 %i
  %v = load <32 x i8>,ptr %at,align 1
  %eq = icmp eq <32 x i8> %v,%splat
  %bits = bitcast <32 x i1> %eq to i32
  %hit = icmp ne i32 %bits,0
  br i1 %hit,label %found,label %empty
found:
  %lane = call i32 @llvm.cttz.i32(i32 %bits,i1 true)
  %offset = zext i32 %lane to i64
  %result = getelementptr i8,ptr %at,i64 %offset
  ret ptr %result
empty:
  %done = icmp eq i64 %i,%last
  br i1 %done,label %absent,label %advance
advance:
  %inc = add nuw i64 %i,32
  %past = icmp ugt i64 %inc,%last
  %next = select i1 %past,i64 %last,i64 %inc
  br label %group
absent:
  ret ptr null
}
