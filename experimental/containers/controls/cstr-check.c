// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stc/cstr.h>
#include <stc/csview.h>
#include <stc/csviewz.h>
int main(void) {
    if (sizeof(cstr)!=24 || cstr_s_cap!=22) return 1;
    unsigned char bytes[96];
    for (int i=0;i<96;i++) bytes[i]=(unsigned char)i;
    for(int i=0;i<96;i++){
        cstr s=cstr_from_n((const char*)bytes,i);
        if((cstr_is_long(&s)!=0)!=(i>22) || cstr_size(&s)!=i) return 2;
        // Reacquire the view after any call that can move inline or heap storage.
        if(!cstr_append_sv(&s,cstr_sv(&s)))return 3;
        csview view=cstr_sv(&s); csviewz z=cstr_zv(&s);
        if(view.size!=2*i || z.size!=2*i || z.str[z.size]!=0 || memcmp(view.buf+i,bytes,i))return 4;
        cstr_drop(&s);
    }
    cstr counted=cstr_from_n("A\0b\xc3\xa9",5);
    cstr repl=cstr_from_replace(cstr_sv(&counted),c_sv("\0b",2),c_sv("X"),0);
    if(cstr_find_sv(&counted,c_sv("\0b",2))!=1 || cstr_size(&repl)!=4 ||
       memcmp(cstr_str(&repl),"AX\xc3\xa9",4))return 5;
    printf("sizeof=%zu inline=%d counted_bytes=%td native_nul_terminated_utf8_count=%td\n",
           sizeof(cstr),cstr_s_cap,cstr_size(&counted),cstr_u8_size(&counted));
    cstr_drop(&counted);cstr_drop(&repl);return 0;
}
