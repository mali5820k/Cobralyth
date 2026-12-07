// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
/* Clyth web OS substrate, MIT. HTTP parsing/routing lives in native Clyth. */
#define _GNU_SOURCE 1
#include <sys/time.h>
#include <stdint.h>
#include <errno.h>
#include <signal.h>
#include <poll.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <unistd.h>
#include <time.h>
static volatile sig_atomic_t stopping;
static void stop_handler(int n){(void)n;stopping=1;}
int32_t clyth_web_listen(int32_t port){
 if(port<0||port>65535)return -1;
 int fd=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,0);if(fd<0)return -1;
 int one=1;setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&one,sizeof(one));
 struct sockaddr_in a={0};a.sin_family=AF_INET;a.sin_addr.s_addr=htonl(INADDR_LOOPBACK);a.sin_port=htons((uint16_t)port);
 if(bind(fd,(void*)&a,sizeof(a))||listen(fd,128)){close(fd);return -1;}
 struct sigaction action={0};action.sa_handler=stop_handler;sigemptyset(&action.sa_mask);sigaction(SIGTERM,&action,0);sigaction(SIGINT,&action,0);stopping=0;return fd;
}
int32_t clyth_web_accept(int32_t fd){
 while(!stopping){struct pollfd p={fd,POLLIN,0};int r=poll(&p,1,100);if(r<0&&errno==EINTR)continue;if(r<0)return -1;if(!r)continue;
  int c=accept4(fd,0,0,SOCK_CLOEXEC);if(c<0){if(errno==EINTR)continue;return -1;}
  int one=1;setsockopt(c,IPPROTO_TCP,TCP_NODELAY,&one,sizeof(one));struct timeval timeout={2,0};setsockopt(c,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));setsockopt(c,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));return c;}
 return -1;
}
int64_t clyth_web_recv(int32_t fd,void* data,int64_t size){if(size<=0)return -1;ssize_t n;do{n=recv(fd,data,(size_t)size,0);}while(n<0&&errno==EINTR&&!stopping);return n;}
int64_t clyth_web_send(int32_t fd,const void* data,int64_t size){if(size<0)return -1;int64_t pos=0;while(pos<size){ssize_t n=send(fd,(const char*)data+pos,(size_t)(size-pos),MSG_NOSIGNAL);if(n<0&&errno==EINTR)continue;if(n<=0)return -1;pos+=n;}return pos;}
int32_t clyth_web_close(int32_t fd){return close(fd);}
int32_t clyth_web_stopping(void){return stopping!=0;}
int64_t clyth_web_clock(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (int64_t)t.tv_sec*1000000000+t.tv_nsec;}
