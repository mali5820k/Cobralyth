// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// POSIX operations for the Clyth transaction engine. The process retains
// the lock and removes its private staging directory if its client exits.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#define LIMIT (32u*1024u*1024u)
#ifdef CLYTHP_TLS
int pkg_tls_open(const char *,const char *);
int pkg_tls_read(uint8_t **,uint32_t *);
int pkg_tls_write(const uint8_t *,uint32_t);
void pkg_tls_close(void);
#endif
static int lockfd=-1;
static char stage[PATH_MAX];

static int transfer(int fd, void *data,size_t length,int writing) {
    unsigned char *p=data;
    while (length) {
        ssize_t n=writing?write(fd,p,length):read(fd,p,length);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return -1;
        p+=n; length-=(size_t)n;
    }
    return 0;
}
static int path_dirs(const char *name) {
    char path[PATH_MAX];
    if (strlen(name)>=sizeof path) return -1;
    strcpy(path,name);
    for (char *c=path+1;;++c) {
        if (*c!='/' && *c) continue;
        char old=*c; *c=0;
        if (mkdir(path,0755)<0 && errno!=EEXIST) return -1;
        if (!old) return 0;
        *c=old;
    }
}
// Resolve every component beneath an explicit caller-selected directory
// without following symlinks. Only the final component is returned by name.
static int member_parent(const char *root, char *name,int create,char **leaf) {
    if (!*name || *name=='/') { errno=EINVAL; return -1; }
    int fd=open(root,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) return -1;
    for (;;) {
        char *slash=strchr(name,'/'); if (slash) *slash=0;
        if (!*name || !strcmp(name,".") || !strcmp(name,"..")) { errno=EINVAL;break; }
        if (!slash) { *leaf=name;return fd; }
        if (create && mkdirat(fd,name,0755)<0 && errno!=EEXIST) break;
        int next=openat(fd,name,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        if (next<0) break;
        close(fd);fd=next;name=slash+1;
    }
    int saved=errno;close(fd);errno=saved;return -1;
}
static int read_regular(int fd,uint8_t **data,uint32_t *length,int mode_check) {
    struct stat st;
    if (fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size<0 ||
        st.st_size>LIMIT || (mode_check && (st.st_mode&0111))) return -1;
    uint32_t n=(uint32_t)st.st_size;
    *data=malloc(n?n:1);
    if (!*data || transfer(fd,*data,n,0)) return -1;
    uint8_t extra; ssize_t end=read(fd,&extra,1); if (end!=0) return -1;
    *length=n;return 0;
}
static int write_new(int fd,uint8_t *data,uint32_t size) {
    if (fd<0) return -1;
    int result=transfer(fd,data,size,1);
    if (fsync(fd)) result=-1;
    if (close(fd)) result=-1;
    return result;
}
static void remove_tree(int parent,const char *name) {
    int fd=openat(parent,name,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if (fd<0) { unlinkat(parent,name,0);return; }
    DIR *dir=fdopendir(fd); if (!dir) { close(fd);return; }
    struct dirent *item;
    while ((item=readdir(dir))) {
        if (strcmp(item->d_name,".") && strcmp(item->d_name,"..")) remove_tree(fd,item->d_name);
    }
    closedir(dir);unlinkat(parent,name,AT_REMOVEDIR);
}
static int bytes_result(const char *s,uint8_t **out,uint32_t *size) {
    *size=(uint32_t)strlen(s);*out=(uint8_t*)strdup(s);return *out?0:-1;
}
static int syscall_request(unsigned op,char *a,char *b,uint8_t *in,uint32_t n,uint8_t **out,uint32_t *size) {
    if (op==1 || op==2 || op==4 || op==13 || op==14 || op==19) { // scoped read, resource read, create, stat, notice alias
        char *leaf=NULL;int parent=member_parent(a,b,op==4,&leaf);
        if (parent<0) return op==13 && errno==ENOENT?2:-1;
        int r=-1;
        if (op==19) {
            struct stat st;
            if ((!mkdirat(parent,leaf,0755) || errno==EEXIST) &&
                !fstatat(parent,leaf,&st,AT_SYMLINK_NOFOLLOW) && S_ISDIR(st.st_mode)) r=0;
        } else if (op==13) {
            struct stat st;
            if (!fstatat(parent,leaf,&st,AT_SYMLINK_NOFOLLOW)) r=0;
            else if (errno==ENOENT) r=2;
        } else if (op==4) {
            r=write_new(openat(parent,leaf,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0644),in,n);
        } else if (op==14) {
            // Only the SDK convention of aliases to the manifest notice is supported.
            char link[PATH_MAX];ssize_t len=readlinkat(parent,leaf,link,sizeof link-1);
            if (len<0 && errno==EINVAL) r=0;
            else if (len>0) {
                link[len]=0;
                if (!strcmp(link,"sources.txt.licenses.json")) {
                    struct stat m,ref;
                    int root=open(a,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
                    if (root>=0) {
                        if (!fstatat(root,"sources.txt.licenses.json",&m,AT_SYMLINK_NOFOLLOW) && S_ISREG(m.st_mode) &&
                            !fstatat(parent,leaf,&ref,0) && m.st_ino==ref.st_ino && m.st_dev==ref.st_dev) r=2;
                        close(root);
                    }
                }
            }
        } else {
            int fd=openat(parent,leaf,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
            r=read_regular(fd,out,size,op==2);if (fd>=0) close(fd);
        }
        close(parent);return r;
    }
    if (op==3) { // user-selected lockfile read
        int fd=open(a,O_RDONLY|O_NONBLOCK|O_CLOEXEC);
        int r=read_regular(fd,out,size,0);if (fd>=0)close(fd);return r;
    }
    if (op==5) { // advisory writer lock, with private scratch under same filesystem
        if (lockfd>=0 || !*a || path_dirs(a)) return -1;
        char file[PATH_MAX];
        if (snprintf(file,sizeof file,"%s/.writer",a)>=(int)sizeof file) return -1;
        lockfd=open(file,O_CREAT|O_RDWR|O_NOFOLLOW|O_CLOEXEC,0600);
        if (lockfd<0 || flock(lockfd,LOCK_EX)) return -1;
        if (snprintf(stage,sizeof stage,"%s/.stage-XXXXXX",a)>=(int)sizeof stage) { stage[0]=0;return -1; }
        if (!mkdtemp(stage)) { stage[0]=0;return -1; }
        return bytes_result(stage,out,size);
    }
    if (op==6) { // atomic ordinary file write
        char tmp[PATH_MAX];if(snprintf(tmp,sizeof tmp,"%s.XXXXXX",a)>=(int)sizeof tmp)return -1;
        int fd=mkstemp(tmp);if(fd<0)return -1;
        if (write_new(fd,in,n) || rename(tmp,a)) { unlink(tmp);return -1; }
        return 0;
    }
    if (op==7) return *a?path_dirs(a):-1;
    if (op==8) return rename(a,b);
    if (op==9) { if (!stage[0])return -1;
        char file[PATH_MAX];if(snprintf(file,sizeof file,"%s/selection",stage)>=(int)sizeof file)return -1;
        if (symlink(a,file)<0)return -1;
        return rename(file,b);
    }
    if (op==10) { struct stat st;if (lstat(a,&st)<0)return errno==ENOENT?2:-1; return S_ISDIR(st.st_mode)?0:-1; }
    if (op==11) { const char *v=getenv("CLYTHP_REGISTRY");return bytes_result(v?v:"",out,size); }
    if (op==20) { // optional per-user source configuration
        const char *home=getenv("HOME");
        if (!home || !*home) return 2;
        char path[PATH_MAX];
        if (snprintf(path,sizeof path,"%s/.clythp.json",home)>=(int)sizeof path) return -1;
        int fd=open(path,O_RDONLY|O_NONBLOCK|O_CLOEXEC);
        if (fd<0) return errno==ENOENT?2:-1;
        int result=read_regular(fd,out,size,0);close(fd);return result;
    }
    if (op==21) { // canonical location of a user-selected local index
        char path[PATH_MAX];
        if (!realpath(a,path)) return -1;
        return bytes_result(path,out,size);
    }
    if (op==12) return link(a,b);
#ifdef CLYTHP_TLS
    if(op==15)return pkg_tls_open(a,b);
    if(op==16)return pkg_tls_write(in,n);
    if(op==17)return pkg_tls_read(out,size);
    if(op==18){pkg_tls_close();return 0;}
#else
    if(op==15)return 3;
#endif
    return -1;
}
static int serve(int req,int res) {
    uint32_t h[4];
    while (!transfer(req,h,sizeof h,0)) {
        if (h[1]>=PATH_MAX || h[2]>=PATH_MAX || h[3]>LIMIT) return -1;
        char a[PATH_MAX]={0},b[PATH_MAX]={0}; uint8_t *in=NULL,*out=NULL;uint32_t n=0;
        if (transfer(req,a,h[1],0) || transfer(req,b,h[2],0) || strlen(a)!=h[1] || strlen(b)!=h[2]) return -1;
        if (h[3]) {
            in=malloc(h[3]);
            if (!in || transfer(req,in,h[3],0)) {free(in);return -1;}
        }
        int result=syscall_request(h[0],a,b,in,h[3],&out,&n);
        uint32_t reply[2]={result<0?1u:(uint32_t)result,result<0?0u:n};
        free(in);
        int bad=transfer(res,reply,sizeof reply,1) || transfer(res,out,reply[1],1);free(out);
        if (bad)return -1;
    }
    return 0;
}
int main(int argc,char **argv) {
    (void)argc;
    int req[2],res[2];if(pipe2(req,O_CLOEXEC)||pipe2(res,O_CLOEXEC))return 1;
    char core[PATH_MAX];ssize_t len=readlink("/proc/self/exe",core,sizeof core-1);
    if(len<=0 || len>=(ssize_t)sizeof core-1)return 1;
    core[len]=0;char *slash=strrchr(core,'/');if(!slash || (size_t)(slash-core)+25>=sizeof core)return 1;
    strcpy(slash,"/../libexec/clythp-core");
    pid_t child=fork();
    if(child<0)return 1;
    if(!child) {
        int a=fcntl(req[1],F_DUPFD_CLOEXEC,10),b=fcntl(res[0],F_DUPFD_CLOEXEC,10);
        if(a<0 || b<0 || dup2(a,3)<0 || dup2(b,4)<0)_exit(1);
        execv(core,argv);_exit(127);
    }
    close(req[1]);close(res[0]);signal(SIGPIPE,SIG_IGN);
    int result=serve(req[0],res[1]);close(req[0]);close(res[1]);
    int status=0;
    while(waitpid(child,&status,0)<0) { if(errno!=EINTR)return 1; }
#ifdef CLYTHP_TLS
    pkg_tls_close();
#endif
    if(stage[0])remove_tree(AT_FDCWD,stage);
    if(lockfd>=0)close(lockfd);
    return !result && WIFEXITED(status)?WEXITSTATUS(status):1;
}
