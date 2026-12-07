#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
int64_t clyth_yyjson_traverse(int64_t);int64_t clyth_yyjson_parse(const char*,int64_t);int64_t clyth_yyjson_write(int64_t);const char*clyth_yyjson_text(int64_t);int32_t clyth_yyjson_kind(int64_t);void clyth_yyjson_free(int64_t);
static int64_t now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (int64_t)t.tv_sec*1000000000+t.tv_nsec;}
int main(int argc,char**argv){if(argc<4)return 2;FILE*f=fopen(argv[3],"rb");if(!f)return 2;fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);char*s=malloc((size_t)n+1);if(!s||fread(s,1,n,f)!=(size_t)n)return 3;s[n]=0;fclose(f);int64_t count=atoll(argv[2]);if(count<1)return 3;
 if(!strcmp(argv[1],"check")){int64_t d=clyth_yyjson_parse(s,n);if(!d||clyth_yyjson_write(d)<0)return 4;puts(clyth_yyjson_text(d));clyth_yyjson_free(d);free(s);return 0;}
 int parse=!strcmp(argv[1],"parse");int64_t d=0,sum=0;if(!parse){d=clyth_yyjson_parse(s,n);if(!d)return 4;}int64_t start=now();for(int64_t i=0;i<count;i++){if(parse){d=clyth_yyjson_parse(s,n);if(!d)return 4;sum+=clyth_yyjson_kind(d);clyth_yyjson_free(d);}else if(!strcmp(argv[1],"traverse")){sum+=clyth_yyjson_traverse(d);}else{int64_t size=clyth_yyjson_write(d);if(size<0)return 5;sum+=size;}}int64_t elapsed=now()-start;if(!parse)clyth_yyjson_free(d);printf("{\"elapsed_ns\":%lld,\"operations\":%lld,\"bytes\":%lld,\"checksum\":%lld}\n",(long long)elapsed,(long long)count,(long long)(n*count),(long long)sum);free(s);return 0;}
