/* Clyth project, MIT. Transport ceiling control, NOT an equivalent HTTP framework.
 * Same socket substrate, one pinned server CPU, four workers, cap=100 requests,
 * same validated plaintext/static JSON payload. No routing/managed ownership.
 */
#define _GNU_SOURCE 1
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <pthread.h>
#include <semaphore.h>
#include <errno.h>
int32_t clyth_web_listen(int32_t);int32_t clyth_web_accept(int32_t);int64_t clyth_web_recv(int32_t,void*,int64_t);int64_t clyth_web_send(int32_t,const void*,int64_t);int32_t clyth_web_close(int32_t);int32_t clyth_web_stopping(void);
struct slot{sem_t empty,ready;int fd;};
static void connection(int fd){char buffer[8193];size_t used=0;for(int request=0;request<100&&!clyth_web_stopping();request++){
 char*end;buffer[used]=0;while(!(end=strstr(buffer,"\r\n\r\n"))){if(used==8192)return;int64_t n=clyth_web_recv(fd,buffer+used,(int64_t)(8192-used));if(n<=0)return;used+=(size_t)n;buffer[used]=0;}
 int close_connection=request==99||strstr(buffer,"Connection: close\r\n")!=0;const char*body=!strncmp(buffer,"GET /static-json ",17)?"{\"message\":\"Hello, World!\"}":"Hello, World!";
 char response[256];int length=snprintf(response,sizeof response,"HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %zu\r\nConnection: %s\r\n\r\n%s",body[0]=='{'?"application/json":"text/plain; charset=utf-8",strlen(body),close_connection?"close":"keep-alive",body);
 size_t consumed=(size_t)(end-buffer)+4;memmove(buffer,buffer+consumed,used-consumed);used-=consumed;
 if(clyth_web_send(fd,response,length)<0||close_connection)return;
 }}
static void*worker(void*arg){struct slot*s=arg;for(;;){while(sem_wait(&s->ready)&&errno==EINTR){}int fd=s->fd;if(fd<0)return 0;connection(fd);clyth_web_close(fd);sem_post(&s->empty);}}
int main(int argc,char**argv){if(argc<2)return 2;int workers=argc>2?atoi(argv[2]):4;if(workers<1||workers>32)return 2;int fd=clyth_web_listen(atoi(argv[1]));if(fd<0)return 3;struct slot slots[32];pthread_t threads[32];for(int i=0;i<workers;i++){sem_init(&slots[i].empty,0,1);sem_init(&slots[i].ready,0,0);slots[i].fd=-1;if(pthread_create(&threads[i],0,worker,&slots[i]))return 4;}int index=0;while(!clyth_web_stopping()){struct slot*s=&slots[index];while(sem_wait(&s->empty)&&errno==EINTR){}int client=clyth_web_accept(fd);if(client<0){sem_post(&s->empty);break;}s->fd=client;sem_post(&s->ready);index=(index+1)%workers;}clyth_web_close(fd);for(int i=0;i<workers;i++){while(sem_wait(&slots[i].empty)&&errno==EINTR){}slots[i].fd=-1;sem_post(&slots[i].ready);}for(int i=0;i<workers;i++){pthread_join(threads[i],0);sem_destroy(&slots[i].ready);sem_destroy(&slots[i].empty);}return 0;}
