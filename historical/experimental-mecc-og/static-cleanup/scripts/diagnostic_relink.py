#!/usr/bin/env python3
"""Read-only shutdown attribution in a separate diagnostic executable.
The checked-in runtime is never edited. This is NOT production transport.
"""
import argparse,json,subprocess
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--zig',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.parent.mkdir(parents=True,exist_ok=True)
src=a.output.with_suffix('.c');obj=a.output.with_suffix('.o')
body=r'''
#define og_bind_borrow diagnostic_original_bind
#define clyth_estate_store diagnostic_original_store
#define clyth_estate_foreign_acquire diagnostic_original_acquire
#define clyth_estate_copy diagnostic_original_copy
#define clyth_estate_copy_init diagnostic_original_copy_init
#include RUNTIME_PATH
#undef og_bind_borrow
#undef clyth_estate_store
#undef clyth_estate_foreign_acquire
#undef clyth_estate_copy
#undef clyth_estate_copy_init
struct DiagnosticSite {void *slot,*site;struct DiagnosticSite *next;};
static struct DiagnosticSite *diagnostic_sites[8192];
static void diagnostic_note(void *slot,void *site){if(!slot)return;size_t h=og_bucket(slot);struct DiagnosticSite *n=diagnostic_sites[h];while(n&&n->slot!=slot)n=n->next;if(!n){n=calloc(1,sizeof(*n));n->slot=slot;n->next=diagnostic_sites[h];diagnostic_sites[h]=n;}n->site=site;}
static void *diagnostic_site(void *slot){struct DiagnosticSite *n=diagnostic_sites[og_bucket(slot)];while(n&&n->slot!=slot)n=n->next;return n?n->site:NULL;}
void og_bind_borrow(void *o,void *s,void *t){diagnostic_note(s,__builtin_return_address(0));diagnostic_original_bind(o,s,t);}
void clyth_estate_store(void *o,void *s,void *t){diagnostic_note(s,__builtin_return_address(0));diagnostic_original_store(o,s,t);}
void *clyth_estate_foreign_acquire(void *p){void *token=diagnostic_original_acquire(p);diagnostic_note(token,__builtin_return_address(0));return token;}
void clyth_estate_copy(void *o,void *s,void *t){diagnostic_note(s,__builtin_return_address(0));diagnostic_original_copy(o,s,t);}
void clyth_estate_copy_init(void *o,void *s,void *t){diagnostic_note(s,__builtin_return_address(0));diagnostic_original_copy_init(o,s,t);}

struct DiagnosticAllocation {void *base,*site;size_t size;bool live;struct DiagnosticAllocation *next;};
static struct DiagnosticAllocation *diagnostic_allocations[8192];
static void diagnostic_allocation(void *base,size_t size,void *site){if(!base)return;size_t h=og_bucket(base);struct DiagnosticAllocation *n=diagnostic_allocations[h];while(n&&n->base!=base)n=n->next;if(!n){n=calloc(1,sizeof(*n));n->base=base;n->next=diagnostic_allocations[h];diagnostic_allocations[h]=n;}n->size=size;n->site=site;n->live=true;}
void *diagnostic_calloc(size_t n,size_t s){void *p=calloc(n,s);diagnostic_allocation(p,n*s,__builtin_return_address(0));return p;}
void *diagnostic_malloc(size_t s){void *p=malloc(s);diagnostic_allocation(p,s,__builtin_return_address(0));return p;}
void diagnostic_free(void *p){if(p){struct DiagnosticAllocation *n=diagnostic_allocations[og_bucket(p)];while(n&&n->base!=p)n=n->next;if(n)n->live=false;}free(p);}
static void diagnostic_allocation_site(void *slot){for(size_t h=0;h<8192;h++)for(struct DiagnosticAllocation *n=diagnostic_allocations[h];n;n=n->next)if(n->live&&(uintptr_t)slot>=(uintptr_t)n->base&&(uintptr_t)slot<(uintptr_t)n->base+n->size){fprintf(stderr,"OG_DIAG_BACKING %p %p %zu %p %zu\n",slot,n->base,n->size,n->site,(size_t)((uintptr_t)slot-(uintptr_t)n->base));return;}}
static void diagnostic_dump(void){
 for(size_t h=0;h<OG_BUCKETS;h++)for(OGEntity *e=og_entities[h];e;e=e->hash_next){
  struct DiagnosticAllocation *a=diagnostic_allocations[og_bucket(e->pointer)];while(a&&a->base!=e->pointer)a=a->next;if(a)fprintf(stderr,"OG_DIAG_ORIGIN %p %p %zu\n",e->pointer,a->site,a->size);
  fprintf(stderr,"OG_DIAG_ENTITY %p %p %llu %p %d\n",e->pointer,(void*)e->destroy,(unsigned long long)e->region->generation,e->owner?e->owner->pointer:NULL,e->destructor_done);
  for(OGGuard *g=e->incoming;g;g=g->target_next){if(!g->source)diagnostic_allocation_site(g->slot);if(!g->source||g->source->region!=e->region)fprintf(stderr,"OG_DIAG_GUARD %p %p %llu %llu %p %p %d\n",e->pointer,g->source?g->source->pointer:NULL,(unsigned long long)e->region->generation,(unsigned long long)(g->source?g->source->region->generation:0),g->slot,diagnostic_site(g->slot?g->slot:(void*)g->token),g->foreign);}
 }
}
__attribute__((constructor)) static void diagnostic_init(void){atexit(diagnostic_dump);}
'''
src.write_text(body.replace('RUNTIME_PATH',json.dumps(str((a.build/'clyth_mecc_runtime.c').resolve()))))
cc=[str(a.zig),'cc','-target','x86_64-linux-musl','-O2','-fno-omit-frame-pointer','-fno-sanitize=all']
subprocess.run(cc+['-c',str(src),'-o',str(obj)],check=True)
units=sorted(a.build.glob('unit-*.o'),key=lambda x:int(x.stem.split('-')[1]));wrapped=[]
for i,unit in enumerate(units):
 target=a.output.parent/(a.output.name+'-unit-'+str(i)+'.o');subprocess.run(['objcopy','--redefine-sym=calloc=diagnostic_calloc','--redefine-sym=malloc=diagnostic_malloc','--redefine-sym=free=diagnostic_free',str(unit),str(target)],check=True);wrapped.append(target)
objects=wrapped+sorted(a.build.glob('native-*/*.o'))+[a.build/'clyth_exception_runtime.o',obj]
subprocess.run(cc+['-o',str(a.output)]+list(map(str,objects)),check=True)
print(json.dumps(dict(output=str(a.output),objects=len(objects),runtimeSourceModified=False,scope='separate diagnostic relink only')))
