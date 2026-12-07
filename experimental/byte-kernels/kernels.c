// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (stringzilla): Calls original serial and AVX2 CPU algorithms for search, comparison, copy and fill
// See ExternalLicenses.json for revisions, original notices and license texts.
// Original benchmark adapters. StringZilla code is compiled from its pinned
// Apache-2.0 headers. Release builds of Clyth do not link these test controls.
#define _GNU_SOURCE
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#if defined(SERIAL) || defined(AVX2)
#include "stringzilla/find.h"
#include "stringzilla/compare.h"
#include "stringzilla/memory.h"
#ifdef AVX2
#define SZ_FN(f) sz_##f##_haswell
#else
#define SZ_FN(f) sz_##f##_serial
#endif
#endif
#ifdef KITE
extern intptr_t kite_find(const void *, size_t, const void *, size_t);
extern const void *kite_byte(const void *,int,size_t);
#ifdef PICKED
extern void kite_fill(void*,unsigned char,size_t);
#endif
extern _Bool kite_equal(const void *,const void *,size_t);
#endif

long operation(int op,char *a,char *b,size_t n,size_t m,unsigned char val) {
    const char *p;
    switch (op) {
#ifdef SZ_FN
    case 0: p=SZ_FN(find_byte)(a,n,(const char*)&val); break;
    case 1: p=SZ_FN(find)(a,n,b,m); break;
    case 2: return SZ_FN(equal)(a,b,n);
    case 3: return SZ_FN(order)(a,n,b,n);
    case 4: SZ_FN(copy)(b,a,n); return 0;
    case 5: SZ_FN(fill)(a,n,val); return 0;
#else
#ifdef KITE
    case 0: p=kite_byte(a,val,n);break;
    case 1: return kite_find(a,n,b,m);
    case 2: return kite_equal(a,b,n);
#else
    case 0: p=memchr(a,val,n);break;
    case 1: p=memmem(a,n,b,m);break;
    case 2: return !memcmp(a,b,n);
#endif
    case 3: { int order=memcmp(a,b,n);return (order>0)-(order<0); }
    case 4: memcpy(b,a,n);return 0;
    #ifdef PICKED
    case 5: kite_fill(a,val,n);return 0;
#else
    case 5: memset(a,val,n);return 0;
#endif
#endif
    default: return -999;
    }
    return p?p-a:-1;
}
