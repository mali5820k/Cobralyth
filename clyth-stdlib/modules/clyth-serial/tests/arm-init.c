// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Test-only PID 1 for a diskless Linux guest. Its /client is compiled Clyth.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pty.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>
#define CHECK(e) do{if(!(e)){fprintf(stderr,"failed at %d: %s (errno %d)\n",__LINE__,#e,errno);return 1;}}while(0)
static int status(pid_t pid){int value;if(pid<1||waitpid(pid,&value,0)<0||!WIFEXITED(value))return -1;return WEXITSTATUS(value);}
static int restored(int slave,const char *name,const struct termios *before){
    struct termios now={0};if(tcgetattr(slave,&now))return 0;
    int fresh=open(name,O_RDWR|O_NOCTTY);if(fresh<0)return 0;close(fresh);
    return before->c_iflag==now.c_iflag && before->c_oflag==now.c_oflag && before->c_lflag==now.c_lflag &&
       before->c_cflag==now.c_cflag && cfgetispeed(before)==cfgetispeed(&now) && cfgetospeed(before)==cfgetospeed(&now) &&
       !memcmp(before->c_cc,now.c_cc,NCCS);
}
static int test(const char *mode,const char *format,const char *flow,int expected){
    int m,s;char name[128];struct termios before={0};CHECK(!openpty(&m,&s,name,NULL,NULL));CHECK(!tcgetattr(s,&before));
    CHECK(fcntl(m,F_SETFD,FD_CLOEXEC)==0&&fcntl(s,F_SETFD,FD_CLOEXEC)==0);
    pid_t p=fork();if(!p){execl("/client","client",name,mode,format,flow,(char *)NULL);_exit(127);}CHECK(p>0);
    if(!strcmp(mode,"exchange")){
        unsigned char packet[4],wanted[4]={65,0,255,10};int got=0;
        while(got<4){struct pollfd px={m,POLLIN,0};CHECK(poll(&px,1,3000)==1);int n=read(m,packet+got,4-got);CHECK(n>0);got+=n;}
        CHECK(!memcmp(packet,wanted,4));int other=open(name,O_RDWR|O_NOCTTY);CHECK(other==-1&&errno==EBUSY);
        CHECK(write(m,packet,2)==2);usleep(5000);CHECK(write(m,packet+2,2)==2);
    }
    if(!strcmp(mode,"disconnect")){unsigned char v;CHECK(read(m,&v,1)==1&&v=='R');close(m);m=-1;}
    CHECK(status(p)==expected);
    if(m>=0){CHECK(restored(s,name,&before));close(m);}close(s);printf("SERIAL PASS %s %s %s\n",mode,format,flow);return 0;
}
static int tests(void){
    alarm(45);
    CHECK(!test("exchange","8N1","none",0));CHECK(!test("early","8N2","xonxoff",0));
    CHECK(!test("throw","8N1","none",8));CHECK(!test("timeout","8N1","none",0));
    CHECK(!test("disconnect","8N1","none",0));CHECK(!test("list","8N1","none",0));
    CHECK(!test("inexact","7E1","none",8));CHECK(!test("invalid","6O3","none",8));return 0;
}
int main(void){
    if(getpid()!=1)return 2;
    setvbuf(stdout,NULL,_IONBF,0);mkdir("/dev",0755);mkdir("/proc",0755);mkdir("/sys",0755);
    int ok=!mount("devtmpfs","/dev","devtmpfs",0,NULL) && !mount("proc","/proc","proc",0,NULL) && !mount("sysfs","/sys","sysfs",0,NULL);
    mkdir("/dev/pts",0755);ok=ok && !mount("devpts","/dev/pts","devpts",0,"mode=0620,ptmxmode=0666") && !chmod("/dev/ptmx",0666);
    struct utsname info;if(!uname(&info))printf("SERIAL KERNEL %s %s\n",info.release,info.machine);
    pid_t p=ok?fork():-1;
    if(!p){if(setgid(65534)||setuid(65534))_exit(127);_exit(tests());}
    printf("SERIAL FINAL %s\n",status(p)==0?"PASS":"FAIL");sync();reboot(RB_POWER_OFF);return 1;
}
