// SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
// SPDX-License-Identifier: MIT
// Runs the pinned upstream scheduler unchanged. This is a behavioral oracle.
#include "h2o/http2_scheduler.h"

static h2o_http2_scheduler_openref_t refs[6];
static uint64_t digest=0;
static int chosen;

static int visit(h2o_http2_scheduler_openref_t *ref,int *active,void *context) {
    chosen=(int)(ref-refs)+1;
    digest=digest*131+(unsigned)chosen;
    *active=*(int *)context;
    return 1;
}
static void steps(h2o_http2_scheduler_node_t *root,int n,int active) {
    for (int i=0;i<n;i++)
        if (h2o_http2_scheduler_run(root,visit,&active)!=1) abort();
}
int main(void) {
    h2o_http2_scheduler_node_t root; h2o_http2_scheduler_init(&root);
    h2o_http2_scheduler_open(refs,&root,16,0);
    h2o_http2_scheduler_open(refs+1,&root,128,0);
    h2o_http2_scheduler_open(refs+2,&refs[0].node,32,0);
    h2o_http2_scheduler_open(refs+3,&root,257,0);
    for(int i=0;i<4;i++) h2o_http2_scheduler_activate(refs+i);
    steps(&root,1,0); if(chosen!=4) abort();
    steps(&root,256,1); h2o_http2_scheduler_deactivate(refs);
    steps(&root,144,1); h2o_http2_scheduler_rebind(refs, &refs[2].node,32,0);
    h2o_http2_scheduler_open(refs+4,&root,128,1);
    steps(&root,89,1); h2o_http2_scheduler_close(refs+4);
    h2o_http2_scheduler_relocate(refs+5,refs+1); steps(&root,80,1);
    h2o_http2_scheduler_close(refs); h2o_http2_scheduler_close(refs+2); h2o_http2_scheduler_close(refs+3);
    h2o_http2_scheduler_close(refs+5); h2o_http2_scheduler_dispose(&root);
    printf("%" PRIu64 "\n",digest);
}
