#include "yyjson.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <inttypes.h>
int main(int argc,char**argv){if(argc<2)return 2;FILE*f=fopen(argv[1],"rb");if(!f)return 2;char *line=NULL;size_t cap=0;ssize_t len;while((len=getline(&line,&cap,f))>=0){if(len&&line[len-1]=='\n')line[--len]=0;if(!len)continue;yyjson_doc*d=yyjson_read(line,len,0);if(!d){puts("error");continue;}yyjson_val*v=yyjson_doc_get_root(d);char*s=yyjson_write(d,YYJSON_WRITE_ALLOW_INF_AND_NAN,NULL);printf("%u:%"PRIu64":%s\n",(unsigned)(v->tag&255),v->uni.u64,s);free(s);yyjson_doc_free(d);}free(line);fclose(f);}
