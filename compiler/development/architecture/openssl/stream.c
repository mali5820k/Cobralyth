// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Clyth v1.1 Linux ABI. OpenSSL owns all TLS framing, handshake and records.
// Borrowed Clyth byte ranges are valid only during the synchronous operation.
#define _GNU_SOURCE
#define OPENSSL_API_COMPAT 40000
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <limits.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/x509v3.h>

#if OPENSSL_VERSION_NUMBER != 0x40100010L
#error "The SDK requires the pinned OpenSSL 4.1.1 headers"
#endif
typedef struct { unsigned char *data; int32_t size, capacity; } Bytes;
typedef struct {
    const Bytes *protocol, *leaf, *chain, *key;
    int requested;
} Options;
static int text(const Bytes *b, char *out, size_t size) {
    if (b->size<1 || (size_t)b->size>=size || memchr(b->data,0,b->size)) return 0;
    memcpy(out,b->data,b->size); out[b->size]=0;
    return 1;
}
// Only serve names covered by this identity. No fallback virtual host.
static int check_sni(SSL *s, int *alert, void *unused) {
    (void)unused;
    const char *host=SSL_get_servername(s,TLSEXT_NAMETYPE_host_name);
    X509 *cert=SSL_get_certificate(s);
    if (host && cert && X509_check_host(cert,host,0,
            X509_CHECK_FLAG_NEVER_CHECK_SUBJECT|X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS,NULL)==1)
        return SSL_TLSEXT_ERR_OK;
    *alert=SSL_AD_UNRECOGNIZED_NAME;
    return SSL_TLSEXT_ERR_ALERT_FATAL;
}
static int select_protocol(SSL *s, const unsigned char **out, unsigned char *len,
                           const unsigned char *in, unsigned int n, void *unused) {
    (void)unused;
    Options *o=SSL_get_app_data(s);
    if (!o || !o->protocol->size) return SSL_TLSEXT_ERR_NOACK;
    while (n) {
        unsigned int k=*in++; n--;
        if (!k || k>n) break;
        if (k==(unsigned)o->protocol->size && !memcmp(in,o->protocol->data,k)) {
            *out=in; *len=k; return SSL_TLSEXT_ERR_OK;
        }
        in+=k; n-=k;
    }
    return SSL_TLSEXT_ERR_ALERT_FATAL;
}
// Only load a client identity on an authenticated request. Neither paths nor
// Clyth buffers are retained by the SSL after the initial handshake.
static int client_cert(SSL *s, X509 **cert, EVP_PKEY **key) {
    Options *o=SSL_get_app_data(s);
    if (!o || !o->leaf->size) return 0;
    if (!SSL_get0_peer_certificate(s) || SSL_get_verify_result(s)!=X509_V_OK) return -1;
    char path[4096];
    if (!text(o->leaf,path,sizeof path) || SSL_use_certificate_file(s,path,SSL_FILETYPE_ASN1)!=1 ||
        !text(o->key,path,sizeof path) || SSL_use_PrivateKey_file(s,path,SSL_FILETYPE_ASN1)!=1 ||
        SSL_check_private_key(s)!=1) return -1;
    if (o->chain->size) {
        if (!text(o->chain,path,sizeof path)) return -1;
        BIO *b=BIO_new_file(path,"rb");
        X509 *issuer=b?d2i_X509_bio(b,NULL):NULL;
        BIO_free(b);
        int ok=issuer && X509_check_issued(issuer,SSL_get_certificate(s))==X509_V_OK &&
            SSL_add1_chain_cert(s,issuer)==1;
        X509_free(issuer);
        if (!ok) return -1;
    }
    X509 *leaf=SSL_get_certificate(s);
    EVP_PKEY *private_key=SSL_get_privatekey(s);
    if (!leaf || !private_key || !X509_up_ref(leaf)) return -1;
    if (!EVP_PKEY_up_ref(private_key)) { X509_free(leaf); return -1; }
    *cert=leaf; *key=private_key; o->requested=1;
    return 1;
}
int32_t clyth_ssl_version(void) { return (int32_t)OpenSSL_version_num(); }
uint64_t clyth_ssl_context(int32_t server) {
    SSL_CTX *ctx=SSL_CTX_new(server?TLS_server_method():TLS_client_method());
    if (!ctx || !SSL_CTX_set_min_proto_version(ctx,TLS1_3_VERSION) ||
        !SSL_CTX_set_max_proto_version(ctx,TLS1_3_VERSION)) {
        SSL_CTX_free(ctx); return 0;
    }
    SSL_CTX_set_session_cache_mode(ctx,SSL_SESS_CACHE_OFF);
    if (server) {
        SSL_CTX_set_tlsext_servername_callback(ctx,check_sni);
        SSL_CTX_set_alpn_select_cb(ctx,select_protocol,NULL);
        SSL_CTX_set_num_tickets(ctx,0);
    } else {
        SSL_CTX_set_verify(ctx,SSL_VERIFY_PEER,NULL);
        SSL_CTX_set_client_cert_cb(ctx,client_cert);
    }
    return (uintptr_t)ctx;
}
int32_t clyth_ssl_release_context(uint64_t ctx) { SSL_CTX_free((SSL_CTX *)(uintptr_t)ctx); return 0; }
int32_t clyth_ssl_release(uint64_t ssl) { SSL_free((SSL *)(uintptr_t)ssl); return 0; }

int32_t clyth_ssl_identity(uint64_t raw,const Bytes *leaf,const Bytes *chain,const Bytes *name,
                           uint64_t key,int32_t length) {
    SSL_CTX *ctx=(SSL_CTX *)(uintptr_t)raw;
    char host[256];
    if (!ctx || !text(name,host,sizeof host) || !key || length<=0 || leaf->size<1 ||
        leaf->size>65536 || chain->size<0 || chain->size>131072-leaf->size) return -1;
    const unsigned char *p=leaf->data,*k=(const unsigned char *)(uintptr_t)key;
    X509 *cert=d2i_X509(NULL,&p,leaf->size);
    EVP_PKEY *priv=d2i_AutoPrivateKey(NULL,&k,length);
    time_t now=time(NULL);
    int starts=cert?ASN1_TIME_cmp_time_t(X509_get0_notBefore(cert),now):-2;
    int ok=now!=(time_t)-1 && cert && priv && p==leaf->data+leaf->size && k==(const unsigned char *)(uintptr_t)key+length &&
        X509_check_host(cert,host,0,X509_CHECK_FLAG_NEVER_CHECK_SUBJECT|X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS,NULL)==1 &&
        (starts==-1 || starts==0) && ASN1_TIME_cmp_time_t(X509_get0_notAfter(cert),now)==1 &&
        SSL_CTX_use_cert_and_key(ctx,cert,priv,NULL,1)==1 && SSL_CTX_check_private_key(ctx)==1;
    EVP_PKEY_free(priv);
    int remaining=chain->size; p=chain->data;
    for (int i=0;ok && remaining>0;i++) {
        const unsigned char *from=p;
        X509 *issuer=d2i_X509(NULL,&p,remaining);
        ok=i<8 && issuer && p>from && X509_check_issued(issuer,cert)==X509_V_OK &&
            SSL_CTX_add1_chain_cert(ctx,issuer)==1;
        X509_free(cert); cert=issuer;
        if (ok) remaining-=(int)(p-from);
    }
    X509_free(cert);
    return ok?0:-1;
}
// Own the descriptor for the whole SSL lifetime. A separately closed or
// reassigned Clyth file handle must never redirect a live TLS connection.
static BIO *owned_bio(int fd,int socket) {
    int copy=fcntl(fd,F_DUPFD_CLOEXEC,0);
    if (copy<0) return NULL;
    BIO *bio=socket?BIO_new_socket(copy,BIO_CLOSE):BIO_new_fd(copy,BIO_CLOSE);
    if (!bio) close(copy);
    return bio;
}
uint64_t clyth_ssl_session(uint64_t ctx,int32_t fd,uint64_t reader,uint64_t writer) {
    if (!ctx) return 0;
    SSL *s=SSL_new((SSL_CTX *)(uintptr_t)ctx);
    if (!s) return 0;
    if (fd>=0) {
        BIO *both=owned_bio(fd,1);
        if (both) { SSL_set_bio(s,both,both); return (uintptr_t)s; }
    } else if (reader && writer) {
        BIO *in=owned_bio(fileno((FILE *)(uintptr_t)reader),0);
        BIO *out=owned_bio(fileno((FILE *)(uintptr_t)writer),0);
        if (in && out) { SSL_set_bio(s,in,out); return (uintptr_t)s; }
        BIO_free(in); BIO_free(out);
    }
    SSL_free(s); return 0;
}
static int remaining(uint64_t until) {
    if (!until) return -1;
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) return 0;
    uint64_t now=(uint64_t)t.tv_sec*1000+t.tv_nsec/1000000;
    if (now>=until) return 0;
    return until-now>INT_MAX?INT_MAX:(int)(until-now);
}
static int wait_for(SSL *s,int error,uint64_t until) {
    if (error!=SSL_ERROR_WANT_READ && error!=SSL_ERROR_WANT_WRITE) return -1;
    int reading=error==SSL_ERROR_WANT_READ;
    struct pollfd p={reading?SSL_get_rfd(s):SSL_get_wfd(s),reading?POLLIN:POLLOUT,0};
    if (p.fd<0) return -1;
    for (;;) {
        int ms=remaining(until);
        if (!ms) return -2;
        int r=poll(&p,1,ms);
        if (r>0) return p.revents&POLLNVAL?-1:0;
        if (!r) return -2;
        if (errno!=EINTR) return -1;
    }
}
static int setup_client(SSL *s,const Bytes *roots,const Bytes *name,const Bytes *utc,const Bytes *alpn) {
    char host[256],stamp[16]; unsigned char ip[16];
    if (roots->size<1 || !text(name,host,sizeof host) || !text(utc,stamp,sizeof stamp) || utc->size!=15) return 0;
    ASN1_TIME *value=ASN1_TIME_new(); struct tm tm={0};
    int ok=value && ASN1_TIME_set_string(value,stamp)==1 && ASN1_TIME_to_tm(value,&tm)==1;
    ASN1_TIME_free(value);
    if (!ok) return 0;
    X509_VERIFY_PARAM *param=SSL_get0_param(s);
    time_t when=timegm(&tm);
    if (when==(time_t)-1) return 0;
    X509_VERIFY_PARAM_set_time(param,when);
    X509_VERIFY_PARAM_set_hostflags(param,X509_CHECK_FLAG_NEVER_CHECK_SUBJECT|X509_CHECK_FLAG_NO_PARTIAL_WILDCARDS);
    if (inet_pton(AF_INET,host,ip)==1 || inet_pton(AF_INET6,host,ip)==1) {
        if (!X509_VERIFY_PARAM_set1_ip_asc(param,host)) return 0;
    } else if (!SSL_set1_dnsname(s,host) || !SSL_set_tlsext_host_name(s,host)) return 0;
    if (alpn->size) {
        unsigned char wire[256]; wire[0]=alpn->size;
        memcpy(wire+1,alpn->data,alpn->size);
        if (SSL_set_alpn_protos(s,wire,alpn->size+1)) return 0;
    }
    X509_STORE *store=X509_STORE_new();
    if (!store) return 0;
    const unsigned char *p=roots->data,*end=p+roots->size;
    while (ok && p<end) {
        const unsigned char *from=p;
        X509 *cert=d2i_X509(NULL,&p,end-p);
        ok=cert && p>from && X509_check_ca(cert)>0 && X509_STORE_add_cert(store,cert)==1;
        X509_free(cert);
    }
    ok=ok && SSL_set1_verify_cert_store(s,store)==1;
    X509_STORE_free(store);
    return ok;
}
int32_t clyth_ssl_handshake(uint64_t raw,const Bytes *roots,const Bytes *name,const Bytes *utc,
                           const Bytes *alpn,const Bytes *leaf,const Bytes *chain,const Bytes *key,uint64_t until) {
    SSL *s=(SSL *)(uintptr_t)raw;
    if (!s || alpn->size<0 || alpn->size>255) return -1;
    int server=SSL_is_server(s);
    if (server) SSL_set_accept_state(s);
    else {
        SSL_set_connect_state(s);
        if (!setup_client(s,roots,name,utc,alpn)) return -3;
    }
    Options o={alpn,leaf,chain,key,0};
    if (!SSL_set_app_data(s,&o)) return -1;
    int result=-1;
    for (;;) {
        if (!remaining(until)) { result=-2; break; }
        ERR_clear_error();
        int rc=SSL_do_handshake(s);
        if (rc==1) {
            const unsigned char *chosen=NULL; unsigned n=0;
            SSL_get0_alpn_selected(s,&chosen,&n);
            if ((alpn->size && (n!=(unsigned)alpn->size || memcmp(chosen,alpn->data,n))) ||
                (leaf->size && !o.requested)) { result=-7; break; }
            if (!server && (!SSL_get0_peer_certificate(s) || SSL_get_verify_result(s)!=X509_V_OK)) break;
            result=SSL_CIPHER_get_protocol_id(SSL_get_current_cipher(s));
            break;
        }
        int err=SSL_get_error(s,rc);
        result=wait_for(s,err,until);
        if (!result) continue;
        long reason=SSL_get_verify_result(s);
        if (reason==X509_V_ERR_HOSTNAME_MISMATCH || reason==X509_V_ERR_IP_ADDRESS_MISMATCH) result=-4;
        else if (reason==X509_V_ERR_CERT_HAS_EXPIRED || reason==X509_V_ERR_CERT_NOT_YET_VALID) result=-5;
        else if (reason!=X509_V_OK) result=-6;
        break;
    }
    SSL_set_app_data(s,NULL);
    return result;
}
static inline int transfer(SSL *s,void *buffer,int count,uint64_t until,int send) {
    for (;;) {
        if (!remaining(until)) return -2;
        ERR_clear_error();
        int rc=send?SSL_write(s,buffer,count):SSL_read(s,buffer,count);
        if (rc>0) return rc;
        int err=SSL_get_error(s,rc);
        if (!send && err==SSL_ERROR_ZERO_RETURN) return 0;
        int failed=wait_for(s,err,until);
        if (failed) return failed;
    }
}
int32_t clyth_ssl_read(uint64_t s,uint64_t buf,int32_t at,int32_t n,uint64_t until) {
    return transfer((SSL *)(uintptr_t)s,(unsigned char *)(uintptr_t)buf+at,n,until,0);
}
int32_t clyth_ssl_write(uint64_t s,uint64_t buf,int32_t at,int32_t n,uint64_t until) {
    return transfer((SSL *)(uintptr_t)s,(unsigned char *)(uintptr_t)buf+at,n,until,1);
}
int32_t clyth_ssl_shutdown(uint64_t raw,uint64_t until) {
    SSL *s=(SSL *)(uintptr_t)raw;
    for (;;) {
        if (!remaining(until)) return -2;
        ERR_clear_error();
        int rc=SSL_shutdown(s);
        if (rc>=0) return 0;
        int fail=wait_for(s,SSL_get_error(s,rc),until);
        if (fail) return fail;
    }
}
