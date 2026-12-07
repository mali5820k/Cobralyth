; Emitted by the staged Clyth counted-search candidate, before StringZilla adaptation.
define internal i1 @text.equal.bytes(ptr %a,ptr %b,i64 %len) {
  %large = icmp ugt i64 %len,32
  br i1 %large,label %many,label %medium
medium:
  %pair = icmp ugt i64 %len,16
  br i1 %pair,label %words16,label %small
small:
  %wide = icmp uge i64 %len,8
  br i1 %wide,label %words8,label %small4
small4:
  %word = icmp uge i64 %len,4
  br i1 %word,label %words4,label %small2
small2:
  %half = icmp uge i64 %len,2
  br i1 %half,label %words2,label %small1
small1:
  %empty = icmp eq i64 %len,0
  br i1 %empty,label %zero,label %byte
zero:
  ret i1 true
byte:
  %x = load i8,ptr %a
  %y = load i8,ptr %b
  %ok = icmp eq i8 %x,%y
  ret i1 %ok
words16:
  %tail16 = sub i64 %len,16
  %atail16 = getelementptr i8,ptr %a,i64 %tail16
  %a0w16 = load i128,ptr %a,align 1
  %a1w16 = load i128,ptr %atail16,align 1
  %btail16 = getelementptr i8,ptr %b,i64 %tail16
  %b0w16 = load i128,ptr %b,align 1
  %b1w16 = load i128,ptr %btail16,align 1
  %eq0w16 = icmp eq i128 %a0w16,%b0w16
  %eq1w16 = icmp eq i128 %a1w16,%b1w16
  %both16 = and i1 %eq0w16,%eq1w16
  ret i1 %both16
words8:
  %tail8 = sub i64 %len,8
  %atail8 = getelementptr i8,ptr %a,i64 %tail8
  %a0w8 = load i64,ptr %a,align 1
  %a1w8 = load i64,ptr %atail8,align 1
  %btail8 = getelementptr i8,ptr %b,i64 %tail8
  %b0w8 = load i64,ptr %b,align 1
  %b1w8 = load i64,ptr %btail8,align 1
  %eq0w8 = icmp eq i64 %a0w8,%b0w8
  %eq1w8 = icmp eq i64 %a1w8,%b1w8
  %both8 = and i1 %eq0w8,%eq1w8
  ret i1 %both8
words4:
  %tail4 = sub i64 %len,4
  %atail4 = getelementptr i8,ptr %a,i64 %tail4
  %a0w4 = load i32,ptr %a,align 1
  %a1w4 = load i32,ptr %atail4,align 1
  %btail4 = getelementptr i8,ptr %b,i64 %tail4
  %b0w4 = load i32,ptr %b,align 1
  %b1w4 = load i32,ptr %btail4,align 1
  %eq0w4 = icmp eq i32 %a0w4,%b0w4
  %eq1w4 = icmp eq i32 %a1w4,%b1w4
  %both4 = and i1 %eq0w4,%eq1w4
  ret i1 %both4
words2:
  %tail2 = sub i64 %len,2
  %atail2 = getelementptr i8,ptr %a,i64 %tail2
  %a0w2 = load i16,ptr %a,align 1
  %a1w2 = load i16,ptr %atail2,align 1
  %btail2 = getelementptr i8,ptr %b,i64 %tail2
  %b0w2 = load i16,ptr %b,align 1
  %b1w2 = load i16,ptr %btail2,align 1
  %eq0w2 = icmp eq i16 %a0w2,%b0w2
  %eq1w2 = icmp eq i16 %a1w2,%b1w2
  %both2 = and i1 %eq0w2,%eq1w2
  ret i1 %both2
many:
  %cmp = call i32 @memcmp(ptr %a,ptr %b,i64 %len)
  %equal = icmp eq i32 %cmp,0
  ret i1 %equal
}
define internal i64 @text.find.window(ptr %text,ptr %needle,i64 %start) alwaysinline {
entry:
  %n = call i64 @text.length(ptr %text)
  %m = call i64 @text.length(ptr %needle)
  %limit = sub nsw i64 %n,%m
  %after = icmp sgt i64 %start,%limit
  %negative = icmp slt i64 %start,0
  %invalid = or i1 %after,%negative
  br i1 %invalid,label %miss,label %valid
valid:
  %empty = icmp eq i64 %m,0
  br i1 %empty,label %emptyhit,label %prepare
emptyhit:
  ret i64 %start
prepare:
  %hay = call ptr @text.bytes(ptr %text)
  %pattern = call ptr @text.bytes(ptr %needle)
  %delta = sub nsw i64 %limit,%start
  %small = icmp ult i64 %delta,31
  br i1 %small,label %tail,label %vectors
tail:
  %index = phi i64 [%start,%prepare],[%next,%advance]
  %p = getelementptr i8,ptr %hay,i64 %index
  %same = call i1 @text.equal.bytes(ptr %p,ptr %pattern,i64 %m)
  br i1 %same,label %shortfound,label %advance
shortfound:
  ret i64 %index
advance:
  %next = add nuw i64 %index,1
  %end = icmp eq i64 %index,%limit
  br i1 %end,label %miss,label %tail
vectors:
  %first = load i8,ptr %pattern,align 1
  %lastoff = sub nuw i64 %m,1
  %lastp = getelementptr i8,ptr %pattern,i64 %lastoff
  %last = load i8,ptr %lastp,align 1
  %f = insertelement <32 x i8> poison,i8 %first,i32 0
  %l = insertelement <32 x i8> poison,i8 %last,i32 0
  %fs = shufflevector <32 x i8> %f,<32 x i8> poison,<32 x i32> zeroinitializer
  %ls = shufflevector <32 x i8> %l,<32 x i8> poison,<32 x i32> zeroinitializer
  %lastgroup = sub nuw i64 %limit,31
  %complete = icmp ule i64 %m,2
  br label %group
group:
  %pos = phi i64 [%start,%vectors],[%following,%step]
  %overlap = icmp ugt i64 %pos,%lastgroup
  %base = select i1 %overlap,i64 %lastgroup,i64 %pos
  %skip = sub nuw i64 %pos,%base
  %skip32 = trunc i64 %skip to i32
  %fresh = shl i32 -1,%skip32
  %a = getelementptr i8,ptr %hay,i64 %base
  %av = load <32 x i8>,ptr %a,align 1
  %fa = icmp eq <32 x i8> %av,%fs
  %matches = bitcast <32 x i1> %fa to i32
  %absent = icmp eq i32 %matches,0
  br i1 %absent,label %step,label %endpoints
endpoints:
  %b = getelementptr i8,ptr %a,i64 %lastoff
  %bv = load <32 x i8>,ptr %b,align 1
  %lb = icmp eq <32 x i8> %bv,%ls
  %both = and <32 x i1> %fa,%lb
  %bits = bitcast <32 x i1> %both to i32
  %mask = and i32 %bits,%fresh
  br label %test
test:
  %pending = phi i32 [%mask,%endpoints],[%left,%reject]
  %none = icmp eq i32 %pending,0
  br i1 %none,label %step,label %candidate
candidate:
  %lane = call i32 @llvm.cttz.i32(i32 %pending,i1 true)
  %offset = zext i32 %lane to i64
  %hit = add nuw i64 %base,%offset
  br i1 %complete,label %found,label %verify
verify:
  %at = getelementptr i8,ptr %hay,i64 %hit
  %equal = call i1 @text.equal.bytes(ptr %at,ptr %pattern,i64 %m)
  br i1 %equal,label %found,label %reject
reject:
  %prev = sub i32 %pending,1
  %left = and i32 %pending,%prev
  br label %test
found:
  ret i64 %hit
step:
  %done = icmp eq i64 %base,%lastgroup
  %following = add nuw i64 %base,32
  br i1 %done,label %miss,label %group
miss:
  ret i64 -1
}
