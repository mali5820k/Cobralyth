#include <stdio.h>
#include <stdlib.h>
extern int clyth_fixture_main(void);
int main(int argc,char **argv) {
    long count=argc>1?strtol(argv[1],NULL,10):10000;
    for (long i=0;i<count;i++) {
        int status=clyth_fixture_main();
        if (status) {fprintf(stderr,"fixture failed on repetition %ld: %d\n",i,status);return status;}
    }
    return 0;
}
