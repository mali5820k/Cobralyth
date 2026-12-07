// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Development checked-result ABI. Only the exceptional edge moves a packet.
// An aligned counted string is immortal; a tagged counted string owns its bytes.
static const char reported_diagnostic[]="compiler diagnostic";
static _Thread_local ClythException pending_exception;
#define NATIVE_ID "Exception.RuntimeException.NativeFailure"
static const struct { int32_t size; char bytes[sizeof(NATIVE_ID)]; } runtime_identity =
    {sizeof(NATIVE_ID)-1, NATIVE_ID};

static void discard_exception(ClythException value) {
    if (value.message & 1) free((void *)(value.message - 1));
}
void clyth_exception_raise(const Text *identity, uintptr_t message) {
    ClythException value = {identity, message, NULL};
    if (failed) { discard_exception(value); return; }
    pending_exception = value;
    failed = 1;
}
// Running out of memory must still allow a catch to read the original
// counted message. All allocation errors from the native adapters have an
// immortal counted representation, including repeated allocator failure.
static uintptr_t allocation_message(const char *message) {
#define STATIC_REASON(s) do { \
    static const struct { int32_t size; unsigned char bytes[sizeof(s)]; } text={sizeof(s)-1,s}; \
    if (strcmp(message,s)==0) return (uintptr_t)&text; \
} while (0)
    STATIC_REASON("native resource acquisition failed");
    STATIC_REASON("source allocation failed");
    STATIC_REASON("vector allocation failed");
    STATIC_REASON("vector copy allocation failed");
    STATIC_REASON("directory allocation failed");
    STATIC_REASON("path allocation failed");
    STATIC_REASON("parallel map allocation failed");
    STATIC_REASON("file buffer allocation failed");
    STATIC_REASON("thread allocation failed");
    STATIC_REASON("exception message allocation failed");
#undef STATIC_REASON
    return 0;
}
static void native_exception(const char *message) {
    if (failed) return;
    pending_exception = (ClythException){(const Text *)&runtime_identity, allocation_message(message), message};
    failed = 1;
}
void clyth_exception_save(ClythException *out) {
    *out = pending_exception;
    pending_exception = (ClythException){0};
    failed = 0;
}
void clyth_exception_restore(ClythException *from) {
    if (!from->identity) return;
    discard_exception(pending_exception);
    pending_exception = *from;
    *from = (ClythException){0};
    failed = 1;
}
// A second failure from an implicit join must not replace the exception
// which caused the parent to unwind.
void clyth_exception_deliver(ClythException *from) {
    if (failed) {
        discard_exception(*from);
        *from=(ClythException){0};
    } else {
        clyth_exception_restore(from);
    }
}
int32_t clyth_exception_matches(const Text *group, int32_t universal) {
    const Text *id = pending_exception.identity;
    if (!id) return 0;
    if (universal) return 1;
    return id->size >= group->size && !memcmp(id->bytes,group->bytes,group->size)
        && (id->size == group->size || id->bytes[group->size] == '.');
}
const Text *clyth_exception_identity(void) { return pending_exception.identity; }
void *clyth_exception_take_message(void) {
    ClythException value;
    clyth_exception_save(&value);
    if (value.message) return (void *)value.message;
    size_t n = strlen(value.native);
    Text *copy = malloc(sizeof(Text) + n);
    if (!copy) { native_exception("exception message allocation failed"); return NULL; }
    copy->size = (int32_t)n;
    memcpy(copy->bytes,value.native,n);
    return (void *)((uintptr_t)copy | 1);
}
static void report_exception(void) {
    if (pending_exception.native == reported_diagnostic) return;
    if (pending_exception.native) fprintf(stderr,"%s\n",pending_exception.native);
    else if (pending_exception.identity) {
        const Text *text = (const Text *)(pending_exception.message & ~(uintptr_t)1);
        fwrite(text->bytes,1,(size_t)text->size,stderr);
        fputc('\n',stderr);
    }
    discard_exception(pending_exception);
    pending_exception = (ClythException){0};
}
