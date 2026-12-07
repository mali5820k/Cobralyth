/* Test-only oracle against the pinned MIT yyjson 0.12.0. */
#include "yyjson.h"
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
int main(int argc,char **argv){if(argc<2)return 2;FILE*f=fopen(argv[1],"rb");if(!f)return 2;uint64_t bits;while(fread(&bits,8,1,f)==1){double d;memcpy(&d,&bits,8);yyjson_mut_doc *doc=yyjson_mut_doc_new(NULL);yyjson_mut_doc_set_root(doc,yyjson_mut_real(doc,d));char*out=yyjson_mut_write(doc,argc>2?strtoul(argv[2],0,0):YYJSON_WRITE_ALLOW_INF_AND_NAN,NULL);if(!out)return 3;puts(out);free(out);yyjson_mut_doc_free(doc);}fclose(f);}
