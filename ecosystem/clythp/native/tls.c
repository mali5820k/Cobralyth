// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// A replaceable authenticated byte stream. HTTP semantics remain in Clyth.
// TLS, peer certificate validation and entropy use the pinned OpenSSL provider.
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/x509v3.h>

static SSL_CTX *context;
static SSL *connection;
static int stream=-1;
static long long deadline;

static long long now_ms(void) {
    struct timespec t;
    if(clock_gettime(CLOCK_MONOTONIC,&t))return -1;
    return (long long)t.tv_sec*1000+t.tv_nsec/1000000;
}
static int wait_ready(short events) {
    struct pollfd p={stream,events,0};
    for (;;) {
        long long now=now_ms(),remaining=deadline-now;
        if(now<0 || remaining<=0 || remaining>60001)return -1;
        int ready=poll(&p,1,(int)remaining);
        if(ready>0)return 0;
        if(ready==0 || errno!=EINTR)return -1;
    }
}
static int tls_retry(int result) {
    int error=SSL_get_error(connection,result);
    if(error==SSL_ERROR_WANT_READ)return wait_ready(POLLIN);
    if(error==SSL_ERROR_WANT_WRITE)return wait_ready(POLLOUT);
    return -1;
}
void pkg_tls_close(void) {
    if(connection){if(SSL_is_init_finished(connection))SSL_shutdown(connection);SSL_free(connection);}
    if(context)SSL_CTX_free(context);
    if(stream>=0)close(stream);
    connection=NULL;context=NULL;stream=-1;
}
int pkg_tls_open(const char *host,const char *port) {
    pkg_tls_close();
    long long now=now_ms();if(now<0)return -1;deadline=now+60000;
    struct addrinfo hints={0},*addresses=NULL;
    hints.ai_family=AF_UNSPEC;hints.ai_socktype=SOCK_STREAM;hints.ai_protocol=IPPROTO_TCP;hints.ai_flags=AI_NUMERICSERV;
    if(getaddrinfo(host,port,&hints,&addresses))return -1;
    for(struct addrinfo *a=addresses;a;a=a->ai_next) {
        stream=socket(a->ai_family,a->ai_socktype|SOCK_NONBLOCK|SOCK_CLOEXEC,a->ai_protocol);
        if(stream<0)continue;
        int error=0;socklen_t length=sizeof error;
        if(!connect(stream,a->ai_addr,a->ai_addrlen) ||
           (errno==EINPROGRESS && wait_ready(POLLOUT)==0 && !getsockopt(stream,SOL_SOCKET,SO_ERROR,&error,&length) && !error))break;
        close(stream);stream=-1;
    }
    freeaddrinfo(addresses);if(stream<0)return -1;
    context=SSL_CTX_new(TLS_client_method());
    if(!context || !SSL_CTX_set_min_proto_version(context,TLS1_2_VERSION))goto fail;
    SSL_CTX_set_options(context,SSL_OP_NO_COMPRESSION|SSL_OP_NO_RENEGOTIATION);
    SSL_CTX_set_verify(context,SSL_VERIFY_PEER,NULL);
    const char *ca=getenv("CLYTHP_CA_FILE");
    if(!ca)ca=getenv("CURL_CA_BUNDLE");
    if(!ca)ca=getenv("SSL_CERT_FILE");
    if(ca) {
        if(!*ca || !SSL_CTX_load_verify_file(context,ca))goto fail;
    } else {
        // These locations belong to the host trust store, independently of the
        // bootstrap output prefix configured when building static OpenSSL.
        const char *roots[]={"/etc/ssl/certs/ca-certificates.crt","/etc/pki/tls/certs/ca-bundle.crt","/etc/ssl/cert.pem"};
        int ok=0;for(size_t i=0;i<sizeof roots/sizeof *roots;i++)if(access(roots[i],R_OK)==0 && SSL_CTX_load_verify_file(context,roots[i])){ok=1;break;}
        if(!ok)goto fail;
    }
    connection=SSL_new(context);
    if(!connection || !SSL_set_fd(connection,stream))goto fail;
    unsigned char address[16];
    if(inet_pton(AF_INET,host,address)==1 || inet_pton(AF_INET6,host,address)==1) {
        if(!X509_VERIFY_PARAM_set1_ip_asc(SSL_get0_param(connection),host))goto fail;
    } else {
        SSL_set_hostflags(connection,X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS);
#if OPENSSL_VERSION_MAJOR >= 4
        if(!SSL_set1_dnsname(connection,host) || !SSL_set_tlsext_host_name(connection,host))goto fail;
#else
        if(!SSL_set1_host(connection,host) || !SSL_set_tlsext_host_name(connection,host))goto fail;
#endif
    }
    static const unsigned char alpn[]={8,'h','t','t','p','/','1','.','1'};
    if(SSL_set_alpn_protos(connection,alpn,sizeof alpn)!=0)goto fail;
    int result;
    for(;;){ERR_clear_error();result=SSL_connect(connection);if(result==1)break;if(tls_retry(result))goto fail;}
    if(!SSL_get0_peer_certificate(connection) || SSL_get_verify_result(connection)!=X509_V_OK)goto fail;
    return 0;
fail:pkg_tls_close();return -1;
}
int pkg_tls_write(const uint8_t *data,uint32_t length) {
    if(!connection || length>65536)return -1;
    while(length) {
        if(now_ms()>=deadline)return -1;
        ERR_clear_error();size_t wrote=0;int result=SSL_write_ex(connection,data,length,&wrote);
        if(result!=1){if(tls_retry(result))return -1;continue;}
        if(!wrote)return -1;
        length-=(uint32_t)wrote;data+=wrote;
    }
    return 0;
}
int pkg_tls_read(uint8_t **out,uint32_t *size) {
    if(!connection)return -1;
    *out=malloc(16384);if(!*out)return -1;
    for(;;) {
        if(now_ms()>=deadline)return -1;
        ERR_clear_error();size_t n=0;int result=SSL_read_ex(connection,*out,16384,&n);
        if(result==1){*size=(uint32_t)n;return 0;}
        int err=SSL_get_error(connection,result);
        if(err==SSL_ERROR_ZERO_RETURN){*size=0;return 0;}
        if(err!=SSL_ERROR_WANT_READ && err!=SSL_ERROR_WANT_WRITE)return -1;
        if(wait_ready(err==SSL_ERROR_WANT_READ?POLLIN:POLLOUT))return -1;
    }
}
