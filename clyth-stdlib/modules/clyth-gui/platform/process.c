// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#include "display.h"
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static bool channel(int p[2]) {
    if(pipe2(p,O_CLOEXEC)<0)return false;
    for(int i=0;i<2;i++) {
        int fd=fcntl(p[i],F_DUPFD_CLOEXEC,10);
        if(fd<0)return false;close(p[i]);p[i]=fd;
    }
    return true;
}
static pid_t spawn(char **argv,int read_fd,int write_fd,int frames,int events) {
    pid_t child=fork(); if(child!=0)return child;
    if(dup2(read_fd,0)<0 || dup2(write_fd,1)<0 ||
       (frames>=0 && (dup2(frames,3)<0 || dup2(events,4)<0)))_exit(126);
    execvp(argv[0],argv);perror(argv[0]);_exit(127);
}
static int join(pid_t child) {
    if(child<=0)return 1;
    int status;
    for(int i=0;i<160;i++) {
        pid_t got=waitpid(child,&status,WNOHANG);
        if(got==child)return WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
        if(got<0 && errno!=EINTR)return 1;
        if(i==100)kill(child,SIGTERM);
        struct timespec tick={0,10000000};nanosleep(&tick,NULL);
    }
    kill(child,SIGKILL);while(waitpid(child,&status,0)<0 && errno==EINTR){}
    return 1;
}
int main(int argc,char **argv) {
#ifdef CLYTH_SDK_GLX
    const char *backend="x11";
#else
    const char *backend=getenv("WAYLAND_DISPLAY")?"wayland":"x11";
#endif
    char *core=NULL;const char *atlas=NULL,*title="Clyth GUI",*snapshot=NULL;
    bool once=false,latest=false,fixed_scale=false;int scale=1;int i=1;
    for(;i<argc && strcmp(argv[i],"--");i+=2) {
        if(i+1>=argc)return 2;
        const char *opt=argv[i];char *val=argv[i+1];
        if(!strcmp(opt,"--core"))core=val;
        else if(!strcmp(opt,"--atlas"))atlas=val;
        else if(!strcmp(opt,"--backend"))backend=val;
        else if(!strcmp(opt,"--title"))title=val;
        else if(!strcmp(opt,"--snapshot"))snapshot=val;
        else if(!strcmp(opt,"--snapshot-latest")){snapshot=val;latest=true;}
        else if(!strcmp(opt,"--capture-once")){snapshot=val;once=true;}
        else if(!strcmp(opt,"--scale")){if(strlen(val)!=1||*val<'1'||*val>'4')return 2;
            scale=*val-'0';fixed_scale=true;}
        else return 2;
    }
#ifdef CLYTH_SDK_GLX
    if(!strcmp(backend,"sdk-x11") || !strcmp(backend,"auto"))backend="x11";
#else
    if(!strcmp(backend,"auto"))backend=getenv("WAYLAND_DISPLAY")?"wayland":"x11";
#endif
#ifdef CLYTH_SDK_SHM
    if(!strcmp(backend,"sdk-wayland"))backend="wayland";
#endif
    if(!core||!atlas||i+1>=argc||(strcmp(backend,"wayland")&&strcmp(backend,"x11"))) {
        fputs("usage: display --core GRAPHICS --atlas ATLAS [--backend x11|wayland] [--scale 1..4] [--title TITLE] [--snapshot FILE.ppm] -- APPLICATION [ARGS...]\n",stderr);
        return 2;
    }
    int app_input[2],app_output[2],core_input[2],core_output[2];
    if(!channel(app_input)||!channel(app_output)||!channel(core_input)||!channel(core_output)){perror("pipe");return 1;}
    pid_t app=spawn(argv+i+1,app_input[0],app_output[1],-1,-1);
    if(app<0) {perror("application spawn");return 1;}
    char *core_argv[]={core,(char *)title,NULL};
    pid_t renderer=spawn(core_argv,core_input[0],core_output[1],app_output[0],app_input[1]);
    close(app_input[0]);close(app_input[1]);close(app_output[0]);close(app_output[1]);
    close(core_input[0]);close(core_output[1]);
    signal(SIGPIPE,SIG_IGN);
    struct Bridge b={.to_core=core_input[1],.from_core=core_output[0],.snapshot=snapshot,
        .once=once,.latest=latest,.tracing=getenv("CLYTH_GPU_TRACE")!=NULL,.window={.w=1160,.h=760,.scale=scale,.fixed_scale=fixed_scale}};
#ifdef CLYTH_SDK_GLX
    int result=renderer<0 || strcmp(backend,"x11") ? 1 : run_x11(&b,title,atlas);
#elif defined(CLYTH_SDK_SHM)
    int result=renderer<0 || strcmp(backend,"wayland") ? 1 : run_wayland(&b,title,atlas);
#else
    int result=renderer<0?1:!strcmp(backend,"x11")?run_x11(&b,title,atlas):run_wayland(&b,title,atlas);
#endif
    close(core_input[1]);close(core_output[0]);
    int r=join(renderer),a=join(app);
    if(b.tracing||result||r||a)fprintf(stderr,"frames=%u platform=%d renderer=%d application=%d\n",b.draws,result,r,a);
    return result?result:r?r:a;
}
