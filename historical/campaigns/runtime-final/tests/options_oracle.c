#include "yyjson.h"
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char**argv){if(argc<4)return 3;FILE*f=fopen(argv[1],"rb");if(!f)return 3;fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);char*b=malloc(n+64);if(fread(b,1,n,f)!=(size_t)n)return 3;fclose(f);yyjson_read_err e;yyjson_doc*d=yyjson_read_opts(b,n,strtoul(argv[2],0,0),0,&e);if(!d){free(b);return 1;}size_t len;char*s=yyjson_write(d,strtoul(argv[3],0,0),&len);if(!s){yyjson_doc_free(d);free(b);return 2;}fwrite(s,1,len,stdout);putchar('\n');free(s);yyjson_doc_free(d);free(b);}
