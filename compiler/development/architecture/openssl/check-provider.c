// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Exercise the actual package adapter, including 32-bit pointer conversion.
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <openssl/ssl.h>

extern int32_t clyth_ssl_crypto(int32_t, int32_t, uint64_t, int32_t,
    uint64_t, int32_t, uint64_t, int32_t, uint64_t, int32_t, uint64_t, int32_t);

int main(void) {
    static const unsigned char expected[32] = {
        0xba,0x78,0x16,0xbf,0x8f,0x01,0xcf,0xea,0x41,0x41,0x40,0xde,0x5d,0xae,0x22,0x23,
        0xb0,0x03,0x61,0xa3,0x96,0x17,0x7a,0x9c,0xb4,0x10,0xff,0x61,0xf2,0x00,0x15,0xad
    };
    unsigned char out[32];
    SSL_CTX *ctx = SSL_CTX_new(TLS_client_method());
    if (!ctx) return 1;
    int ok = SSL_CTX_set_min_proto_version(ctx, TLS1_3_VERSION);
    SSL_CTX_free(ctx);
    if (!ok) return 2;
    if (clyth_ssl_crypto(1, 0, (uintptr_t)"abc", 3, 0, 0, 0, 0, 0, 0,
                         (uintptr_t)out, sizeof out) != 0) return 3;
    if (memcmp(expected, out, sizeof out) != 0) return 4;
    printf("%s, %zu-bit TLS context and digest passed\n", OpenSSL_version(OPENSSL_VERSION), 8 * sizeof(void *));
    return 0;
}
