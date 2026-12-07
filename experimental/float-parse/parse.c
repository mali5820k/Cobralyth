// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (ffc-h): Exercises upstream from_chars APIs and musl strtof/strtod; no translation into Kite or the Clyth library
// See ExternalLicenses.json for revisions, original notices and license texts.
// Original Clyth qualification harness. The separately included ffc.h is the
// fast_float C port by Koleman Nix, after Daniel Lemire and João Paulo Magalhaes.
// Upstream source, full notices and license alternatives: third-party/experimental/ffc.
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fenv.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#define FFC_IMPL
#include "ffc.h"

struct token { char *text; size_t len; };

static uint64_t bits64(double d) {
    uint64_t bits; memcpy(&bits, &d, sizeof bits); return bits;
}
static uint32_t bits32(float f) {
    uint32_t bits; memcpy(&bits, &f, sizeof bits); return bits;
}
static int report(const struct token *t) {
    char *end = NULL;
    float f = -123.0f;
    double d = -123.0;
    ffc_result r = ffc_from_chars_float(t->text, t->text+t->len, &f);
    printf("%08" PRIx32 " %td %u ", bits32(f), r.ptr-t->text, r.outcome);
    r = ffc_from_chars_double(t->text, t->text+t->len, &d);
    printf("%016" PRIx64 " %td %u ", bits64(d), r.ptr-t->text, r.outcome);
    errno=0; f=strtof(t->text,&end); int err=errno;
    printf("%08" PRIx32 " %td %d ",bits32(f),end-t->text,err);
    errno=0; d=strtod(t->text,&end); err=errno;
    printf("%016" PRIx64 " %td %d\n",bits64(d),end-t->text,err);
    return 0;
}
static uint64_t timer(void) {
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t)!=0) abort();
    return UINT64_C(1000000000)*(uint64_t)t.tv_sec+(uint64_t)t.tv_nsec;
}
static uint64_t scan(struct token *ts,size_t n, int lane) {
    uint64_t sum=0;
    for(size_t i=0;i<n;i++){
        struct token *t=&ts[i];
        char *end;
        uint64_t bits;
        if(lane==0) {
            float f; ffc_result r=ffc_from_chars_float(t->text,t->text+t->len,&f);
            if(r.outcome!=FFC_OUTCOME_OK || r.ptr!=t->text+t->len) abort();
            bits=bits32(f);
        } else if(lane==1) {
            float f=strtof(t->text,&end);
            if(end!=t->text+t->len) abort();
            bits=bits32(f);
        } else if(lane==2) {
            double d; ffc_result r=ffc_from_chars_double(t->text,t->text+t->len,&d);
            if(r.outcome!=FFC_OUTCOME_OK || r.ptr!=t->text+t->len) abort();
            bits=bits64(d);
        } else {
            double d=strtod(t->text,&end);
            if(end!=t->text+t->len) abort();
            bits=bits64(d);
        }
        sum+=bits^(bits>>23);
    }
    return sum;
}
int main(int argc,char **argv) {
    if(argc!=4) return 2;
    FILE *in=fopen(argv[2],"rb");
    if(!in) return 2;
    struct token *ts=NULL; size_t n=0,cap=0;
    for(;;){
        int lo=fgetc(in);
        if(lo==EOF) break;
        int hi=fgetc(in); if(hi==EOF) return 2;
        size_t len=(size_t)lo+256*(size_t)hi;
        if(n==cap){cap=cap?cap*2:16; struct token *newts=realloc(ts,cap*sizeof(*ts));if(!newts) return 2; ts=newts;}
        char *s=malloc(len+1); if(!s || fread(s,1,len,in)!=len) return 2;
        s[len]=0; ts[n++]=(struct token){s,len};
    }
    if(ferror(in)||fclose(in)||!n) return 2;
    if(strcmp(argv[1],"probe")==0) {
        int modes[]={FE_TONEAREST,FE_UPWARD,FE_DOWNWARD,FE_TOWARDZERO};
        int mode=atoi(argv[3]); if(mode<0||mode>3||fesetround(modes[mode]))return 2;
        for(size_t i=0;i<n;i++)report(ts+i);
    } else {
        int lane=atoi(argv[1]), reps=atoi(argv[3]);
        if(lane<0||lane>3||reps<1)return 2;
        for(int j=0;j<reps;j++){
            uint64_t start=timer(), sum=scan(ts,n,lane);
            uint64_t elapsed=timer()-start;
            printf("%" PRIu64 " %" PRIu64 "\n",elapsed,sum);
        }
    }
    for(size_t i=0;i<n;i++) free(ts[i].text);
    free(ts); return 0;
}
