#define _GNU_SOURCE 1
#include <sys/socket.h>
#include <pthread.h>
#include <unistd.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
int64_t clyth_web_send_parts(int32_t,const void*,int64_t,const void*,int64_t);
struct reader {int fd;size_t size;};
static void* readall(void* ptr){struct reader*r=ptr;char buf[173];size_t done=0;while(done<r->size){ssize_t n=read(r->fd,buf,sizeof buf);assert(n>0);for(ssize_t i=0;i<n;i++)assert(buf[i]==((done+(size_t)i)<5?'H':'B'));done+=(size_t)n;}assert(done==r->size);return 0;}
int main(void){int s[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,s));int small=1024;setsockopt(s[0],SOL_SOCKET,SO_SNDBUF,&small,sizeof small);size_t n=1048576;char*b=malloc(n);memset(b,'B',n);struct reader r={s[1],n+5};pthread_t t;assert(!pthread_create(&t,0,readall,&r));assert(clyth_web_send_parts(s[0],"HHHHH",5,b,(int64_t)n)==(int64_t)n+5);assert(!pthread_join(t,0));assert(clyth_web_send_parts(s[0],0,0,0,0)==0);assert(clyth_web_send_parts(s[0],0,-1,0,0)==-1);assert(clyth_web_send_parts(s[0],0,INT64_MAX,0,1)==-1);close(s[1]);assert(clyth_web_send_parts(s[0],"H",1,b,1)==-1);close(s[0]);free(b);return 0;}
