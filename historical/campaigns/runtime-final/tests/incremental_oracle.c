#include "yyjson.h"
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char **argv){if(argc<4)return 2;FILE*f=fopen(argv[1],"rb");if(!f)return 2;fseek(f,0,SEEK_END);size_t n=ftell(f);rewind(f);char*b=calloc(n+YYJSON_PADDING_SIZE,1);fread(b,1,n,f);fclose(f);size_t chunk=strtoull(argv[2],0,10);unsigned flags=strtoul(argv[3],0,10);yyjson_incr_state*s=yyjson_incr_new(b,n,flags,0);if(!s){free(b);return 1;}yyjson_doc*d=0;yyjson_read_err err={0};size_t at=0;do{at+=chunk;if(at>n)at=n;d=yyjson_incr_read(s,at,&err);if(d||err.code!=YYJSON_READ_ERROR_MORE)break;}while(at<n);if(d){char*out=yyjson_write(d,YYJSON_WRITE_ALLOW_INF_AND_NAN,0);printf("%zu\n%s\n",at,out);free(out);yyjson_doc_free(d);}yyjson_incr_free(s);free(b);return d?0:1;}
