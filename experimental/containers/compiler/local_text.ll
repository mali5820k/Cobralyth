; SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
; SPDX-License-Identifier: MIT
; Provenance (stc): The 22-byte threshold is drawn from STC cstr on LP64. The four-byte counted ABI header, lexical buffer, heap authority check and LLVM control flow were designed for Clyth. No upstream implementation text was translated into this LLVM helper.
; See ExternalLicenses.json for revisions, original notices and license texts.
; The short owner resides in caller storage; the cleanup slot owns only a heap result.
define internal ptr @text.local.copy(ptr %src,ptr %storage,ptr %owner,ptr %cap) {
entry:
  %len = call i64 @text.length(ptr %src)
  %short = icmp ule i64 %len,22
  br i1 %short,label %local,label %external
local:
  %from = call ptr @text.bytes(ptr %src)
  %data = getelementptr i32,ptr %storage,i32 1
  call void @llvm.memmove.p0.p0.i64(ptr %data,ptr %from,i64 %len,i1 false)
  %n = trunc i64 %len to i32
  store i32 %n,ptr %storage
  call void @text.reset(ptr %owner)
  store i64 22,ptr %cap
  %borrowed = getelementptr inbounds i8,ptr %storage,i64 1
  ret ptr %borrowed
external:
  %copy = call ptr @text.clone(ptr %src)
  %ok = icmp ne ptr %copy,null
  br i1 %ok,label %commit,label %error
commit:
  call void @text.reset(ptr %owner)
  store ptr %copy,ptr %owner
  store i64 0,ptr %cap
  ret ptr %copy
error:
  ret ptr null
}
define internal i1 @text.local.write(ptr %binding,ptr %owner,ptr %storage,i64 %at,i8 %ch) {
entry:
  %value = load ptr,ptr %binding
  %local = getelementptr inbounds i8,ptr %storage,i64 1
  %same = icmp eq ptr %value,%local
  br i1 %same,label %check,label %other
check:
  %n32 = load i32,ptr %storage
  %n = zext i32 %n32 to i64
  %ok = icmp ult i64 %at,%n
  br i1 %ok,label %write,label %other
write:
  %data = getelementptr i32,ptr %storage,i32 1
  %ptr = getelementptr i8,ptr %data,i64 %at
  store i8 %ch,ptr %ptr
  ret i1 true
other:
  %result = call i1 @text.write(ptr %binding,ptr %owner,i64 %at,i8 %ch)
  ret i1 %result
}
