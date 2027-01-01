// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Control for write.clyth. Same handshake, clock and retry rules. The timed
// loop invokes SSL_write directly, with no call via the Clyth ABI adapter.
#include "stream.c"
#include <stdlib.h>

static uint64_t now_ns(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) abort();
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void send_one(SSL *s,unsigned char *block) {
    uint64_t until=now_ns()/1000000+5000;
    for (;;) {
        if (!remaining(until)) abort();
        ERR_clear_error();
        int n=SSL_write(s,block,1024);
        if (n==1024) return;
        if (n>0 || wait_for(s,SSL_get_error(s,n),until)) abort();
    }
}
int main(int argc,char **argv) {
    if (argc!=2) return 2;
    int fd=socket(AF_INET,SOCK_STREAM,0);
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(atoi(argv[1])),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    if (fd<0 || connect(fd,(struct sockaddr *)&addr,sizeof addr) || fcntl(fd,F_SETFL,O_NONBLOCK)) return 3;
    uint64_t ctx=clyth_ssl_context(0),raw=clyth_ssl_session(ctx,fd,0,0);
    unsigned char der[4096]; FILE *in=fopen("ca.der","rb");
    if (!in || !raw) return 4;
    Bytes roots={der,(int32_t)fread(der,1,sizeof der,in),sizeof der},empty={0};
    fclose(in);
    time_t current=time(NULL); char stamp[16];
    if (!strftime(stamp,sizeof stamp,"%Y%m%d%H%M%SZ",gmtime(&current))) return 5;
    Bytes name={(unsigned char *)"loop.example.test",17,17},utc={(unsigned char *)stamp,15,15};
    if (clyth_ssl_handshake(raw,&roots,&name,&utc,&empty,&empty,&empty,&empty,now_ns()/1000000+5000)<=0) return 6;
    clyth_ssl_release_context(ctx);
    unsigned char block[1024]={[0]=65,[1023]=66};
    SSL *s=(SSL *)(uintptr_t)raw;
    for (int i=0;i<512;i++) send_one(s,block);
    uint64_t begin=now_ns();
    for (int i=0;i<16384;i++) send_one(s,block);
    uint64_t elapsed=now_ns()-begin;
    if (clyth_ssl_shutdown(raw,now_ns()/1000000+5000)) return 7;
    clyth_ssl_release(raw);
    close(fd);
    printf("%llu\n",(unsigned long long)(elapsed/1000));
    return 0;
}
