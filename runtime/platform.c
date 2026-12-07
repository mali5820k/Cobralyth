// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Provenance (rapidhash): RapidHash C byte-buffer entry
// See ExternalLicenses.json for revisions, original notices and license texts.
#define _GNU_SOURCE
// Trusted production ABI. All borrowed arguments remain caller-owned.
#include "platform.h"
#include "rapidhash.h"
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <signal.h>
#include <errno.h>

uint64_t clyth_nativeMonotonicNanos(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now)) {
        clyth_io_failed("monotonic clock unavailable");
        return 0;
    }
    return (uint64_t)now.tv_sec * UINT64_C(1000000000) + (uint64_t)now.tv_nsec;
}

uint64_t clyth_nativeRapidHash(const Text *text) {
    return rapidhash(text->bytes,(size_t)text->size);
}

int32_t clyth_emitUnsigned(uint64_t value) {
    if (printf("%" PRIu64,value)<0) return clyth_io_failed("unsigned output failed");
    return 0;
}

static FILE *open_path(const Text *path,const char *mode) {
    size_t len=(size_t)path->size;
    if (memchr(path->bytes,0,len)) {
        clyth_io_failed("embedded NUL in file path");
        return NULL;
    }
    char *native=malloc(len+1);
    if (!native) {clyth_io_failed("path allocation failed");return NULL;}
    memcpy(native,path->bytes,len);
    native[len]=0;
    FILE *file=fopen(native,mode);
    free(native);
    if (!file) clyth_io_failed("could not open file");
    return file;
}

int32_t clyth_nativeWriteFile(const Text *path,const Text *text) {
    FILE *file=open_path(path,"wb");
    if (!file) return 0;
    size_t count=fwrite(text->bytes,1,(size_t)text->size,file);
    int closed=fclose(file);
    if (count!=(size_t)text->size || closed!=0) return clyth_io_failed("file write failed");
    return text->size;
}

int32_t clyth_nativeReadFile(const Text *path,Vector *destination) {
    FILE *file=open_path(path,"rb");
    if (!file) return 0;
    Vector replacement={0};
    unsigned char buffer[4096];
    size_t size;
    while ((size=fread(buffer,1,sizeof buffer,file))!=0) {
        for (size_t i=0;i<size;i++) {
            v_push(&replacement,buffer[i]);
            if (clyth_failed()) goto failed;
        }
    }
    if (ferror(file)) {clyth_io_failed("file read failed"); goto failed;}
    if (fclose(file)!=0) {v_drop(&replacement);return clyth_io_failed("file close failed");}
    v_drop(destination);
    *destination=replacement;
    return destination->size;
failed:
    fclose(file);
    v_drop(&replacement);
    return 0;
}

#include <pthread.h>
typedef int32_t (*ScalarWorker)(int32_t);
typedef struct {
    const int32_t *input;
    int32_t *output;
    int32_t start, end;
    ScalarWorker apply;
    const char *failure;
} MapRange;
extern void clyth_worker_begin(void);
extern const char *clyth_worker_end(void);

static void *map_range(void *argument) {
    MapRange *range=argument;
    clyth_worker_begin();
    for (int32_t i=range->start;i<range->end;i++) {
        range->output[i]=range->apply(range->input[i]);
        if (clyth_failed()) break;
    }
    range->failure=clyth_worker_end();
    return NULL;
}

int32_t clyth_nativeMap(Vector *values,ScalarWorker apply,int32_t jobs) {
    if (jobs<=0) return clyth_io_failed("worker count must be positive");
    const int32_t size=values->size;
    if (!size) return 0;
    if (jobs>size) jobs=size;
    int32_t *result=malloc((size_t)size * sizeof *result);
    MapRange *ranges=calloc((size_t)jobs,sizeof *ranges);
    pthread_t *threads=calloc((size_t)jobs,sizeof *threads);
    const char *failure=NULL;
    int32_t launched=0;
    if (!result || !ranges || !threads) failure="parallel map allocation failed";
    while (!failure && launched<jobs) {
        int32_t i=launched;
        ranges[i]=(MapRange){values->data,result,(int32_t)((int64_t)i*size/jobs),
                            (int32_t)(((int64_t)i+1)*size/jobs),apply,NULL};
        if (pthread_create(&threads[i],NULL,map_range,&ranges[i])) failure="worker creation failed";
        else launched++;
    }
    for (int32_t i=0;i<launched;i++) {
        // A distinct successfully created joinable pthread is joined once.
        if (pthread_join(threads[i],NULL)!=0) abort();
        if (!failure && ranges[i].failure) failure=ranges[i].failure;
    }
    free(threads);
    free(ranges);
    if (failure) {free(result);return clyth_io_failed(failure);}
    free(values->data);
    *values=(Vector){result,size,size};
    return size;
}

// ABI of the compiler-owned dense uint8 specialization. Borrowed descriptors
// never escape a call. Each successful read commits its complete replacement.
typedef struct {
    uint8_t *data;
    int32_t size, capacity;
} ByteVector;

int32_t clyth_nativeReadBytes(const Text *path, ByteVector *dest) {
    FILE *file=open_path(path,"rb");
    if (!file) return 0;
    ByteVector next={0};
    uint8_t chunk[8192];
    size_t count;
    const char *failure=NULL;
    while ((count=fread(chunk,1,sizeof chunk,file))!=0) {
        if (count>(size_t)(INT32_MAX-next.size)) {failure="file exceeds byte vector capacity";break;}
        int32_t required=next.size+(int32_t)count;
        if (required>next.capacity) {
            int32_t capacity=next.capacity>INT32_MAX/2 ? INT32_MAX : next.capacity*2;
            if (capacity<required) capacity=required;
            uint8_t *data=realloc(next.data,(size_t)capacity);
            if (!data) {failure="file buffer allocation failed";break;}
            next.data=data;
            next.capacity=capacity;
        }
        memcpy(next.data+next.size,chunk,count);
        next.size=required;
    }
    if (ferror(file) && !failure) failure="file read failed";
    if (fclose(file)!=0 && !failure) failure="file close failed";
    if (failure) {free(next.data); return clyth_io_failed(failure);}
    free(dest->data);
    *dest=next;
    return dest->size;
}

int32_t clyth_nativeWriteBytes(const Text *path, const ByteVector *bytes) {
    FILE *file=open_path(path,"wb");
    if (!file) return 0;
    size_t count=bytes->size ? fwrite(bytes->data,1,(size_t)bytes->size,file) : 0;
    int closed=fclose(file);
    if (count!=(size_t)bytes->size || closed!=0) return clyth_io_failed("file write failed");
    return bytes->size;
}

uint64_t clyth_nativeHashBytes(const ByteVector *bytes, uint64_t seed) {
    return rapidhash_withSeed(bytes->size ? bytes->data : (const uint8_t *)"", (size_t)bytes->size, seed);
}

// The Clyth owner controls handle lifetime. Only the worker writes the result
// before publishing completion. pthread_join synchronizes result and error.
#include <stdatomic.h>
typedef struct {
    pthread_t thread;
    ScalarWorker apply;
    int32_t argument, value;
    const char *failure;
    atomic_bool finished;
    int joined;
} ClythThread;

static void *thread_entry(void *context) {
    ClythThread *task=context;
    clyth_worker_begin();
    task->value=task->apply(task->argument);
    task->failure=clyth_worker_end();
    atomic_store_explicit(&task->finished,1,memory_order_release);
    return NULL;
}

uint64_t clyth_thread_start(ScalarWorker apply,int32_t argument) {
    ClythThread *task=calloc(1,sizeof *task);
    if (!task) { clyth_io_failed("thread allocation failed"); return 0; }
    task->apply=apply;
    task->argument=argument;
    atomic_init(&task->finished,0);
    if (pthread_create(&task->thread,NULL,thread_entry,task)) {
        free(task); clyth_io_failed("worker creation failed"); return 0;
    }
    return (uintptr_t)task;
}

static void thread_wait(ClythThread *task) {
    if (!task->joined) {
        if (pthread_join(task->thread,NULL)!=0) abort();
        task->joined=1;
    }
}

int32_t clyth_thread_done(uint64_t handle) {
    ClythThread *task=(ClythThread *)(uintptr_t)handle;
    return task && atomic_load_explicit(&task->finished,memory_order_acquire);
}

int32_t clyth_thread_join(uint64_t handle) {
    ClythThread *task=(ClythThread *)(uintptr_t)handle;
    if (!task) return clyth_io_failed("join of released thread");
    thread_wait(task);
    if (task->failure) return clyth_io_failed(task->failure);
    return task->value;
}

void clyth_thread_release(uint64_t handle) {
    ClythThread *task=(ClythThread *)(uintptr_t)handle;
    if (task) { thread_wait(task); free(task); }
}

uint64_t clyth_file_open(const Text *path,const Text *mode) {
    static const char *const modes[]={"rb","wb","ab","r+b","w+b","a+b"};
    for (size_t i=0;i<sizeof modes/sizeof *modes;i++) {
        if ((size_t)mode->size==strlen(modes[i]) && !memcmp(mode->bytes,modes[i],(size_t)mode->size))
            return (uintptr_t)open_path(path,modes[i]);
    }
    clyth_io_failed("unsupported file mode");
    return 0;
}
static int valid_span(uint64_t handle,const ByteVector *v,int32_t at,int32_t n) {
    if (!handle) {clyth_io_failed("use of closed file");return 0;}
    if (at<0 || n<0 || at>v->size || n>v->size-at) {clyth_io_failed("file buffer range out of bounds");return 0;}
    return 1;
}
int32_t clyth_file_read(uint64_t handle,ByteVector *v,int32_t at,int32_t n) {
    if (!valid_span(handle,v,at,n) || n==0) return 0;
    FILE *file=(FILE *)(uintptr_t)handle;
    size_t count=fread(v->data+at,1,(size_t)n,file);
    if (count<(size_t)n && ferror(file)) return clyth_io_failed("file read failed");
    return (int32_t)count;
}
int32_t clyth_file_write(uint64_t handle,const ByteVector *v,int32_t at,int32_t n) {
    if (!valid_span(handle,v,at,n) || n==0) return 0;
    FILE *file=(FILE *)(uintptr_t)handle;
    if (fwrite(v->data+at,1,(size_t)n,file)!=(size_t)n) return clyth_io_failed("file write failed");
    return n;
}
int32_t clyth_file_flush(uint64_t handle) {
    if (!handle || fflush((FILE *)(uintptr_t)handle)) return clyth_io_failed("file flush failed");
    return 0;
}
int32_t clyth_file_close(uint64_t handle) {
    if (handle && fclose((FILE *)(uintptr_t)handle)) return clyth_io_failed("file close failed");
    return 0;
}
void clyth_file_dispose(uint64_t handle) {
    if (handle) fclose((FILE *)(uintptr_t)handle);
}

// Linux descriptor ABI used by the native Clyth event loop. All event-loop,
// scheduling and partial-write state lives in Clyth. The kernel sees bounded
// iovecs during sendmsg and numeric identifiers in the epoll interest list.
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/epoll.h>
#include <sys/socket.h>
#include <sys/uio.h>
#include <unistd.h>

static int close_error(int fd) {
    int error=errno;
    close(fd);
    return -error;
}
int32_t clyth_net_listen_ipv4(int32_t address,int32_t port) {
    if (port<0 || port>65535) return -EINVAL;
    int fd=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC|SOCK_NONBLOCK,0);
    if (fd<0) return -errno;
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(port),.sin_addr.s_addr=htonl((uint32_t)address)};
    int one=1;
    if (setsockopt(fd,SOL_SOCKET,SO_REUSEADDR,&one,sizeof one) ||
        setsockopt(fd,SOL_SOCKET,SO_REUSEPORT,&one,sizeof one) ||
        bind(fd,(struct sockaddr *)&addr,sizeof addr) || listen(fd,1024)) return close_error(fd);
    return fd;
}
int32_t clyth_net_listen(int32_t port) {
    return clyth_net_listen_ipv4(INADDR_LOOPBACK,port);
}
int32_t clyth_net_connect(int32_t port) {
    if (port<1 || port>65535) return -EINVAL;
    int fd=socket(AF_INET,SOCK_STREAM|SOCK_CLOEXEC,0);
    if (fd<0) return -errno;
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(port),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    int one=1;
    if (connect(fd,(struct sockaddr *)&addr,sizeof addr) || fcntl(fd,F_SETFL,O_NONBLOCK)<0 ||
        setsockopt(fd,IPPROTO_TCP,TCP_NODELAY,&one,sizeof one)) return close_error(fd);
    return fd;
}
int32_t clyth_net_port(int32_t fd) {
    struct sockaddr_in addr; socklen_t n=sizeof addr;
    if (getsockname(fd,(struct sockaddr *)&addr,&n)<0) return -errno;
    return ntohs(addr.sin_port);
}
int32_t clyth_net_accept(int32_t fd) {
    int peer=accept4(fd,NULL,NULL,SOCK_NONBLOCK|SOCK_CLOEXEC);
    if (peer<0) return -errno;
    int one=1;
    if (setsockopt(peer,IPPROTO_TCP,TCP_NODELAY,&one,sizeof one)) return close_error(peer);
    return peer;
}
int32_t clyth_net_close(int32_t fd) {
    if (fd<0) return 0;
    return close(fd)<0 ? -errno : 0;
}
static int net_span(const ByteVector *v,int32_t at,int32_t count) {
    return at>=0 && count>=0 && at<=v->size && count<=v->size-at;
}
int32_t clyth_net_read(int32_t fd,ByteVector *v,int32_t at,int32_t n) {
    if (!net_span(v,at,n)) return -EINVAL;
    ssize_t answer=recv(fd,n?v->data+at:NULL,(size_t)n,0);
    return answer<0 ? -errno : (int32_t)answer;
}
int32_t clyth_net_write(int32_t fd,const ByteVector *v,int32_t at,int32_t n) {
    if (!net_span(v,at,n)) return -EINVAL;
    ssize_t answer=send(fd,n?v->data+at:NULL,(size_t)n,MSG_NOSIGNAL);
    return answer<0 ? -errno : (int32_t)answer;
}
typedef struct { ByteVector **data; int32_t size,capacity; } ByteViews;
int32_t clyth_net_writev(int32_t fd,const ByteViews *buffers,const Vector *offsets,const Vector *lengths,int32_t first,int32_t count) {
    if (first<0 || count<0 || count>1024 || first>buffers->size || count>buffers->size-first ||
        offsets->size<first+count || lengths->size<first+count) return -EINVAL;
    struct iovec vec[1024];
    for (int32_t i=0;i<count;i++) {
        const ByteVector *buf=buffers->data[first+i];
        int32_t at=offsets->data[first+i], n=lengths->data[first+i];
        if (!net_span(buf,at,n)) return -EINVAL;
        vec[i]=(struct iovec){.iov_base=n?buf->data+at:NULL,.iov_len=(size_t)n};
    }
    struct msghdr msg={.msg_iov=vec,.msg_iovlen=(size_t)count};
    ssize_t answer=sendmsg(fd,&msg,MSG_NOSIGNAL);
    return answer<0 ? -errno : (int32_t)answer;
}
int32_t clyth_net_poll_open(void) {
    int fd=epoll_create1(EPOLL_CLOEXEC); return fd<0 ? -errno : fd;
}
int32_t clyth_net_poll_change(int32_t ep,int32_t op,int32_t fd,uint64_t token,int32_t mask) {
    struct epoll_event event={.events=(uint32_t)mask,.data.u64=token};
    int result=epoll_ctl(ep,op,fd,op==EPOLL_CTL_DEL?NULL:&event);
    return result<0 ? -errno : result;
}
typedef struct { uint64_t *data; int32_t size,capacity; } EventTokens;
int32_t clyth_net_poll_wait(int32_t ep,EventTokens *tokens,Vector *masks,int32_t timeout) {
    int limit=tokens->size<masks->size?tokens->size:masks->size;
    if (limit<=0) return -EINVAL;
    if (limit>256) limit=256;
    struct epoll_event events[256];
    int n=epoll_wait(ep,events,limit,timeout);
    if (n<0) return -errno;
    for (int i=0;i<n;i++) { tokens->data[i]=events[i].data.u64; masks->data[i]=(int32_t)events[i].events; }
    return n;
}

/* An async-signal-safe stop flag for event loops. Handlers are installed only
 * when the application requests cooperative termination. */
#include <stdatomic.h>
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "termination flag must be signal-safe");
static atomic_int termination_requested;
int32_t clyth_net_request_stop(void) {
    atomic_store_explicit(&termination_requested,1,memory_order_relaxed);
    return 0;
}
static void request_termination(int signo) { (void)signo; clyth_net_request_stop(); }
int32_t clyth_net_watch_termination(void) {
    struct sigaction action = {0}, old_term;
    action.sa_handler = request_termination;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGTERM, &action, &old_term) != 0) return -errno;
    if (sigaction(SIGINT, &action, NULL) != 0) {
        int err = errno;
        sigaction(SIGTERM, &old_term, NULL);
        return -err;
    }
    return 0;
}
int32_t clyth_net_termination_requested(void) {
    return atomic_load_explicit(&termination_requested,memory_order_relaxed);
}
