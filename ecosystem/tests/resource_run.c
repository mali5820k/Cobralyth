// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
#define _GNU_SOURCE
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char **argv){if(argc<2)return 2;pid_t p=fork();if(p<0)return 2;if(!p){execvp(argv[1],argv+1);perror("execvp");_exit(127);}int status;struct rusage r;if(wait4(p,&status,0,&r)<0)return 2;fprintf(stderr,"__RESOURCE__ %.6f %.6f %ld\n",r.ru_utime.tv_sec+r.ru_utime.tv_usec/1e6,r.ru_stime.tv_sec+r.ru_stime.tv_usec/1e6,r.ru_maxrss);return WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);}
