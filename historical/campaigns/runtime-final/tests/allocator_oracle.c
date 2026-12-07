/* yyjson custom allocator ownership/failure oracle, pinned 0.12.0 API. */
#include "yyjson.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct {size_t live,allocated,freed,resized,calls,fail;} stats;
static void* alloc(void*c,size_t n){stats*s=c;if(++s->calls==s->fail)return 0;void*p=malloc(n);if(p){s->live++;s->allocated++;}return p;}
static void* resize(void*c,void*p,size_t old,size_t n){(void)old;stats*s=c;if(++s->calls==s->fail)return 0;void*q=realloc(p,n);if(q){s->resized++;if(!p){s->live++;s->allocated++;}}return q;}
static void release(void*c,void*p){stats*s=c;if(p){assert(s->live);s->live--;s->freed++;free(p);}}
int main(void){size_t rounds=0,total=0;for(size_t fail=0;fail<64;fail++){stats s={.fail=fail};yyjson_alc a={alloc,resize,release,&s};char input[]="{\"a\":[1,2,3],\"s\":\"hello\\u0000world\"}";yyjson_doc*d=yyjson_read_opts(input,strlen(input),0,&a,0);if(d){yyjson_mut_doc*m=yyjson_doc_mut_copy(d,&a);if(m){yyjson_mut_val*arr=yyjson_mut_obj_get(yyjson_mut_doc_get_root(m),"a");for(int i=0;i<100;i++){yyjson_mut_val*v=yyjson_mut_sint(m,i);if(!v||!yyjson_mut_arr_append(arr,v))break;}size_t n;char*out=yyjson_mut_write_opts(m,YYJSON_WRITE_PRETTY,&a,&n,0);if(out){yyjson_doc*check=yyjson_read(out,n,0);assert(check);yyjson_doc_free(check);release(&s,out);}yyjson_mut_doc_free(m);}yyjson_doc_free(d);}assert(s.live==0&&s.allocated==s.freed);total+=s.allocated;rounds++;}
 printf("{\"status\":\"PASS\",\"failure_schedules\":%zu,\"allocations\":%zu,\"outstanding\":0}\n",rounds,total);return 0;}
