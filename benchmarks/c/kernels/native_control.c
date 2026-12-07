#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <rapidhash.h>
static int64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (int64_t)t.tv_sec*1000000000+t.tv_nsec;}
int main(int argc,char**argv){if(argc<4)return 2;int64_t n=atoll(argv[3]);if(n<1)return 2;
 if(!strcmp(argv[2],"check")){if(!strcmp(argv[1],"hashing")){int64_t v=42;printf("{\"hash42\":%llu}\n",(unsigned long long)rapidhash_withSeed(&v,8,0));}else{int64_t s=27;for(int i=0;i<10;i++)s=(s*1664525+1013904223)%2147483647;printf("{\"state\":%lld}\n",(long long)s);}return 0;}
 uint64_t total=0;int64_t start=now();if(!strcmp(argv[1],"primitives")){int64_t s=n+17;for(int64_t i=0;i<n;i++)s=(s*1664525+1013904223)%2147483647;total=(uint64_t)s;}else if(!strcmp(argv[1],"strings")){const char*needles[2]={"beta","absent"};const char*haystack="alpha beta gamma delta";for(int64_t i=0;i<n;i++){const char*p=strstr(haystack,needles[i%2]);total+=(uint64_t)(p?p-haystack:-1);}}else{for(int64_t i=0;i<n;i++)total+=rapidhash_withSeed(&i,8,0);}int64_t elapsed=now()-start;printf("{\"elapsed_ns\":%lld,\"operations\":%lld,\"bytes\":0,\"checksum\":%lld}\n",(long long)elapsed,(long long)n,(long long)total);return 0;}
