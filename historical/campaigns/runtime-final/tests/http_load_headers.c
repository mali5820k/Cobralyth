/* Local benchmark client, Clyth project MIT. Not a general HTTP client. */
#define _GNU_SOURCE 1
#include <arpa/inet.h>
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
static pthread_barrier_t gate;
static int64_t stamp(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (int64_t)t.tv_sec*1000000000+t.tv_nsec;}
struct task{int port,close_each,error;int64_t count,done,*latencies;const char*route,*expected,*method,*body;};
static int connection(int port){int fd=socket(AF_INET,SOCK_STREAM,0);if(fd<0)return -1;struct timeval timeout={8,0};setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof timeout);struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons((uint16_t)port),.sin_addr={htonl(INADDR_LOOPBACK)}};if(connect(fd,(void*)&a,sizeof a)){close(fd);return -1;}return fd;}
static void* worker(void*raw){struct task*t=raw;int fd=-1;char request[32768];char extra[8192]="";if(strcmp(t->method,"GET"))snprintf(extra,sizeof extra,"Content-Length: %zu\r\n",strlen(t->body));if(!strcmp(t->route,"/headers")||!strncmp(t->route,"/handler/",9))strcat(extra,"X-Test: probe\r\n");const char* hc=getenv("CLYTH_BENCH_HEADER_COUNT");int header_count=hc?atoi(hc):0;for(int h=1;h<header_count;h++){size_t used=strlen(extra);snprintf(extra+used,sizeof(extra)-used,"X-Bench-%d: value-%d\r\n",h,h);}char connection_header[64]="";if(!header_count)snprintf(connection_header,sizeof connection_header,"Connection: %s\r\n",t->close_each?"close":"keep-alive");int length=snprintf(request,sizeof request,"%s %s HTTP/1.1\r\nHost: localhost\r\n%s%s\r\n%s",t->method,t->route,extra,connection_header,t->body);const char*expected=t->expected;size_t expected_size=strlen(expected);pthread_barrier_wait(&gate);
for(int64_t i=0;i<t->count;i++){int64_t start=stamp();if(fd<0)fd=connection(t->port);if(fd<0){t->error=1;break;}if(!strcmp(t->route,"@accept")){close(fd);fd=-1;t->latencies[i]=stamp()-start;t->done++;continue;}int sent=0;while(sent<length){ssize_t n=send(fd,request+sent,(size_t)(length-sent),MSG_NOSIGNAL);if(n<=0){t->error=2;goto done;}sent+=(int)n;}
char buffer[8192];size_t used=0,body_at=0,body_size=0;int close_response=0;
for(;;){if(used==sizeof(buffer)-1){t->error=3;goto done;}ssize_t n=recv(fd,buffer+used,sizeof(buffer)-used-1,0);if(n<=0){t->error=4;goto done;}used+=(size_t)n;buffer[used]=0;
if(!body_at){char*end=strstr(buffer,"\r\n\r\n");if(end){body_at=(size_t)(end-buffer)+4;if(strncmp(buffer,"HTTP/1.1 200 ",13)){t->error=5;goto done;}char*cl=strstr(buffer,"Content-Length: ");if(!cl||cl>end){t->error=6;goto done;}body_size=strtoul(cl+16,0,10);if(body_size!=expected_size){t->error=7;goto done;}close_response=strstr(buffer,"Connection: close\r\n")!=0;}}
if(body_at&&used>=body_at+body_size){if(used!=body_at+body_size||memcmp(buffer+body_at,expected,body_size)){t->error=8;goto done;}break;}}
t->latencies[i]=stamp()-start;t->done++;if(close_response||t->close_each){close(fd);fd=-1;}}
done:if(fd>=0)close(fd);return 0;}
static int compare(const void*a,const void*b){int64_t x=*(const int64_t*)a,y=*(const int64_t*)b;return (x>y)-(x<y);}
int main(int argc,char**argv){if(argc!=9)return 2;const char*hc=getenv("CLYTH_BENCH_HEADER_COUNT");if(hc&&(atoi(hc)<0||atoi(hc)>40))return 2;int port=atoi(argv[1]),clients=atoi(argv[2]),close_each=atoi(argv[5]);int64_t count=atoll(argv[3]);if(clients<1||clients>128||count<clients)return 2;struct task*t=calloc((size_t)clients,sizeof*t);pthread_t*threads=calloc((size_t)clients,sizeof*threads);int64_t*lat=calloc((size_t)count,sizeof*lat);if(!t||!threads||!lat)return 2;pthread_barrier_init(&gate,0,(unsigned)clients+1);int64_t offset=0;
for(int i=0;i<clients;i++){t[i]=(struct task){.port=port,.close_each=close_each,.count=count/clients+(i<count%clients),.latencies=lat+offset,.route=argv[4],.expected=argv[6],.method=argv[7],.body=argv[8]};offset+=t[i].count;if(pthread_create(&threads[i],0,worker,&t[i]))return 2;}
int64_t start=stamp();pthread_barrier_wait(&gate);int error=0;for(int i=0;i<clients;i++){pthread_join(threads[i],0);if(t[i].error)error=t[i].error;}int64_t elapsed=stamp()-start;if(error){fprintf(stderr,"client error %d\n",error);return error;}double total_latency=0;for(int64_t i=0;i<count;i++)total_latency+=lat[i];qsort(lat,(size_t)count,sizeof*lat,compare);printf("{\"elapsed_ns\":%lld,\"requests\":%lld,\"rps\":%.3f,\"mean_us\":%.3f,\"p50_us\":%.3f,\"p95_us\":%.3f,\"p99_us\":%.3f}\n",(long long)elapsed,(long long)count,(double)count*1e9/(double)elapsed,total_latency/(double)count/1000.0,lat[count/2]/1000.0,lat[(count-1)*95/100]/1000.0,lat[(count-1)*99/100]/1000.0);free(lat);free(threads);free(t);return 0;}
