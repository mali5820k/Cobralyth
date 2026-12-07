// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
/* Public API differential oracle, upstream source pinned in ../upstream. */
#include "yyjson.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int argc,char **argv){
 if(argc!=2)return 2;FILE*f=fopen(argv[1],"rb");if(!f)return 2;
 fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);char*b=malloc(n+1);
 if(fread(b,1,n,f)!=(size_t)n)return 2;fclose(f);b[n]=0;
 yyjson_read_err e;yyjson_doc*d=yyjson_read_opts(b,n,YYJSON_READ_NUMBER_AS_RAW,NULL,&e);
 if(!d){printf("error %zu: %s\n",e.pos,e.msg);free(b);return 1;}
 size_t size;char*out=yyjson_write(d,0,&size);if(!out)return 2;
 fwrite(out,1,size,stdout);putchar('\n');free(out);yyjson_doc_free(d);free(b);return 0;
}
