#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "cc.h"
#include "rapidhash.h"
#define CC_HASH int64_t, { return rapidhash_withSeed(&val, sizeof val, 0); }
#include "cc.h"
#define CC_LOAD int64_t, 0.75
#include "cc.h"
typedef struct { uint32_t length; uint8_t data[]; } *textkey;
#define CC_HASH textkey, { return rapidhash_withSeed(val->data,val->length,0); }
#include "cc.h"
#define CC_CMPR textkey, { size_t n=val_1->length<val_2->length?val_1->length:val_2->length; int c=memcmp(val_1->data,val_2->data,n); return c?c:(val_1->length>val_2->length)-(val_1->length<val_2->length); }
#include "cc.h"
#define CC_DTOR textkey, { free(val); }
#include "cc.h"
#define CC_LOAD textkey, 0.75
#include "cc.h"
enum { N = 16384 };
static int key(int i) { return (i * 40503) & (N-1); }
static uint64_t now(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) abort();
    return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;
}
static void sample(const char *name,uint64_t start,int count,int64_t sum) {
    uint64_t end=now();
    printf("%s %llu %d %lld\n",name,(unsigned long long)(end-start),count,(long long)sum);
}
#define CHECK(op) do { if (!(op)) abort(); } while (0)
static void bench_strings(void);
static void bench_records(void);
int main(void) {
    vec(int64_t) v; init(&v);
    uint64_t t=now();
    for(int i=0;i<N;i++) CHECK(push(&v,key(i)));
    sample("vector.growth",t,N,size(&v));
    vec(int64_t) vector_copy; t=now(); CHECK(init_clone(&vector_copy,&v));
    sample("vector.copy",t,N,size(&vector_copy)); CHECK(*get(&vector_copy,17)==key(17));
    int64_t sum=0; t=now();
    for(int i=0;i<N;i++) sum+=*get(&v,key(i));
    sample("vector.lookup",t,N,sum);
    sum=0; t=now(); for_each(&v,value) sum+=*value;
    sample("vector.iterate",t,N,sum);
    sum=0; t=now();
    for(int i=N;i>0;) { --i; sum+=*get(&v,i); erase(&v,i); }
    sample("vector.erase",t,N,sum);
    vec(int64_t) reserved; init(&reserved); CHECK(reserve(&reserved,N)); t=now();
    for(int i=0;i<N;i++) CHECK(push(&reserved,key(i)));
    sample("vector.insert",t,N,size(&reserved));
    list(int64_t) nodes; init(&nodes); t=now();
    for(int i=0;i<N;i++) CHECK(push(&nodes,key(i)));
    sample("list.insert",t,N,size(&nodes));
    list(int64_t) list_copy; t=now(); CHECK(init_clone(&list_copy,&nodes));
    sample("list.copy",t,N,size(&list_copy)); CHECK(*first(&list_copy)==key(0));
    sum=0; t=now();
    for(int i=0;i<256;i++) {
        int k=key(i); int64_t *it;
        if(k<N/2) {it=first(&nodes);for(int j=0;j<k;j++) it=next(&nodes,it);}
        else {it=last(&nodes);for(int j=N-1;j>k;j--) it=prev(&nodes,it);}
        sum+=*it;
    }
    sample("list.lookup",t,256,sum);
    sum=0; t=now(); for_each(&nodes,value) sum+=*value;
    sample("list.iterate",t,N,sum);
    sum=0; t=now(); vec(int64_t) sequence; init(&sequence); CHECK(reserve(&sequence,N));
    for_each(&nodes,value) CHECK(push(&sequence,*value));
    for_each(&sequence,value) sum+=*value;
    sample("list.snapshot_iterate",t,N,sum);
    sum=0; t=now();
    for(int i=0;i<N;i++) {if(size(&nodes)){erase(&nodes,first(&nodes));sum++;}}
    sample("list.erase",t,N,sum);
    map(int64_t,int64_t) m; init(&m); t=now();
    for(int i=0;i<N;i++) CHECK(insert(&m,key(i),i));
    sample("map.growth",t,N,size(&m));
    map(int64_t,int64_t) map_copy; t=now(); CHECK(init_clone(&map_copy,&m));
    sample("map.copy",t,N,size(&map_copy)); CHECK(*get(&map_copy,key(17))==17);
    sum=0; t=now(); for(int i=0;i<N;i++) sum+=*get(&m,key(i));
    sample("map.lookup",t,N,sum);
    sum=0; t=now(); for_each(&m,k,value) { (void)k; sum+=*value; }
    sample("map.iterate",t,N,sum);
    sum=0; t=now(); vec(int64_t) mv; init(&mv); CHECK(reserve(&mv,N));
    for_each(&m,k,value) { (void)k; CHECK(push(&mv,*value)); }
    for_each(&mv,value) sum+=*value;
    sample("map.snapshot_iterate",t,N,sum);
    sum=0; t=now(); for(int i=0;i<N;i++) sum+=erase(&m,key(i));
    sample("map.erase",t,N,sum);
    CHECK(reserve(&m,N)); t=now(); for(int i=0;i<N;i++) CHECK(insert(&m,key(i),i));
    sample("map.insert",t,N,size(&m));
    set(int64_t) s; init(&s); t=now(); for(int i=0;i<N;i++) CHECK(insert(&s,key(i)));
    sample("set.growth",t,N,size(&s));
    set(int64_t) set_copy; t=now(); CHECK(init_clone(&set_copy,&s));
    sample("set.copy",t,N,size(&set_copy)); CHECK(get(&set_copy,key(17))!=NULL);
    sum=0; t=now(); for(int i=0;i<N;i++) sum+=get(&s,key(i))!=NULL;
    sample("set.lookup",t,N,sum);
    sum=0; t=now(); for_each(&s,value) sum+=*value;
    sample("set.iterate",t,N,sum);
    sum=0; t=now(); vec(int64_t) sv; init(&sv); CHECK(reserve(&sv,N));
    for_each(&s,value) CHECK(push(&sv,*value));
    for_each(&sv,value) sum+=*value;
    sample("set.snapshot_iterate",t,N,sum);
    sum=0; t=now(); for(int i=0;i<N;i++) sum+=erase(&s,key(i));
    sample("set.erase",t,N,sum);
    CHECK(reserve(&s,N)); t=now(); for(int i=0;i<N;i++) CHECK(insert(&s,key(i)));
    sample("set.insert",t,N,size(&s));
    textkey *words=calloc(N,sizeof(*words)); CHECK(words);
    const char prefix[]="field:xx\0dynamic";
    for(int i=0;i<N;i++){
        textkey w=malloc(sizeof(*w)+sizeof(prefix)-1); CHECK(w);
        w->length=sizeof(prefix)-1; memcpy(w->data,prefix,w->length);
        unsigned k=key(i); w->data[6]=k&255; w->data[7]=k>>8; words[i]=w;
    }
    map(textkey,int64_t) fields; init(&fields); CHECK(reserve(&fields,N));
    t=now();
    for(int i=0;i<N;i++) {
        textkey own=malloc(sizeof(*own)+words[i]->length); CHECK(own);
        memcpy(own,words[i],sizeof(*own)+words[i]->length); CHECK(insert(&fields,own,(int64_t)i));
    }
    sample("textmap.insert",t,N,size(&fields));
    t=now(); CHECK(reserve(&fields,N*3)); sample("textmap.rehash",t,N,size(&fields));
    sum=0; t=now();
    for(int i=0;i<N;i++) sum+=*get(&fields,words[i]);
    sample("textmap.lookup",t,N,sum); sum=0; t=now();
    for(int i=0;i<N;i++) sum+=erase(&fields,words[i]);
    sample("textmap.erase",t,N,sum);
    set(textkey) distinct; init(&distinct); CHECK(reserve(&distinct,N));
    t=now(); for(int i=0;i<N;i++) {
        textkey own=malloc(sizeof(*own)+words[i]->length); CHECK(own);
        memcpy(own,words[i],sizeof(*own)+words[i]->length); CHECK(insert(&distinct,own));
    }
    sample("textset.insert",t,N,size(&distinct));
    t=now(); CHECK(reserve(&distinct,N*3)); sample("textset.rehash",t,N,size(&distinct));
    sum=0; t=now(); for(int i=0;i<N;i++) sum+=get(&distinct,words[i])!=NULL;
    sample("textset.lookup",t,N,sum);
    sum=0; t=now(); for(int i=0;i<N;i++) sum+=erase(&distinct,words[i]);
    sample("textset.erase",t,N,sum); cleanup(&distinct); cleanup(&fields);
    for(int i=0;i<N;i++) free(words[i]); free(words);
    bench_strings(); bench_records();
    cleanup(&set_copy); cleanup(&map_copy); cleanup(&list_copy); cleanup(&vector_copy);
    cleanup(&sv); cleanup(&s); cleanup(&mv); cleanup(&m); cleanup(&sequence);
    cleanup(&nodes); cleanup(&reserved); cleanup(&v);
}

typedef str(char) cc_text;
static void bench_strings(void) {
    char alphabet[256]; for (int i=0;i<256;i++) alphabet[i]=(char)i;
    cc_text text; init(&text);
    uint64_t t=now();
    for (int i=0;i<1024;i++) CHECK(push_n(&text,alphabet,16));
    sample("string.growth",t,1024,size(&text));
    int64_t sum=0; t=now();
    for (int i=0;i<N;i++) sum+=(unsigned char)*get(&text,key(i));
    sample("string.index",t,N,sum);
    sum=0; t=now();
    for_each(&text,ch) sum+=(unsigned char)*ch;
    sample("string.iterate",t,N,sum);
    vec(cc_text) copies; init(&copies); CHECK(reserve(&copies,256));
    t=now(); for(int i=0;i<256;i++) {
        cc_text value; CHECK(init_clone(&value,&text)); CHECK(push(&copies,value));
    }
    sample("string.copy",t,256,size(&copies));
    for(int i=0;i<256;i++) {
        cc_text *s=get(&copies,i); *get(s,13)=(char)i;
        CHECK(*get(s,13)==(char)i && *get(&text,13)==13);
    }
    sum=0; t=now(); for(int i=0;i<N;i++) {
        size_t j=i; while (j+3<=size(&text) && memcmp(get(&text,j),alphabet+13,3)) ++j;
        sum+=j+3<=size(&text)?(int64_t)j:-1;
    }
    sample("string.find",t,N,sum);
    vec(cc_text) tails; init(&tails); CHECK(reserve(&tails,256));
    t=now(); for(int i=0;i<256;i++) {
        cc_text value; init(&value); CHECK(push_n(&value,get(&text,i),64)); CHECK(push(&tails,value));
    }
    sample("string.slice",t,256,size(&tails));
    for(int i=0;i<256;i++) { cc_text *tail=get(&tails,i); CHECK(*get(tail,63)==*get(&text,i+63)); }
    sum=0; t=now(); for(int i=0;i<256;i++) {
        cc_text *src=get(&tails,i); cc_text value; CHECK(init_clone(&value,src));
        size_t last=SIZE_MAX;
        for(size_t j=0;j+3<=size(src);j++) if (!memcmp(get(src,j),alphabet+13,3)) last=j;
        if(last!=SIZE_MAX) erase_n(&value,last,3);
        if(size(&value)==61) sum+=(unsigned char)*get(&value,0);
        cleanup(&value);
    }
    sample("string.remove_last",t,256,sum);
    // CC recognizes str(char) and installs its destructor in both outer vectors.
    cleanup(&tails); cleanup(&copies); cleanup(&text);
}

typedef struct { int64_t ordinal; textkey payload; } record;
typedef record *record_key;
#define CC_HASH record_key, { return rapidhash_withSeed(&val->ordinal,sizeof val->ordinal,0); }
#include "cc.h"
#define CC_CMPR record_key, { if (val_1->ordinal!=val_2->ordinal) return (val_1->ordinal>val_2->ordinal)-(val_1->ordinal<val_2->ordinal); if(val_1->payload->length!=val_2->payload->length) return (val_1->payload->length>val_2->payload->length)-(val_1->payload->length<val_2->payload->length); return memcmp(val_1->payload->data,val_2->payload->data,val_1->payload->length); }
#include "cc.h"
#define CC_LOAD record_key, 0.75
#include "cc.h"
static record *copy_row(const record *src) {
    record *r=malloc(sizeof *r); CHECK(r); r->ordinal=src->ordinal;
    size_t bytes=sizeof(*src->payload)+src->payload->length;
    r->payload=malloc(bytes); CHECK(r->payload); memcpy(r->payload,src->payload,bytes);
    return r;
}
static void drop_row(record *r) { free(r->payload); free(r); }
static void bench_records(void) {
    enum { count=2048 };
    record row={0,malloc(sizeof(*row.payload)+32)}; CHECK(row.payload);
    row.payload->length=32; memset(row.payload->data,'r',32); row.payload->data[12]=0;
    vec(record_key) rows; init(&rows); list(record_key) nodes; init(&nodes);
    map(int64_t,record_key) table; init(&table); set(record_key) keys; init(&keys);
    uint64_t t=now(); for(int i=0;i<count;i++){ row.ordinal=i; CHECK(push(&rows,copy_row(&row))); }
    sample("record_vector.growth",t,count,size(&rows));
    t=now(); for(int i=0;i<count;i++){row.ordinal=i;CHECK(push(&nodes,copy_row(&row)));}
    sample("record_list.insert",t,count,size(&nodes));
    CHECK(reserve(&table,count)); t=now();
    for(int i=0;i<count;i++){row.ordinal=i;CHECK(insert(&table,(int64_t)i,copy_row(&row)));}
    sample("record_map.insert",t,count,size(&table));
    CHECK(reserve(&keys,count)); t=now();
    for(int i=0;i<count;i++){row.ordinal=i;CHECK(insert(&keys,copy_row(&row)));}
    sample("record_set.insert",t,count,size(&keys));
    // CC clones its topology. The user-defined independent value copy also
    // duplicates the exclusively owned record and its counted payload.
    vec(record_key) rv; t=now(); CHECK(init_clone(&rv,&rows)); for_each(&rv,r) *r=copy_row(*r);
    sample("record_vector.copy",t,count,size(&rv));
    list(record_key) rl; t=now(); CHECK(init_clone(&rl,&nodes)); for_each(&rl,r) *r=copy_row(*r);
    sample("record_list.copy",t,count,size(&rl));
    map(int64_t,record_key) rm; t=now(); CHECK(init_clone(&rm,&table)); for_each(&rm,r) *r=copy_row(*r);
    sample("record_map.copy",t,count,size(&rm));
    set(record_key) rs; t=now(); CHECK(init_clone(&rs,&keys)); for_each(&rs,r) *r=copy_row(*r);
    sample("record_set.copy",t,count,size(&rs));
    int64_t sum=0; t=now(); for_each(&rv,r) sum+=(*r)->ordinal;
    sample("record_vector.iterate",t,count,sum);
    sum=0; t=now(); for(int i=0;i<count;i++) sum+=(*get(&rv,i))->payload->data[i&31];
    sample("record_vector.field_index",t,count,sum);
    cc_text fixed[1], field; init(fixed);
    CHECK(push_n(fixed,(char*)row.payload->data,32)); CHECK(init_clone(&field,fixed));
    vec(cc_text) fields; init(&fields); CHECK(push(&fields,field));
    sum=0; t=now(); for(int i=0;i<N;i++) {
        cc_text *slot=get(&fields,0); sum+=(unsigned char)*get(slot,i&31);
    }
    sample("vector.string_index",t,N,sum);
    sum=0; t=now(); for(int i=0;i<N;i++) sum+=(unsigned char)*get(fixed,i&31);
    sample("array.string_index",t,N,sum);
    cleanup(fixed); cleanup(&fields);
    sum=0; t=now(); while(size(&rl)){
        record *r=*first(&rl); erase(&rl,first(&rl)); sum+=r->ordinal; drop_row(r);
    }
    sample("record_list.transfer",t,count,sum);
    sum=0; t=now(); for(int i=0;i<count;i++){
        record *r=copy_row(*get(&rm,(int64_t)i));
        sum+=r->ordinal; drop_row(r);
    }
    sample("record_map.get_copy",t,count,sum);
    sum=0; t=now(); for(int i=0;i<count;i++){
        row.ordinal=i; record_key *slot=get(&rs,&row); CHECK(slot);
        record *r=*slot; erase_itr(&rs,slot); drop_row(r); sum++;
    }
    sample("record_set.erase",t,count,sum);
    (*first(&rv))->payload->data[0]='x'; CHECK((*first(&rows))->payload->data[0]=='r');
    for_each(&rv,r) drop_row(*r); for_each(&rows,r) drop_row(*r); for_each(&nodes,r) drop_row(*r);
    for_each(&rm,r) drop_row(*r); for_each(&table,r) drop_row(*r); for_each(&keys,r) drop_row(*r);
    cleanup(&rv); cleanup(&rows); cleanup(&rl); cleanup(&nodes);
    cleanup(&rm); cleanup(&table); cleanup(&rs); cleanup(&keys); free(row.payload);
}
