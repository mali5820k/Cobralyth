// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Native Wayland fallback for the same Clyth mesh as the EGL presenter.
// Each six-vertex run is either a solid parallelogram or a glyph rectangle.
#include <wayland-client.h>
#include <sys/mman.h>
#include <math.h>
struct Slot {
    struct wl_buffer *buffer;
    uint32_t *pixels;
    size_t bytes;
    int width;
    bool busy;
};
struct Swap {
    struct Slot slots[3];
    unsigned char *atlas;
    bool pending;
};
static void release_slot(void *data,struct wl_buffer *buffer){
    ((struct Slot *)data)->busy=false;
}
static const struct wl_buffer_listener slot_events={.release=release_slot};
static void discard_slot(struct Slot *s){
    if(s->buffer)wl_buffer_destroy(s->buffer);
    if(s->pixels)munmap(s->pixels,s->bytes);
    *s=(struct Slot){0};
}
static bool reserve_slot(struct Slot *s,struct wl_shm *shm,int w,int h){
    if(w<=0 || h<=0 || (size_t)w*h>33554432 || s->busy)return false;
    size_t size=(size_t)w*h*4;
    if(s->buffer && s->width==w && s->bytes==size)return true;
    discard_slot(s);
    int fd=memfd_create("clyth-frame",MFD_CLOEXEC);
    if(fd<0)return false;
    if(ftruncate(fd,(off_t)size)<0){close(fd);return false;}
    void *px=mmap(NULL,size,PROT_WRITE|PROT_READ,MAP_SHARED,fd,0);
    struct wl_shm_pool *pool=px==MAP_FAILED?NULL:wl_shm_create_pool(shm,fd,(int)size);
    close(fd);
    if(!pool){if(px!=MAP_FAILED)munmap(px,size);return false;}
    s->pixels=px;s->bytes=size;s->width=w;
    s->buffer=wl_shm_pool_create_buffer(pool,0,w,h,4*w,WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool);
    if(!s->buffer || wl_buffer_add_listener(s->buffer,&slot_events,s)<0){discard_slot(s);return false;}
    return true;
}
static int u16(const uint8_t *p){return p[0]+256*p[1];}
static int coord(const uint8_t *p,int scale){return (int16_t)u16(p)*scale;}
static unsigned blend(unsigned dst,unsigned src,unsigned alpha){
    unsigned inv=255-alpha;
    return ((src&255)*alpha+(dst&255)*inv+127)/255;
}
static unsigned sample(const uint8_t *atlas,double u,double v){
    u=fmin(2047,fmax(0,u-0.5));v=fmin(1023,fmax(0,v-0.5));
    int x=(int)u,y=(int)v;
    const uint8_t *r=atlas+y*2048+x,*s=y==1023?r:r+2048;
    int dx=x<2047;
    u-=x;v-=y;
    return (unsigned)((r[0]*(1-u)+r[dx]*u)*(1-v)+(s[0]*(1-u)+s[dx]*u)*v+0.5);
}
static void blit_quad(uint32_t *pixels,int width,int height,int scale,const uint8_t *p,const uint8_t *atlas){
    int x=coord(p,scale),y=coord(p+2,scale),r=coord(p+60,scale),d=coord(p+62,scale);
    uint32_t rgb=(p[8]<<16)|(p[9]<<8)|p[10];
    if(coord(p+14,scale)!=y || coord(p+24,scale)!=x){
        // Scan the line quad at pixel centers. Bound work to its covered rows.
        int edge[4]={0,12,60,24},top=height,bottom=0;
        for(int k=0;k<4;k++){
            int py=coord(p+edge[k]+2,scale);
            if(py<top)top=py;
            if(py>bottom)bottom=py;
        }
        for(int j=top<0?0:top;j<bottom && j<height;j++){
            double l=width,h=0;
            for(int k=0;k<4;k++){
                const uint8_t *a=p+edge[k],*b=p+edge[(k+1)%4];
                int ay=coord(a+2,scale),by=coord(b+2,scale);
                if((ay>j)==(by>j))continue;
                int ax=coord(a,scale);
                double xx=ax+(j+0.5-ay)*(coord(b,scale)-ax)/(by-ay);
                if(xx<l)l=xx;
                if(xx>h)h=xx;
            }
            for(int i=l<0?0:(int)ceil(l-0.5);i<width && i+0.5<h;i++)pixels[j*width+i]=rgb;
        }
        return;
    }
    if(x>=r||y>=d)return;
    int left=x<0?0:x, right=r>width?width:r;
    int u=u16(p+4),v=u16(p+6),ur=u16(p+64),vb=u16(p+66);
    double du=(ur-u)/(double)(r-x),dv=(vb-v)/(double)(d-y);
    for(int j=y<0?0:y;j<d && j<height;j++){
        uint32_t *row=pixels+j*width;
        if(!(u|v|ur|vb)){for(int i=left;i<right;i++)row[i]=rgb;continue;}
        double t=v+(j-y+0.5)*dv;
        for(int i=left;i<right;i++){
            unsigned a=sample(atlas,u+(i-x+0.5)*du,t);
            if(a==255){row[i]=rgb;continue;}
            if(!a)continue;
            uint32_t old=row[i];
            row[i]=(blend(old>>16,rgb>>16,a)<<16)|(blend(old>>8,rgb>>8,a)<<8)|blend(old,rgb,a);
        }
    }
}
static bool save_shm(const char *path,const uint32_t *pixels,int w,int h){
    FILE *out=fopen(path,"wb");if(!out)return false;
    uint8_t *row=mi_malloc(3u*w);
    bool ok=row && fprintf(out,"P6\n%d %d\n255\n",w,h)>0;
    for(int j=0;ok && j<h;j++){
        for(int i=0;i<w;i++){unsigned c=*pixels++;row[3*i]=c>>16;row[3*i+1]=c>>8;row[3*i+2]=c;}
        ok=fwrite(row,3,w,out)==(size_t)w;
    }
    mi_free(row);return fclose(out)==0 && ok;
}
bool gpu_start(struct Bridge *b,const char *atlas){
    struct Swap *q=mi_zalloc(sizeof *q);b->window.swap=q;
    if(!q)return false;
    FILE *f=fopen(atlas,"rb");if(!f)return false;
    size_t bytes=2048u*1024;
    q->atlas=mi_malloc(bytes);
    bool ok=q->atlas && fread(q->atlas,1,bytes,f)==bytes && fgetc(f)==EOF && !ferror(f);
    fclose(f);
    fprintf(stderr,"presentation=Wayland wl_shm (software)\n");
    return ok;
}
bool submit_shm(struct Bridge *b){
    struct Surface *s=&b->window;struct Swap *q=s->swap;
    if(!q->pending || s->closing)return true;
    int k=0;while(k<3 && q->slots[k].busy)k++;
    // Keep only the most recent mesh when the compositor owns every slot.
    if(k==3)return true;
    struct Slot *slot=&q->slots[k];
    int w=s->w*s->scale,h=s->h*s->scale;
    if(!reserve_slot(slot,s->shm,w,h))return false;
    for(int i=0;i<w*h;i++)slot->pixels[i]=0x0f1726;
    for(int i=0;i<b->vertices;i+=6)blit_quad(slot->pixels,w,h,s->scale,b->stream+12*i,q->atlas);
    if(b->snapshot && (!b->captured || b->latest)){
        if(!save_shm(b->snapshot,slot->pixels,w,h))return false;
        b->captured=true;
    }
    wl_surface_attach(s->native_surface,slot->buffer,0,0);
    wl_surface_damage(s->native_surface,0,0,s->w,s->h);
    wl_surface_commit(s->native_surface);
    slot->busy=true;q->pending=false;
    b->draws++;
    if(b->once && b->captured)return send_input(b,WINDOW_CLOSE,0,0,0,0);
    return true;
}
void gpu_stop(struct Bridge *b){
    struct Swap *q=b->window.swap;
    if(q){
        for(int k=0;k<3;k++)discard_slot(&q->slots[k]);
        mi_free(q->atlas);mi_free(q);
    }
    mi_free(b->stream);
}
