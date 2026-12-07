#include "yyjson.h"
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char**argv){if(argc<2)return 2;FILE*f=fopen(argv[1],"rb");fseek(f,0,SEEK_END);size_t n=ftell(f);rewind(f);char*s=malloc(n+1);fread(s,1,n,f);fclose(f);for(long i=-1;i<=(long)n+1;i++){size_t l=0,c=0,ch=0;int ok=yyjson_locate_pos(s,n,(size_t)i,&l,&c,&ch);printf("%d %zu %zu %zu\n",ok,l,c,ch);}free(s);return 0;}
