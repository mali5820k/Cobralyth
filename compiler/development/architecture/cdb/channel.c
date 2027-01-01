// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Linux/musl transport for CDB companions only. Never linked by clyth build.
#define _GNU_SOURCE
#include <errno.h>
#include <limits.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>
#include <stddef.h>
#include <sys/un.h>
#include <stdio.h>
#include <string.h>
#include <poll.h>

static pthread_mutex_t channel = PTHREAD_MUTEX_INITIALIZER;
static pthread_once_t initialized = PTHREAD_ONCE_INIT;
static int endpoint = -1;
static _Thread_local uint32_t worker;
static uint32_t sequence;
// The listener is opt-in and exists only in a --debug companion.
// Abstract sockets leave no files behind. Authenticate peers on both ends.
static int listener=-1;
static unsigned generation;
static _Thread_local unsigned observed,depth;
static _Thread_local int32_t entries[512];
static void listen_local(void) {
    const char *opt=getenv("CLYTH_CDB_ATTACH");
#if defined(CLYTH_CDB_ATTACHABLE)
    // Explicitly requested at build time. The operator can still opt out.
    if (!opt) opt="1";
#endif
    if (!opt || strcmp(opt,"1") || getuid()!=geteuid() || getgid()!=getegid()) return;
    struct sockaddr_un address={.sun_family=AF_UNIX};
    int len=snprintf(address.sun_path+1,sizeof address.sun_path-1,"clyth.cdb.%d",getpid());
    int fd=socket(AF_UNIX,SOCK_SEQPACKET|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
    if (fd<0 || bind(fd,(struct sockaddr *)&address,offsetof(struct sockaddr_un,sun_path)+1+len) || listen(fd,1)) {
        if (fd>=0) close(fd);
        fprintf(stderr,"CDB attach unavailable for this debug program\n");
        return;
    }
    listener=fd;
}
static void configure(void) {
    const char *text = getenv("CLYTH_CDB_CHANNEL");
    if (!text || !*text) { listen_local(); return; }
    char *end;
    long fd = strtol(text, &end, 10);
    if (*end || fd < 3 || fd > INT_MAX) return;
    int type;
    socklen_t size = sizeof type;
    if (!getsockopt((int)fd, SOL_SOCKET, SO_TYPE, &type, &size) && type == SOCK_SEQPACKET)
        endpoint = (int)fd;
}

// Root slots exist only on the reporting frame while it waits for its
// acknowledgement. Offsets and shapes are constants emitted by LLVM.
// No query from the client is interpreted as an address or offset.
#include <inttypes.h>
#include <stdarg.h>
struct shape { unsigned tag, count; const void *data; };
struct field { const char *key; size_t offset; const struct shape *type; };
struct root { const char *name; const struct shape *type; const void *object; };
struct output { char path[2048], packet[16384]; size_t used, total; int failed; };
static int transmit(const char *buf,size_t len) {
    ssize_t n;
    do n=send(endpoint,buf,len,MSG_NOSIGNAL); while (n<0 && errno==EINTR);
    return n==(ssize_t)len;
}
static void put(struct output *out,const char *s,size_t size) {
    if (out->failed) return;
    if (size>sizeof out->packet || out->total+size>16u*1024*1024) {out->failed=2;return;}
    if (out->used+size>sizeof out->packet) {
        if (!transmit(out->packet,out->used)) {out->failed=1;return;}
        out->used=0;
    }
    memcpy(out->packet+out->used,s,size);
    out->used+=size; out->total+=size;
}
static void value(struct output *out,const char *s) {put(out,s,strlen(s));}
static const void *pointer_at(const void *slot) {
    const void *p; memcpy(&p,slot,sizeof p); return p;
}
static void render(struct output *out,const struct shape *shape,const unsigned char *p,size_t len,unsigned depth) {
    char number[96];
    if (out->failed) return;
    if (!p || !shape->tag || depth>=128) {
        value(out,out->path); value(out,p?" = <opaque>\n":" = null\n");return;
    }
    unsigned tag=shape->tag;
    if (tag==14) {
        const struct field *f=shape->data;
        for (unsigned i=0;i<shape->count && !out->failed;i++) {
            int k=snprintf(out->path+len,sizeof out->path-len,".%s",f[i].key);
            if (k<0 || (size_t)k>=sizeof out->path-len) {out->failed=2;break;}
            const unsigned char *slot=p+f[i].offset;
            render(out,f[i].type,f[i].type->tag>=13?pointer_at(slot):slot,len+k,depth+1);
            out->path[len]=0;
        }
        return;
    }
    // Clyth 1.1 on 64-bit Linux. The grouped directory stores fifteen occupied
    // positions per group of sixteen control bytes. Never read an empty
    // position or treat the overflow byte as a payload.
    static const size_t stride[]={0,1,1,1,2,2,4,4,8,8,4,8,8,8,8,8,8,8};
    if (tag==15) {
        const unsigned char *node=pointer_at(p);
        int32_t count;memcpy(&count,p+16,4);
        value(out,out->path);snprintf(number,sizeof number,".size = %d\n",count);value(out,number);
        for (int32_t j=0;node && j<count && !out->failed;j++) {
            int k=snprintf(out->path+len,sizeof out->path-len,"[%d]",j);
            if (k<0 || (size_t)k>=sizeof out->path-len) {out->failed=2;break;}
            const struct shape *item=shape->data;
            render(out,item,item->tag>=13?pointer_at(node+16):node+16,len+k,depth+1);
            node=pointer_at(node+8);out->path[len]=0;
        }
        return;
    }
    if (tag==16 || tag==17) {
        const struct shape *const *pair=shape->data;
        const struct shape *key=tag==16?shape->data:pair[0],*val=tag==16?NULL:pair[1];
        const unsigned char *b=pointer_at(p);
        if (!b) return;
        const unsigned char *data=pointer_at(b),*tags=pointer_at(b+8);
        int32_t cap,count;memcpy(&cap,b+16,4);memcpy(&count,b+20,4);
        value(out,out->path);snprintf(number,sizeof number,".size = %d\n",count);value(out,number);
        // Compact clones encode key arithmetic in the tags word.
        // Never dereference that word as a tag directory.
        int32_t shift; memcpy(&shift,b+28,4);
        // User keys either live inline or point to an object with an
        // optional cached hash beside it. Inspect the fields directly.
        // Never call hash(), equals() or deepCopy() in a paused program.
        int custom=key->tag==18 || key->tag==19;
        size_t kw=custom?key->count:stride[key->tag];
        size_t ka=custom?8:kw;
        size_t vw=val?(shape->count?shape->count:stride[val->tag]):0;
        // Record and collection values with no inline width are owned
        // pointers. Pass the object, not the address of its bucket slot.
        int indirect=val && val->tag>=13 && !shape->count;
        size_t align=kw>vw?kw:vw; if (align>8) align=8;
        size_t offset=(vw+ka-1)&~(ka-1),width=(offset+kw+align-1)&~(align-1);
        if (shift<0) {
            // A completed dense clone stores adjacent values and a separate
            // int32 mark per ordinal. Zero is erased, negative is unfinished.
            // Positive marks hold the original logical slot plus one.
            int32_t extent; memcpy(&extent,b+24,4);
            if (!data || !val || key->tag<6 || key->tag>9 || shift < -64 ||
                (val->tag<12 || val->tag>17) || !vw || vw%8 ||
                cap<=0 || cap%16 || extent<=0 || (extent&(extent-1)) ||
                count<0 || count>extent || extent>cap || cap>16777216 ||
                (size_t)extent*(width+4)+(size_t)cap*4+16>(size_t)(cap-cap/16)*width) {
                value(out,out->path);value(out," = <unverified compact layout>\n");return;
            }
            // This temporary index belongs to the debugger. Never write the
            // lazy inverse directory into the paused application's storage.
            const unsigned char *marks=data+(size_t)extent*width;
            int32_t *order=calloc((size_t)cap,sizeof *order);
            if (!order) {out->failed=2;return;}
            int32_t live=0;
            for (int32_t i=0;i<extent;i++) {
                int32_t mark; memcpy(&mark,marks+(size_t)i*4,4);
                if (mark<=0) continue;
                if (mark>cap || (mark&15)==0 || order[mark-1]) {live=-1;break;}
                order[mark-1]=i+1;live++;
            }
            if (live!=count) {
                free(order);value(out,out->path);value(out," = <incomplete compact rows>\n");return;
            }
            uint64_t base; memcpy(&base,b+8,8);
            unsigned rotation=(unsigned)(-1-shift);
            int32_t shown=0;
            for (int32_t i=0;i<cap && shown<count && !out->failed;i++) {
                if (!order[i]) continue;
                uint64_t ordinal=(uint64_t)(order[i]-1);
                uint64_t original=base+((ordinal<<rotation)|(ordinal>>((64-rotation)&63)));
                int k=snprintf(out->path+len,sizeof out->path-len,"[%d].key",shown);
                if (k<0 || (size_t)k+2>=sizeof out->path-len) {out->failed=2;break;}
                render(out,key,(const unsigned char *)&original,len+k,depth+1);
                k=snprintf(out->path+len,sizeof out->path-len,"[%d].value",shown++);
                const unsigned char *slot=data+ordinal*vw;
                render(out,val,indirect?pointer_at(slot):slot,len+k,depth+1);
                out->path[len]=0;
            }
            free(order);return;
        }
        int32_t j=0;
        for (int32_t i=0;data && tags && j<count && i<cap && !out->failed;i++) {
            if ((i&15)==15 || !tags[i]) continue;
            const unsigned char *row=data+(size_t)(i-i/16)*width;
            int k=snprintf(out->path+len,sizeof out->path-len,"[%d]%s",j,val?".key":"");
            if (k<0 || (size_t)k+2>=sizeof out->path-len) {out->failed=2;break;}
            const unsigned char *entry=row+offset;
            render(out,custom?key->data:key,key->tag==19?pointer_at(entry):entry,len+k,depth+1);
            if (val) {
                k=snprintf(out->path+len,sizeof out->path-len,"[%d].value",j);
                render(out,val,indirect?pointer_at(row):row,len+k,depth+1);
            }
            out->path[len]=0;j++;
        }
        return;
    }
    if (tag==13) {
        const struct shape *element=shape->data;
        const unsigned char *base=pointer_at(p);
        int32_t n; memcpy(&n,p+sizeof(void *),4);
        value(out,out->path); snprintf(number,sizeof number,".size = %d\n",n); value(out,number);
        if (!base || !element->tag || n<=0) return;
        for (int32_t i=0;i<n && !out->failed;i++) {
            int k=snprintf(out->path+len,sizeof out->path-len,"[%d]",i);
            if (k<0 || (size_t)k>=sizeof out->path-len) {out->failed=2;break;}
            const unsigned char *slot=base+(size_t)i*stride[element->tag];
            render(out,element,element->tag>=13?pointer_at(slot):slot,len+k,depth+1);
            out->path[len]=0;
        }
        return;
    }
    value(out,out->path);value(out," = ");
    switch(tag) {
    case 12: {
        uintptr_t raw=(uintptr_t)pointer_at(p)&~(uintptr_t)1;
        uint32_t size=0;
        if (raw) memcpy(&size,(const void *)raw,4);
        value(out,"\"");
        for (uint32_t i=0;i<size && !out->failed;i++) {
            unsigned char c=((const unsigned char *)raw)[4+i];
            if (c>=32 && c<127 && c!='"' && c!='\\') put(out,(const char *)&c,1);
            else {snprintf(number,sizeof number,"\\x%02x",c);value(out,number);}
        }
        value(out,"\"\n");return;
    }
    case 1: value(out,*p?"true\n":"false\n"); return;
#define SCALAR(T,F) do {T x;memcpy(&x,p,sizeof x);snprintf(number,sizeof number,F,x);}while(0)
    case 2: SCALAR(int8_t,"%d");break;
    case 3: SCALAR(uint8_t,"%u");break;
    case 4: SCALAR(int16_t,"%d");break;
    case 5: SCALAR(uint16_t,"%u");break;
    case 6: SCALAR(int32_t,"%d");break;
    case 7: SCALAR(uint32_t,"%u");break;
    case 8: SCALAR(int64_t,"%" PRId64);break;
    case 9: SCALAR(uint64_t,"%" PRIu64);break;
    case 10: SCALAR(float,"%.9g");break;
    case 11: SCALAR(double,"%.17g");break;
    default: return;
#undef SCALAR
    }
    value(out,number);value(out,"\n");
}
static int capture(const struct root *roots,unsigned count) {
    struct output out={0};
    for (unsigned i=0;i<count && !out.failed;i++) {
        size_t len=strlen(roots[i].name);
        if (len>=sizeof out.path) {out.failed=2;break;}
        memcpy(out.path,roots[i].name,len+1);
        render(&out,roots[i].type,roots[i].object,len,0);
    }
    if (out.failed==1) return 0;
    if (out.used && !transmit(out.packet,out.used)) return 0;
    return transmit(out.failed?"!":"",1);
}

static int exchange(int32_t site,uint32_t count,const uint64_t *values,unsigned nroots,const struct root *roots) {
    struct { uint32_t thread; int32_t site; uint64_t words[512]; } msg;
    msg.thread=worker; msg.site=site;
    if (count) memcpy(msg.words,values,count*8);
    size_t length=8+count*8;
    ssize_t n;
    do n=send(endpoint,&msg,length,MSG_NOSIGNAL); while (n<0 && errno==EINTR);
    if (n!=(ssize_t)length) return 0;
    char ack;
    do n=recv(endpoint,&ack,1,0); while (n<0 && errno==EINTR);
    if (n==1 && ack=='i' && site>0) {
        if (!capture(roots,nroots)) return 0;
        do n=recv(endpoint,&ack,1,0); while (n<0 && errno==EINTR);
    }
    return n==1 && ack=='c';
}
static void accept_local(void) {
    int fd=accept4(listener,NULL,NULL,SOCK_CLOEXEC);
    if (fd<0) return;
    struct ucred peer;
    socklen_t len=sizeof peer;
    if (getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&len) || peer.uid!=geteuid() ||
        endpoint>=0 || depth>512 || send(fd,"A",1,MSG_NOSIGNAL)!=1) {
        close(fd); return;
    }
    endpoint=fd;
    generation++;
}

// Serialize observations. For an opt-in attachment, transmit each thread's
// actual outstanding entries once, before reporting its next statement.
// A dropped connection must never terminate an independently started app.
void __clyth_cdb_live(int32_t site,uint32_t count,const uint64_t *values,unsigned nroots,const struct root *roots) {
    int saved=errno;
    pthread_once(&initialized,configure);
    if (listener<0 && endpoint<0) { errno=saved; return; }
    int entry=site<0 && count==UINT32_MAX;
    if (entry) count=0;
    if (count>512) { errno=saved; return; }
    pthread_mutex_lock(&channel);
    if (!worker) worker=++sequence;
    if (listener>=0) {
        struct pollfd incoming={listener,POLLIN,0};
        if (poll(&incoming,1,0)>0) accept_local();
        if (endpoint>=0 && observed!=generation) {
            observed=generation;
            if (depth>512) goto lost;
            for (unsigned i=0;i<depth;i++) if (!exchange(entries[i],0,NULL,0,NULL)) goto lost;
        }
    }
    if (endpoint>=0 && !exchange(site,count,values,nroots,roots)) {
lost:
        if (listener<0) _exit(125);
        close(endpoint); endpoint=-1;
    }
    if (listener>=0 && site<0) {
        if (entry) {
            if (depth<512) entries[depth]=site;
            depth++;
        } else if (depth) depth--;
    }
    pthread_mutex_unlock(&channel);
    errno=saved;
}

void __clyth_cdb_site(int32_t site,uint32_t count,const uint64_t *values) {
    __clyth_cdb_live(site,count,values,0,NULL);
}
