// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Linux process and file-transaction adapter for an explicitly configured
// recorder. The adjacent native CDB tool performs all semantic verification.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

struct session { char verifier[PATH_MAX], recorder[PATH_MAX], original[PATH_MAX]; const char *output; };

static int receive(int fd,void *buf,size_t size) {
    char *p=buf;
    while (size) {
        ssize_t n=read(fd,p,size);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return 0;
        p+=n; size-=(size_t)n;
    }
    return 1;
}
static uint32_t number(const unsigned char *p) {
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static int wait_status(pid_t pid,int *status,int flags) {
    int result;
    do { result=waitpid(pid,status,flags); } while (result<0 && errno==EINTR);
    return result;
}
static int run(char *const argv[]) {
    pid_t pid=fork();
    if (pid<0) return 0;
    if (!pid) {
        // Only the GUI speaks the graphical protocol on its standard streams.
        int nullfd=open("/dev/null",O_RDONLY);
        if (nullfd<0 || dup2(nullfd,0)<0 || dup2(2,1)<0 || setpgid(0,0)<0) _exit(126);
        if (nullfd>2) close(nullfd);
        execv(argv[0],argv); _exit(127);
    }
    setpgid(pid,pid);
    struct timespec began,now,delay={0,20000000};
    int status=0;
    if (clock_gettime(CLOCK_MONOTONIC,&began)==0) {
        for (;;) {
            int result=wait_status(pid,&status,WNOHANG);
            if (result==pid) return WIFEXITED(status) && WEXITSTATUS(status)==0;
            if (result<0 || clock_gettime(CLOCK_MONOTONIC,&now)<0 || now.tv_sec-began.tv_sec>=60) break;
            nanosleep(&delay,NULL);
        }
    }
    kill(-pid,SIGKILL); kill(pid,SIGKILL); wait_status(pid,&status,0);
    return 0;
}
static int transact(const struct session *s,int mode,uint32_t step,char *value) {
    char stage[PATH_MAX],recording[PATH_MAX],index[16];
    const char *out=s->output;
    struct stat st;
    if (mode==2 && (!out || !*out)) return 4;
    if (mode==2 && lstat(out,&st)==0) return 1;
    // Stage beside the operator-selected output (or the original for exact replay).
    // Same-filesystem publication cannot replace an existing branch.
    const char *beside=out?out:s->original;
    const char *slash=strrchr(beside,'/');
    size_t len=slash?(size_t)(slash+1-beside):0;
    if (len>=sizeof(stage)) return 4;
    int n=snprintf(stage,sizeof(stage),"%.*s.cdb-session-XXXXXX",(int)len,beside);
    if (n<0 || (size_t)n>=sizeof(stage)-sizeof("/recording") || !mkdtemp(stage)) return 4;
    snprintf(recording,sizeof(recording),"%s/recording",stage);
    snprintf(index,sizeof(index),"%u",step);
    char *record[]={(char*)s->recorder,recording,mode==2?value:"",(char*)s->original,mode==2?index:NULL,NULL};
    char *compare[]={(char*)s->verifier,"diff",(char*)s->original,recording,NULL};
    char *branch[]={(char*)s->verifier,"verify-tape",(char*)s->original,index,value,recording,NULL};
    int result=2;
    if (run(record) && lstat(recording,&st)==0 && S_ISREG(st.st_mode) && st.st_size<=16*1024*1024) {
        result=3;
        if (run(mode==2?branch:compare)) {
            result=0;
            if (mode==2 && link(recording,out)<0) result=errno==EEXIST?1:4;
        }
    }
    unlink(recording); rmdir(stage); return result;
}
static int configure(int argc,char **argv,struct session *s) {
    // argv[1] is the independently selected graphical client, argv[2] the trace.
    if (argc<3 || !realpath(argv[2],s->original)) return 0;
    ssize_t n=readlink("/proc/self/exe",s->verifier,sizeof(s->verifier)-1);
    if (n<1 || (size_t)n>=sizeof(s->verifier)-1) return 0;
    s->verifier[n]=0; char *slash=strrchr(s->verifier,'/');
    if (!slash || sizeof(s->verifier)-(size_t)(slash-s->verifier)<sizeof("/cdb")) return 0;
    strcpy(slash,"/cdb");
    int i=3;
    if (i<argc && argv[i][0]!='-') i+=2;
    while (i<argc) {
        const char *key=argv[i++];
        if (!strcmp(key,"--native-capture") || !strcmp(key,"--light")) continue;
        if (i>=argc) return 0;
        const char *val=argv[i++];
        if (!strcmp(key,"--recorder")) {
            if (s->recorder[0] || !realpath(val,s->recorder) || access(s->recorder,X_OK)) return 0;
        } else if (!strcmp(key,"--output")) {
            if (s->output || !*val) return 0;
            s->output=val;
        } else if (!strcmp(key,"--source-map")) {
            if (i>=argc) return 0;
            ++i;
        } else if (strcmp(key,"--source") && strcmp(key,"--at")) return 0;
    }
    return s->recorder[0] && access(s->verifier,X_OK)==0;
}
int main(int argc,char **argv) {
    struct session s={0};
    if (!configure(argc,argv,&s)) {
        fputs("CDB: provide a recording, an executable --recorder and a unique --output for branching. Install cdb alongside its session host.\n",stderr);
        return 2;
    }
    int req[2],reply[2];
    if (pipe2(req,O_CLOEXEC)<0 || pipe2(reply,O_CLOEXEC)<0) return 1;
    char **client=calloc((size_t)argc+1,sizeof(*client)); if (!client) return 1;
    for (int i=1;i<argc;i++) client[i-1]=argv[i];
    client[argc-1]="--session-channel";
    pid_t child=fork();
    if (child<0) return 1;
    if (child==0) {
        // Copy above the well-known descriptors before remapping, including
        // when the parent was launched with pre-existing descriptors 8 or 9.
        int a=fcntl(reply[0],F_DUPFD_CLOEXEC,10),b=fcntl(req[1],F_DUPFD_CLOEXEC,10);
        if (a<0 || b<0 || dup2(a,8)<0 || dup2(b,9)<0) _exit(126);
        execv(client[0],client); _exit(127);
    }
    free(client); close(req[1]); close(reply[0]); signal(SIGPIPE,SIG_IGN);
    unsigned char header[12];
    while (receive(req[0],header,sizeof header)) {
        uint32_t mode=number(header),step=number(header+4),length=number(header+8);
        char value[4097]; if ((mode!=1 && mode!=2) || step>=262144 || length>4096 || !receive(req[0],value,length)) break;
        value[length]=0;
        unsigned char result=memchr(value,0,length)?4:(unsigned char)transact(&s,(int)mode,step,value);
        if (write(reply[1],&result,1)!=1) break;
    }
    close(req[0]); close(reply[1]); int status=0;
    if (wait_status(child,&status,0)!=child || !WIFEXITED(status)) return 1;
    return WEXITSTATUS(status);
}
