// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include "yyjson.h"
#include <stdio.h>
#include <stdlib.h>
static void set(yyjson_mut_doc*d,yyjson_mut_val*o,const char*k,yyjson_mut_val*v){yyjson_mut_val*key=yyjson_mut_strcpy(d,k);if(!yyjson_mut_obj_replace(o,key,v))yyjson_mut_obj_add(o,key,v);}
int main(int argc,char**argv){if(argc!=2)return 2;FILE*f=fopen(argv[1],"rb");if(!f)return 2;fseek(f,0,SEEK_END);long n=ftell(f);rewind(f);char*b=malloc(n+1);if(fread(b,1,n,f)!=(size_t)n)return 2;fclose(f);b[n]=0;yyjson_doc*rd=yyjson_read(b,n,YYJSON_READ_NUMBER_AS_RAW);if(!rd||!yyjson_is_obj(yyjson_doc_get_root(rd)))return 1;yyjson_mut_doc*d=yyjson_doc_mut_copy(rd,0);yyjson_mut_val*root=yyjson_mut_doc_get_root(d);for(int i=0;i<100;i++){char k[32],v[32];snprintf(k,sizeof k,"k%d",i%20);snprintf(v,sizeof v,"%d",i);set(d,root,k,yyjson_mut_rawcpy(d,v));}yyjson_mut_val*arr=yyjson_mut_arr(d);for(int i=0;i<32;i++){char v[32];snprintf(v,sizeof v,"%d",i);yyjson_mut_arr_append(arr,yyjson_mut_rawcpy(d,v));}set(d,root,"items",arr);yyjson_mut_arr_replace(arr,0,yyjson_mut_rawcpy(d,"99"));yyjson_mut_arr_replace(arr,31,yyjson_mut_strcpy(d,"last"));yyjson_mut_val*copy=yyjson_mut_val_mut_copy(d,root);set(d,root,"copy",copy);char*out=yyjson_mut_write(d,0,0);if(!out)return 2;puts(out);free(out);yyjson_mut_doc_free(d);yyjson_doc_free(rd);free(b);return 0;}
