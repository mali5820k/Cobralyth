// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Synchronous one-shot calls. Only the trusted prelude passes memory addresses.
// A result is a fresh SecretBytes, never a slice of an input.
#include <stdint.h>
#include <limits.h>
#include <string.h>
#include <openssl/evp.h>
#include <openssl/err.h>
#include <openssl/kdf.h>
#include <openssl/rsa.h>
#include <openssl/x509.h>
#include <mbedtls/sha256.h>
#include "monocypher.h"

typedef unsigned char Byte;
static const Byte empty[1]={0};

static int agree(int p256,const Byte *key,int kl,const Byte *peer,int pl,Byte *out) {
    EVP_PKEY *local=NULL,*remote=NULL;
    if (p256) {
        const Byte *k=key,*p=peer;
        local=d2i_AutoPrivateKey(NULL,&k,kl);
        remote=d2i_PUBKEY(NULL,&p,pl);
        char group[80];
        if (!local || !remote || k!=key+kl || p!=peer+pl ||
            !EVP_PKEY_is_a(local,"EC") || !EVP_PKEY_is_a(remote,"EC") ||
            EVP_PKEY_get_group_name(local,group,sizeof(group),NULL)!=1 ||
            strcmp(group,"prime256v1")!=0 || EVP_PKEY_parameters_eq(local,remote)!=1) {
            EVP_PKEY_free(local); EVP_PKEY_free(remote); return 0;
        }
    } else {
        if (kl!=32 || pl!=32) return 0;
        local=EVP_PKEY_new_raw_private_key(EVP_PKEY_X25519,NULL,key,kl);
        remote=EVP_PKEY_new_raw_public_key(EVP_PKEY_X25519,NULL,peer,pl);
    }
    size_t n=32;
    EVP_PKEY_CTX *ctx=local?EVP_PKEY_CTX_new(local,NULL):NULL;
    int ok=ctx && remote && EVP_PKEY_derive_init(ctx)>0 &&
        EVP_PKEY_derive_set_peer(ctx,remote)>0 && EVP_PKEY_derive(ctx,out,&n)>0 && n==32;
    EVP_PKEY_CTX_free(ctx);
    EVP_PKEY_free(remote);
    EVP_PKEY_free(local);
    return ok;
}

static int pss(int sign,const Byte *key,int kl,const Byte *msg,int n,
               const Byte *sig,int sl,Byte *out,int size) {
    const Byte *p=key;
    EVP_PKEY *k=sign?d2i_AutoPrivateKey(NULL,&p,kl):d2i_PUBKEY(NULL,&p,kl);
    EVP_MD_CTX *m=EVP_MD_CTX_new();
    EVP_PKEY_CTX *ctx=NULL;
    int ok=m && k && p==key+kl && EVP_PKEY_is_a(k,"RSA") &&
        EVP_PKEY_get_bits(k)>=2048 && EVP_PKEY_get_bits(k)<=4096 &&
        EVP_PKEY_get_size(k)==(sign?size:sl) &&
        (sign?EVP_DigestSignInit(m,&ctx,EVP_sha256(),NULL,k):
              EVP_DigestVerifyInit(m,&ctx,EVP_sha256(),NULL,k))==1 &&
        EVP_PKEY_CTX_set_rsa_padding(ctx,RSA_PKCS1_PSS_PADDING)>0 &&
        EVP_PKEY_CTX_set_rsa_pss_saltlen(ctx,RSA_PSS_SALTLEN_DIGEST)>0;
    if (ok && sign) {
        size_t len=size;
        ok=EVP_DigestSign(m,out,&len,msg,n)==1 && len==(size_t)size;
    } else if (ok) {
        int rc=EVP_DigestVerify(m,sig,sl,msg,n);
        ok=rc>=0;
        out[0]=rc==1;
    }
    EVP_MD_CTX_free(m); EVP_PKEY_free(k);
    return ok;
}

static int aead(int alg,int seal,const Byte *key,int kl,const Byte *nonce,int nl,
                const Byte *aad,int al,const Byte *input,int len,Byte *out,int size) {
    if (nl!=12 || (kl!=32 && (alg!=1 || kl!=16))) return 0;
    int n=seal?len:len-16;
    if (n<0 || n>INT_MAX-16 || size!=n+(seal?16:0)) return 0;
    if (alg==3) {
        crypto_aead_ctx m;
        crypto_aead_init_ietf(&m,key,nonce);
        int ok=1;
        if (seal) crypto_aead_write(&m,out,out+n,aad,al,input,n);
        else ok=crypto_aead_read(&m,out,input+n,aad,al,input,n)==0;
        crypto_wipe(&m,sizeof(m));
        return ok;
    }
    const EVP_CIPHER *cipher=alg==2 ? EVP_chacha20_poly1305() :
        (kl==16 ? EVP_aes_128_gcm() : EVP_aes_256_gcm());
    EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new();
    int used=0,last=0;
    Byte tail[EVP_MAX_BLOCK_LENGTH];
    int ok=ctx && EVP_CipherInit_ex(ctx,cipher,NULL,key,nonce,seal)==1 &&
        (!al || EVP_CipherUpdate(ctx,NULL,&used,aad,al)==1) &&
        (seal || EVP_CIPHER_CTX_ctrl(ctx,EVP_CTRL_AEAD_SET_TAG,16,(void *)(input+n))==1) &&
        EVP_CipherUpdate(ctx,out,&used,input,n)==1 && used==n &&
        EVP_CipherFinal_ex(ctx,tail,&last)==1 && last==0 &&
        (!seal || EVP_CIPHER_CTX_ctrl(ctx,EVP_CTRL_AEAD_GET_TAG,16,out+n)==1);
    OPENSSL_cleanse(tail,sizeof(tail));
    EVP_CIPHER_CTX_free(ctx);
    return ok;
}

// Keep wire format and lengths independent of provider. The integer selectors
// belong to the compiler ABI. Public methods expose names and fixed profiles.
int32_t clyth_ssl_crypto(int32_t op,int32_t arg,
        uint64_t aa,int32_t an,uint64_t bb,int32_t bn,uint64_t cc,int32_t cn,
        uint64_t dd,int32_t dn,uint64_t oo,int32_t size) {
    if (an<0 || bn<0 || cn<0 || dn<0 || size<0 ||
        (an && !aa) || (bn && !bb) || (cn && !cc) || (dn && !dd) || (size && !oo)) return -1;
    const Byte *a=an?(const Byte *)(uintptr_t)aa:empty,*b=bn?(const Byte *)(uintptr_t)bb:empty;
    const Byte *c=cn?(const Byte *)(uintptr_t)cc:empty,*d=dn?(const Byte *)(uintptr_t)dd:empty;
    Byte scratch[1]={0},*out=size?(Byte *)(uintptr_t)oo:scratch;
    int ok=0;
    unsigned n=0;
    size_t used=0;
    ERR_clear_error();
    switch (op) {
    case 1: case 2: case 3:
        ok=size==(op==1?32:op==2?48:64) &&
           EVP_Digest(a,an,out,&n,op==1?EVP_sha256():op==2?EVP_sha384():EVP_sha512(),NULL)==1 &&
           n==(unsigned)size; break;
    case 4:
        ok=size==32 && EVP_Q_mac(NULL,"HMAC",NULL,"SHA256",NULL,a,an,b,bn,out,size,&used) && used==32; break;
    case 5: {
        EVP_PKEY_CTX *ctx=EVP_PKEY_CTX_new_id(EVP_PKEY_HKDF,NULL);
        used=size;
        ok=ctx && size>0 && size<=8160 && EVP_PKEY_derive_init(ctx)>0 &&
            EVP_PKEY_CTX_set_hkdf_md(ctx,EVP_sha256())>0 &&
            EVP_PKEY_CTX_set1_hkdf_salt(ctx,b,bn)>0 && EVP_PKEY_CTX_set1_hkdf_key(ctx,a,an)>0 &&
            EVP_PKEY_CTX_add1_hkdf_info(ctx,c,cn)>0 && EVP_PKEY_derive(ctx,out,&used)>0 && used==(size_t)size;
        EVP_PKEY_CTX_free(ctx); break;
    }
    case 6: ok=size==32 && arg>0 && PKCS5_PBKDF2_HMAC((const char *)a,an,b,bn,arg,EVP_sha256(),32,out)==1; break;
    case 7: case 8: ok=size==32 && agree(op==8,a,an,b,bn,out); break;
    case 9: case 10: case 11: case 12: case 23: case 24:
        ok=aead(op>=23?3:op>=11?2:1,op&1,a,an,b,bn,c,cn,d,dn,out,size); break;
    case 13: case 14:
        ok=(op==13 || size==1) && pss(op==13,a,an,b,bn,c,cn,out,size); break;
    case 20: ok=size==32 && mbedtls_sha256(a,an,out,0)==0; break;
    case 21: if (size==32) { crypto_blake2b(out,32,a,an); ok=1; } break;
    case 22:
        if (size==32 && an==32 && bn==32) {
            static const Byte zero[32]={0};
            crypto_x25519(out,a,b);
            ok=crypto_verify32(out,zero)!=0;
        }
        break;
    }
    if (!ok && size) OPENSSL_cleanse(out,size);
    ERR_clear_error();
    return ok?0:-1;
}
