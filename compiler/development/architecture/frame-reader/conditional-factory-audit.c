// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include <stdlib.h>
#include <string.h>

// Test instrumentation only. Record real descriptor allocations, their
// destructor tags and their free order. A failed result slot has no value.
static void *live[3];
static int acquired, released, dropped, runs, failing, entered;
static const int success[] = {0,16,17};
#ifdef COMPILED_PROVIDER
// Its private temporary drops in the separately compiled provider.
// Observe both committed descriptors and all three slots in the caller.
static const int failure[] = {0,16,-1};
#else
static const int failure[] = {0,17,16};
#endif

void begin_case(int yes, int fail) {
    if (entered || runs>=3 || yes!=(runs!=1) || fail!=(runs==2)) abort();
    entered=1; failing=fail; acquired=released=dropped=0;
}
void note_alloc(void *p) {
    if (!entered || acquired==3 || !p) abort();
    live[acquired++]=p;
}
void note_drop(void *p) {
    int tag;
    memcpy(&tag,p,sizeof tag);
    if (!entered || dropped==3 || tag!=(failing?failure:success)[dropped++]) abort();
}
void observed_free(void *p) {
    if (entered && p) {
        int i=0;
        while (i<acquired && live[i]!=p) ++i;
        if (i<acquired) {
            int expected=failing && released ? 3-released : released;
            if (i!=expected) abort();
            live[i]=NULL; ++released;
        }
    }
    free(p);
}
void end_case(void) {
    int expected=runs==1?1:3;
    int drops=expected;
#ifdef COMPILED_PROVIDER
    if (failing) --drops;
#endif
    if (!entered || acquired!=expected || released!=expected || dropped!=drops) abort();
    ++runs; entered=0;
}
void check_cases(void) { if (runs!=3 || entered) abort(); }
