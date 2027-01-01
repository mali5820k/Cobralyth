// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Linux ELF and process adapter. Launch or connect to a consenting local debug program.
#define _GNU_SOURCE
#include <elf.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stddef.h>
#include <sys/un.h>
#include <limits.h>

extern int clyth_start(int,char **);
static volatile sig_atomic_t pause_requested;
static void pause_at_site(int sig) { (void)sig; pause_requested=1; }
static int load_exact(int fd, void *to, size_t n, uint64_t offset, uint64_t end) {
    return offset<=end && n<=end-offset && pread(fd,to,n,offset)==(ssize_t)n;
}
static int rich_types;
static char *source_map(int fd, size_t *size) {
    struct stat st;
    Elf64_Ehdr elf;
    if (fstat(fd,&st) || !S_ISREG(st.st_mode) ||
        !load_exact(fd,&elf,sizeof elf,0,st.st_size) ||
        memcmp(elf.e_ident,"\177ELF\2\1",6) || elf.e_shentsize!=sizeof(Elf64_Shdr) ||
        elf.e_shstrndx>=elf.e_shnum) return NULL;
    size_t len=elf.e_shnum*sizeof(Elf64_Shdr);
    Elf64_Shdr *table=malloc(len);
    char *names=NULL,*data=NULL;
    if (!table || !load_exact(fd,table,len,elf.e_shoff,st.st_size)) goto done;
    Elf64_Shdr strings=table[elf.e_shstrndx];
    if (strings.sh_size>1048576 || !(names=malloc(strings.sh_size)) ||
        !load_exact(fd,names,strings.sh_size,strings.sh_offset,st.st_size)) goto done;
    for (unsigned i=0;i<elf.e_shnum;i++) {
        uint64_t key=table[i].sh_name;
        if (key+sizeof ".clyth.types"<=strings.sh_size &&
            !memcmp(names+key,".clyth.types",sizeof ".clyth.types")) rich_types=1;
    }
    for (unsigned i=0;i<elf.e_shnum;i++) {
        Elf64_Shdr sec=table[i];
        if (sec.sh_name+sizeof ".clyth.cdb">strings.sh_size ||
            memcmp(names+sec.sh_name,".clyth.cdb",sizeof ".clyth.cdb")) continue;
        if (sec.sh_flags & SHF_ALLOC || sec.sh_size<8 || sec.sh_size>8388608 ||
            !(data=malloc(sec.sh_size))) break;
        if (!load_exact(fd,data,sec.sh_size,sec.sh_offset,st.st_size) ||
            memcmp(data,"CDBR2\n",6) || data[sec.sh_size-1]!='\n') {
            free(data); data=NULL;
        } else *size=sec.sh_size;
        break;
    }
done:
    free(table); free(names); return data;
}

static int send_bytes(int fd,const char *data,size_t n) {
    while (n) {
        ssize_t k=write(fd,data,n);
        if (k<0 && errno==EINTR) continue;
        if (k<=0) return 0;
        data+=k; n-=k;
    }
    return 1;
}
static int request(int fd) {
    char c;
    ssize_t k;
    do k=read(fd,&c,1); while(k<0 && errno==EINTR);
    return k==1 && c=='c';
}
// Cache one expanded observation only while the prompt is stopped.
// No addresses enter the client. Neither the capture nor queries are
// appended to the replay file or used to resume a different thread.
static int paused_commands(int fd,int commands,int events,pid_t child) {
    char c,path[2049];
    size_t capacity=0, used=0;
    char *data=NULL;
    int ok=0,partial=0;
    if (rich_types) {
        if (send(fd,"i",1,MSG_NOSIGNAL)!=1) goto done;
        for (;;) {
            char chunk[16384];
            ssize_t n=recv(fd,chunk,sizeof chunk,MSG_TRUNC);
            if (n<0 && errno==EINTR) continue;
            if (n<1 || (size_t)n>sizeof chunk) goto done;
            if (n==1 && (!chunk[0] || chunk[0]=='!')) {partial=chunk[0]!=0;break;}
            if (used+n>16u*1024*1024) goto done;
            if (used+n>capacity) {
                capacity=capacity?capacity*2:sizeof chunk;
                char *next=realloc(data,capacity);
                if (!next) goto done;
                data=next;
            }
            for (ssize_t i=0;i<n;i++)
                if (chunk[i]!='\n' && (chunk[i]<32 || chunk[i]>126)) goto done;
            memcpy(data+used,chunk,n);used+=n;
        }
    }
    if (child) {
            if(kill(child,SIGSTOP)) goto done;
            siginfo_t info={0};
            int result;
            do result=waitid(P_PID,child,&info,WSTOPPED|WEXITED|WNOWAIT); while(result<0 && errno==EINTR);
            if(result || info.si_code!=CLD_STOPPED) goto done;
            // Consume the stop, never an exit (the final reap owns that).
            do result=waitid(P_PID,child,&info,WSTOPPED); while(result<0 && errno==EINTR);
            if(result) goto done;
    }
    if (!send_bytes(events,"S\n",2)) goto done;
    for (;;) {
        ssize_t n;
        do n=read(commands,&c,1); while(n<0 && errno==EINTR);
        if (n!=1) goto done;
        if (c=='c') {ok=1;break;}
        if (c!='i') goto done;
        size_t size=0;
        while (size<sizeof path) {
            do n=read(commands,&c,1); while(n<0 && errno==EINTR);
            if (n!=1) goto done;
            if (c=='\n') break;
            path[size++]=c;
        }
        if (size==sizeof path) goto done;
        int found=0;
        for (size_t at=0;at<used;) {
            char *row=data+at,*end=memchr(row,'\n',used-at);
            if (!end) break;
            size_t len=end-row;
            if (len>size && !memcmp(row,path,size) &&
                    (row[size]==' ' || row[size]=='.' || row[size]=='[')) {
                found=1;
                while (len) {
                    size_t part=len>8192?8192:len;
                    if (!send_bytes(events,part<len?"+":"=",1) ||
                        !send_bytes(events,row,part) || !send_bytes(events,"\n",1)) goto done;
                    row+=part;len-=part;
                }
            }
            at=(size_t)(end-data)+1;
        }
        if (!send_bytes(events,partial?"!\n":found?".\n":"?\n",2)) goto done;
    }
done:
    free(data);return ok;
}
static int reap(pid_t pid) {
    int status;
    while (waitpid(pid,&status,0)<0) if (errno!=EINTR) return 126;
    return WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
}
static int join_debugger(pid_t target,int binary) {
    struct sockaddr_un address={.sun_family=AF_UNIX};
    int len=snprintf(address.sun_path+1,sizeof address.sun_path-1,"clyth.cdb.%d",target);
    int fd=socket(AF_UNIX,SOCK_SEQPACKET|SOCK_CLOEXEC,0);
    struct ucred peer;
    socklen_t size=sizeof peer;
    struct stat opened,current;
    char exe[64],ok;
    snprintf(exe,sizeof exe,"/proc/%d/exe",target);
    struct pollfd p={fd,POLLIN,0};
    if (fd>=0 && !connect(fd,(struct sockaddr *)&address,offsetof(struct sockaddr_un,sun_path)+1+len)
        && !getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&peer,&size)
        && peer.uid==geteuid() && peer.pid==target && !fstat(binary,&opened) && !stat(exe,&current)
        && opened.st_ino==current.st_ino && opened.st_dev==current.st_dev
        && poll(&p,1,5000)>0 && recv(fd,&ok,1,0)==1 && ok=='A') return fd;
    if (fd>=0) close(fd);
    fprintf(stderr,"cdb: attach unavailable. Start your --debug program with CLYTH_CDB_ATTACH=1. It must reach a stop within five seconds and have no other debugger.\n");
    return -1;
}
static int supervise(int binary,char **args,int commands,int events,const char *path,pid_t target) {
    size_t size=0;
    char *map=source_map(binary,&size);
    if (!map) {fprintf(stderr,"cdb: no embedded stop map. Use clyth build --debug SOURCE -o PROGRAM.\n");return 2;}
    int record=-1, pair[2], rc=1;
    if (!send_bytes(events,map,size) || !request(commands)) {free(map); return 0;}
    if (path) {
        record=open(path,O_CREAT|O_WRONLY|O_EXCL|O_CLOEXEC,0600);
        if(record<0 || !send_bytes(record,map,size)) {
            perror("cdb: cannot create recording");free(map);return 2;
        }
    }
    free(map);
    pause_requested=0;
    pid_t pid=0;
    if (target) {
        pair[0]=join_debugger(target,binary);
        if (pair[0]<0) {send_bytes(events,"Z unavailable\n",14);return 2;}
        goto connected;
    }
    if (socketpair(AF_UNIX,SOCK_SEQPACKET,0,pair)) {perror("cdb: channel");return 2;}
    int type=0;
    socklen_t bytes=sizeof type;
    if(getsockopt(pair[1],SOL_SOCKET,SO_TYPE,&type,&bytes) || type!=SOCK_SEQPACKET) {
        fprintf(stderr,"cdb: private child socket unavailable. Application has not started.\n");
        return 2;
    }
    pid_t host=getpid(); pid=fork();
    if (pid<0) {perror("cdb: start");return 2;}
    if (!pid) {
        prctl(PR_SET_PDEATHSIG,SIGKILL);
        if (getppid()!=host) _exit(125);
        close(pair[0]);close(commands);close(events);
        signal(SIGPIPE,SIG_DFL);
        signal(SIGINT,SIG_IGN);
        char fd[32]; snprintf(fd,sizeof fd,"%d",pair[1]);
        if (setenv("CLYTH_CDB_CHANNEL",fd,1)) _exit(126);
        int input=open("/dev/null",O_RDONLY);
        if (input<0 || dup2(input,0)<0) _exit(126);
        close(input);
        fexecve(binary,args,environ);
        perror("cdb: execute");_exit(126);
    }
    close(pair[1]);
connected: ;
    char row[64+21*512];
    int seen=0;
    for (;;) {
        struct pollfd p[2]={{pair[0],POLLIN,0},{commands,POLLIN,0}};
        if (poll(p,2,-1)<0) {if(errno==EINTR) continue;goto failed;}
        if (p[1].revents) goto stopped;
        struct {uint32_t tid;int32_t line;uint64_t words[512];} msg;
        ssize_t n=recv(pair[0],&msg,sizeof msg,MSG_TRUNC);
        if (n<0 && errno==EINTR) continue;
        if (!n) break;
        if (n<8 || n>(ssize_t)sizeof msg || n%8 || !msg.tid || !msg.line) goto failed;
        seen=1;
        int pause=msg.line>0 && pause_requested;
        if(pause) pause_requested=0;
        int len=snprintf(row,sizeof row,"%c %u %d",pause?'P':'R',msg.tid,msg.line);
        for(int i=0;i<n/8-1;i++)
            len+=snprintf(row+len,sizeof row-len," %" PRIu64,msg.words[i]);
        row[len++]='\n';
        if (record>=0 && !send_bytes(record,row,len)) goto failed;
        if (!send_bytes(events,row,len)) goto stopped;
        // The UI requests a group stop only when the user will inspect a site.
        // Never store transport acknowledgements in the replay stream.
        char command;
        do n=read(commands,&command,1); while(n<0 && errno==EINTR);
        if(n!=1) goto stopped;
        if(command=='p') {
            if (!paused_commands(pair[0],commands,events,target?0:pid)) goto stopped;
            if (!target && kill(pid,SIGCONT)) goto failed;
        } else if(command!='c') goto stopped;
        if (send(pair[0],"c",1,MSG_NOSIGNAL)!=1) goto failed;
    }
    if (target) {
        send_bytes(events,"Z detached\n",11);
        goto stopped;
    }
    rc=reap(pid);
    if (!seen) {fprintf(stderr,"cdb: no native events (status %d)\n",rc);return 2;}
    int len=snprintf(row,sizeof row,"X %d\n",rc);
    if (record>=0 && (!send_bytes(record,row,len) || close(record))) {perror("cdb: recording");return 2;}
    send_bytes(events,row,len);
    close(pair[0]);
    return 0;
failed:
    fprintf(stderr,"cdb: interrupted transport or recording error\n");
    rc=2;
    goto cancel;
stopped:
    rc=0;
cancel:
    close(pair[0]);
    if (!target) {kill(pid,SIGKILL);reap(pid);}
    if(record>=0) { if(rc==0) send_bytes(record,"Z stop\n",7); close(record); }
    return rc;
}

int main(int argc,char **argv) {
    setvbuf(stdout,NULL,_IONBF,0);
    int i=1,tui=0;
    const char *record=NULL;
    while(i<argc) {
        if(!strcmp(argv[i],"--record")) {
            if(record || ++i>=argc || !*argv[i]) goto usage;
            record=argv[i++];
        } else if(!strcmp(argv[i],"--tui")) {tui=1;i++;}
        else break;
    }
    int attaching=i<argc && !strcmp(argv[i],"attach");
    if(!attaching && (i>=argc || strcmp(argv[i],"run"))) {
        if(tui && !record && i+2==argc && !strcmp(argv[i],"replay")) {
            char *reader[]={argv[0],"__replay_tui",argv[i+1],NULL};
            return clyth_start(3,reader);
        }
        if(record || tui || (i<argc && !strncmp(argv[i],"__",2))) goto usage;
        return clyth_start(argc,argv);
    }
    if(++i>=argc) goto usage;
    pid_t target=0;
    char exe[64];
    if (attaching) {
        if (i+1!=argc || !*argv[i] || strspn(argv[i],"0123456789")!=strlen(argv[i])) goto usage;
        long requested=strtol(argv[i],NULL,10);
        if (requested<1 || requested>INT_MAX) goto usage;
        target=(pid_t)requested;
        snprintf(exe,sizeof exe,"/proc/%d/exe",target);
    }
    int binary=open(target?exe:argv[i],O_RDONLY|O_CLOEXEC|O_NONBLOCK);
    if(binary<0) {perror("cdb: open program");return 2;}
    int cmd[2],evt[2];
    if(pipe(cmd)||pipe(evt)) {perror("cdb: pipe");return 2;}
    signal(SIGPIPE,SIG_IGN);
    struct sigaction action={.sa_handler=pause_at_site,.sa_flags=SA_RESTART};
    sigaction(SIGINT,&action,NULL);
    pid_t front=fork();
    if(front<0) {perror("cdb: start console");return 2;}
    if(!front) {
        close(binary);close(cmd[0]);close(evt[1]);
        char in[64],out[64];
        snprintf(in,sizeof in,"/proc/self/fd/%d",evt[0]);
        snprintf(out,sizeof out,"/proc/self/fd/%d",cmd[1]);
        char *user[]={argv[0],"__console",in,out,target?(record?"attach-record":"attach"):(record?"record":"live"),tui?"tui":"cli",NULL};

        return clyth_start(6,user);
    }
    close(cmd[1]);close(evt[0]);
    int rc=supervise(binary,argv+i,cmd[0],evt[1],record,target);
    close(binary);close(cmd[0]);close(evt[1]);
    int result=reap(front);
    return rc?rc:result;
usage:
    fprintf(stderr,"Usage: cdb [--record FILE] [--tui] run PROGRAM [ARG ...]\n       cdb [--record FILE] [--tui] attach PID\n");
    return 2;
}
