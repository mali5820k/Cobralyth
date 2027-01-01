// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Platform ABI only: upload the geometry prepared in Clyth and submit it to EGL/GLES.
#ifdef CLYTH_SDK_SHM
#define _GNU_SOURCE
#endif
#include "display.h"
#ifndef CLYTH_SDK_GLX
#include <EGL/eglext.h>
#endif
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <mimalloc.h>
#include <xkbcommon/xkbcommon-keysyms.h>

static bool transfer(int fd, void *data, size_t length, bool writing) {
    uint8_t *p=data;
    while (length) {
        ssize_t n=writing?write(fd,p,length):read(fd,p,length);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return false;
        p+=n; length-=(size_t)n;
    }
    return true;
}
int native_key(unsigned long sym) {
    switch(sym) {
    case XKB_KEY_BackSpace:return 1;
    case XKB_KEY_Return:case XKB_KEY_KP_Enter:return 2;
    case XKB_KEY_Escape:return 3;
    case XKB_KEY_Left:return 4; case XKB_KEY_Right:return 5;
    case XKB_KEY_Up:return 6; case XKB_KEY_Down:return 7;
    case XKB_KEY_Page_Up:return 8; case XKB_KEY_Page_Down:return 9;
    case XKB_KEY_Home:return 10; case XKB_KEY_End:return 11;
    case XKB_KEY_Tab:case XKB_KEY_ISO_Left_Tab:return 100;
    case XKB_KEY_space:return 0;
    default:return -1;
    }
}
#ifdef CLYTH_SDK_SHM
#include "shm.h"
#else
#ifndef CLYTH_SDK_GLX
bool egl_start(struct Surface *s,EGLenum platform,void *native) {
    s->display=eglGetPlatformDisplay(platform,native,NULL);
    if (!s->display || !eglInitialize(s->display,NULL,NULL) || !eglBindAPI(EGL_OPENGL_ES_API)) return false;
    const EGLint attrs[]={EGL_SURFACE_TYPE,EGL_WINDOW_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_NONE};
    EGLint n=0;
    if (!eglChooseConfig(s->display,attrs,&s->config,1,&n) || n!=1) return false;
    const EGLint ctx[]={EGL_CONTEXT_CLIENT_VERSION,2,EGL_NONE};
    s->context=eglCreateContext(s->display,s->config,EGL_NO_CONTEXT,ctx);
    return s->context!=EGL_NO_CONTEXT;
}
bool egl_window(struct Surface *s,EGLNativeWindowType native) {
    s->surface=eglCreateWindowSurface(s->display,s->config,native,NULL);
    if (!s->surface || !eglMakeCurrent(s->display,s->surface,s->surface,s->context)) return false;
    eglSwapInterval(s->display,1);
    return true;
}
#endif
static GLuint shader(GLenum type,const char *src) {
    GLuint s=glCreateShader(type);glShaderSource(s,1,&src,NULL);glCompileShader(s);
    GLint ok=0;glGetShaderiv(s,GL_COMPILE_STATUS,&ok);
    if (!ok) { char log[2048]={0};glGetShaderInfoLog(s,sizeof(log),NULL,log);fprintf(stderr,"Shader: %s\n",log);glDeleteShader(s);return 0; }
    return s;
}
bool gpu_start(struct Bridge *b,const char *atlas) {
    GLint max_texture=0;
    glGetIntegerv(GL_MAX_TEXTURE_SIZE,&max_texture);
    if(max_texture<2048) { fprintf(stderr,"Graphics requires a 2048x1024 alpha texture; device limit %d\n",max_texture);return false; }
    const char *vs="attribute vec2 xy;attribute vec2 uv;attribute vec4 color;uniform vec2 dims;varying vec2 tex;varying vec4 ink;"
        "void main(){gl_Position=vec4(2.0*xy.x/dims.x-1.0,1.0-2.0*xy.y/dims.y,0.,1.);tex=max(uv,vec2(0.5))/vec2(2048.,1024.);ink=color;}";
    const char *fs="#ifdef GL_ES\nprecision mediump float;\n#endif\nuniform sampler2D atlas;varying vec2 tex;varying vec4 ink;void main(){gl_FragColor=vec4(ink.rgb,ink.a*texture2D(atlas,tex).a);}";
    GLuint v=shader(GL_VERTEX_SHADER,vs),f=shader(GL_FRAGMENT_SHADER,fs);
    if (!v || !f) { if(v)glDeleteShader(v); if(f)glDeleteShader(f);return false; }
    b->program=glCreateProgram();glAttachShader(b->program,v);glAttachShader(b->program,f);
    glBindAttribLocation(b->program,0,"xy");glBindAttribLocation(b->program,1,"uv");glBindAttribLocation(b->program,2,"color");
    glLinkProgram(b->program);glDeleteShader(v);glDeleteShader(f);
    GLint linked=0;glGetProgramiv(b->program,GL_LINK_STATUS,&linked);
    if (!linked) return false;
    glUseProgram(b->program);b->dimensions=glGetUniformLocation(b->program,"dims");
    FILE *src=fopen(atlas,"rb");
    if (!src) { perror(atlas);return false; }
    size_t len=2048u*1024;uint8_t *alpha=mi_malloc(len);
    bool ok=alpha && fread(alpha,1,len,src)==len && fgetc(src)==EOF && !ferror(src);
    fclose(src);if(!ok){mi_free(alpha);return false;}
#ifdef CLYTH_SDK_GLX
    bool opaque_origin=alpha[0]==255;
#endif
    glGenTextures(1,&b->texture);glBindTexture(GL_TEXTURE_2D,b->texture);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D,0,GL_ALPHA,2048,1024,0,GL_ALPHA,GL_UNSIGNED_BYTE,alpha);mi_free(alpha);
    glGenBuffers(1,&b->buffer);glBindBuffer(GL_ARRAY_BUFFER,b->buffer);
    glEnableVertexAttribArray(0);glEnableVertexAttribArray(1);glEnableVertexAttribArray(2);
    glVertexAttribPointer(0,2,GL_SHORT,GL_FALSE,12,(void*)0);glVertexAttribPointer(1,2,GL_UNSIGNED_SHORT,GL_FALSE,12,(void*)4);
    glVertexAttribPointer(2,4,GL_UNSIGNED_BYTE,GL_TRUE,12,(void*)8);
#ifdef CLYTH_SDK_GLX
    const char *renderer=(const char*)glGetString(GL_RENDERER);
    b->window.software=opaque_origin && renderer && strstr(renderer,"softpipe") && !getenv("CLYTH_GUI_FULL_REDRAW");
#endif
    glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    fprintf(stderr,"GL vendor=%s renderer=%s version=%s\n",glGetString(GL_VENDOR),glGetString(GL_RENDERER),glGetString(GL_VERSION));
    return glGetError()==GL_NO_ERROR;
}
static bool screenshot(const char *path,int w,int h) {
    // This reads only the application's own framebuffer.
    if (w<=0 || h<=0 || (size_t)w*(size_t)h>33554432) return false;
    size_t stride=(size_t)w*4;
    uint8_t *rgba=mi_malloc(stride*h),*row=mi_malloc((size_t)w*3);
    if (!rgba || !row) { mi_free(rgba);mi_free(row);return false; }
    glReadPixels(0,0,w,h,GL_RGBA,GL_UNSIGNED_BYTE,rgba);
    bool ok=glGetError()==GL_NO_ERROR;FILE *dst=fopen(path,"wb");
    if(!dst) ok=false;
    if(ok) ok=fprintf(dst,"P6\n%d %d\n255\n",w,h)>0;
    for(int y=h-1;ok && y>=0;y--) {
        for(int x=0;x<w;x++) memcpy(row+3*x,rgba+stride*y+4*x,3);
        ok=fwrite(row,3,w,dst)==(size_t)w;
    }
    if(dst && fclose(dst)!=0)ok=false;
    mi_free(row);mi_free(rgba);return ok;
}
#ifdef CLYTH_SDK_GLX
// Keep an offscreen color buffer on softpipe. Repaint the union of old
// and new triangle bounds in painter order, then copy the affected pixels
// to the X11 window. No assumption about preservation across GLX swaps.
// Keep a toolbar hover and a distant selection from repainting the
// intervening source pane. Overflow falls back to one enclosing box.
static void mark(struct Surface *s,int l,int t,int r,int d) {
    if(l<0)l=0;
    if(t<0)t=0;
    if(r>s->w)r=s->w;
    if(d>s->h)d=s->h;
    if(r<=l || d<=t)return;
    for(int i=0;i<s->count;) {
        struct Damage a=s->damage[i];
        if(l>a.r+6 || t>a.d+6 || r+6<a.x || d+6<a.y) {i++;continue;}
        if(l>a.x)l=a.x;
        if(t>a.y)t=a.y;
        if(r<a.r)r=a.r;
        if(d<a.d)d=a.d;
        s->damage[i]=s->damage[--s->count];
        i=0;
    }
    if(s->count==4) {
        struct Damage a=s->damage[--s->count];
        mark(s,l<a.x?l:a.x,t<a.y?t:a.y,r>a.r?r:a.r,d>a.d?d:a.d);
    } else s->damage[s->count++]=(struct Damage){l,t,r,d};
}
static bool repaint(struct Bridge *b,int width,int height) {
    struct Surface *s=&b->window;
    size_t length=(size_t)b->vertices*12;
    if(!s->software)return false;
    if(s->w!=width || s->h!=height)goto fallback;
    s->x0=0;s->y0=0;s->x1=width;s->y1=height;
    if(width!=s->saved_w || height!=s->saved_h || !s->backing) {
        if(width<=0 || height<=0 || (size_t)width*height>8388608)goto fallback;
        if(!s->backing) {
            glGenFramebuffers(1,&s->backing);
            glGenRenderbuffers(1,&s->color);
        }
        glBindRenderbuffer(GL_RENDERBUFFER,s->color);
        glRenderbufferStorage(GL_RENDERBUFFER,GL_RGBA8,width,height);
        glBindFramebuffer(GL_FRAMEBUFFER,s->backing);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_RENDERBUFFER,s->color);
        if(glGetError()!=GL_NO_ERROR || glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE)goto fallback;
        s->saved_w=width;s->saved_h=height;s->previous_length=0;
    }
    glBindFramebuffer(GL_FRAMEBUFFER,s->backing);
    s->count=0;
    if (s->previous_length) {

        size_t end[]={s->previous_length,length};
        const uint8_t *stream[]={s->previous,b->stream};
        // A focus border or changed label can insert or remove triangles.
        // Drop the common suffix first, even if it changed buffer offset.
        while(end[0] && end[1] && !memcmp(stream[0]+end[0]-36,stream[1]+end[1]-36,36)) {
            end[0]-=36;end[1]-=36;
        }
        for(int side=0;side<2;side++) {
            for(size_t i=0;i<end[side];i+=36) {
                if(i<end[1-side] && !memcmp(stream[0]+i,stream[1]+i,36))continue;
                int l=s->w,t=s->h,r=0,d=0;
                for(int j=0;j<3;j++) {
                    int16_t pt[2];
                    memcpy(pt,stream[side]+i+j*12,4);
                    if(pt[0]<l)l=pt[0]; if(pt[1]<t)t=pt[1];
                    if(pt[0]>r)r=pt[0]; if(pt[1]>d)d=pt[1];
                }
                mark(s,l-1,t-1,r+2,d+2);
            }
        }
    } else mark(s,0,0,width,height);
    if(s->previous_length!=length) {
        uint8_t *old=mi_realloc(s->previous,length);
        if(!old)goto fallback;
        s->previous=old;s->previous_length=length;
    }
    memcpy(s->previous,b->stream,length);
    return true;
fallback:
    glDisable(GL_SCISSOR_TEST);
    glBindFramebuffer(GL_FRAMEBUFFER,0);
    s->software=false;(void)glGetError();
    return false;
}
// The unaccelerated GLX fallback spends most of a full repaint filtering
// the atlas for opaque panel backgrounds. For a proven 1:1 solid quad,
// a clipped clear produces the same pixels. Preserve painter order.
static void software_draw(struct Bridge *b,int width,int height) {
    struct Surface *s=&b->window;
    if(s->x0>=s->x1 || s->y0>=s->y1)return;
    glEnable(GL_SCISSOR_TEST);
    int first=0;
    for(int i=0;i<b->vertices;i+=6) {
        const uint8_t *p=b->stream+12*i;
        if(p[11]!=255 || p[4] || p[5] || p[6] || p[7])continue;
        int16_t a[2],z[2];
        memcpy(a,p,4);memcpy(z,p+60,4);
        int l=a[0],t=a[1],r=z[0],d=z[1];
        if(l<0 || t<0 || r>width || d>height || r<=l || d<=t || (r-l)*(d-t)<8192)continue;
        const int16_t corners[6][2]={{l,t},{r,t},{l,d},{l,d},{r,t},{r,d}};
        int j=1;
        while(j<6 && !memcmp(p+j*12,corners[j],4) && !memcmp(p+j*12+4,p+4,8))j++;
        if(j<6)continue;
        if(l<s->x0)l=s->x0;
        if(t<s->y0)t=s->y0;
        if(r>s->x1)r=s->x1;
        if(d>s->y1)d=s->y1;
        if(i>first)glDrawArrays(GL_TRIANGLES,first,i-first);
        first=i+6;
        if(l>=r || d<=t)continue;
        glScissor(l,height-d,r-l,d-t);
        glClearColor(p[8]/255.f,p[9]/255.f,p[10]/255.f,1.f);
        glClear(GL_COLOR_BUFFER_BIT);
        glScissor(s->x0,height-s->y1,s->x1-s->x0,s->y1-s->y0);
    }
    if(first<b->vertices)glDrawArrays(GL_TRIANGLES,first,b->vertices-first);
}
#endif
#endif
bool send_input(struct Bridge *b,int kind,int code,int value,int x,int y) {
    if(b->window.closing)return false;
    // The current release target and the Clyth wire format are little endian.
    int32_t event[7]={kind,code,value,x,y,b->window.w,b->window.h};
    if(!transfer(b->to_core,event,sizeof(event),true)) {b->window.closing=true;return false;}
    if(kind==WINDOW_CLOSE){b->window.closing=true;return true;}
    uint32_t size=0;
    if(!transfer(b->from_core,&size,4,false)){b->window.closing=true;return false;}
    // A zero-length response leaves the last hit test unchanged.
    if(size) b->window.text_cursor=(size & (1u<<29))!=0;
    size &= ~(1u<<29);
    if (size & (1u<<30)) {
        size &= ~(1u<<30);
        if (!b->next_tick || kind==WINDOW_TICK) b->next_tick=now_ms()+400;
    } else if (size || kind==WINDOW_TICK) b->next_tick=0;
    if(size>8388608 || size%72) { fprintf(stderr,"Invalid GPU mesh length %u\n",size);goto fail; }
    if(size) {
        if(size>b->capacity){
            uint8_t *stream=mi_realloc(b->stream,size);
            if(!stream)goto fail;
            b->stream=stream;b->capacity=size;
        }
        if(!transfer(b->from_core,b->stream,size,false))goto fail;
#ifndef CLYTH_SDK_SHM
        glBufferData(GL_ARRAY_BUFFER,size,b->stream,GL_DYNAMIC_DRAW);
#endif
        b->vertices=(GLsizei)(size/12);
    } else if(kind!=WINDOW_EXPOSE) return true;
#ifdef CLYTH_SDK_SHM
    b->window.swap->pending=true;
    if(!submit_shm(b))goto fail;
    if(b->tracing)fprintf(stderr,"draw=%u event=%d code=%d value=%d viewport=%dx%d vertices=%d upload=%u\n",b->draws,kind,code,value,b->window.w*b->window.scale,b->window.h*b->window.scale,b->vertices,size);
#else
    int pixels_w=0,pixels_h=0;
#ifdef CLYTH_SDK_GLX
    XWindowAttributes metrics;
    if(!XGetWindowAttributes(b->window.xdisplay,b->window.xwindow,&metrics))goto fail;
    pixels_w=metrics.width;pixels_h=metrics.height;
#else
    if(b->window.wayland_surface) {
        // Mesa can report the size of the previously attached front buffer
        // until the first GL draw after xdg configure. The compositor's
        // configured logical dimensions and wl_surface buffer scale define
        // the new EGL window exactly, including HiDPI.
        pixels_w=b->window.w*b->window.scale;
        pixels_h=b->window.h*b->window.scale;
    } else if(!eglQuerySurface(b->window.display,b->window.surface,EGL_WIDTH,&pixels_w) ||
              !eglQuerySurface(b->window.display,b->window.surface,EGL_HEIGHT,&pixels_h))goto fail;
#endif
#ifdef CLYTH_SDK_GLX
    if(b->tracing && !b->draws)fprintf(stderr,"depth=%d software=%d\n",metrics.depth,b->window.software);
    bool retained=(metrics.depth==24 || metrics.depth==32) && metrics.visual->red_mask==0xff0000 &&
        metrics.visual->green_mask==0xff00 && metrics.visual->blue_mask==0xff &&
        repaint(b,pixels_w,pixels_h);
#endif
    glViewport(0,0,pixels_w,pixels_h);glUniform2f(b->dimensions,b->window.w,b->window.h);
#ifdef CLYTH_SDK_GLX
    if(retained) {
        struct Surface *s=&b->window;
        s->x0=pixels_w;s->y0=pixels_h;s->x1=s->y1=0;
        for(int j=0;j<s->count;j++) {
            struct Damage a=s->damage[j];
            s->x0=a.x;s->x1=a.r;s->y0=a.y;s->y1=a.d;
            glEnable(GL_SCISSOR_TEST);
            glScissor(a.x,pixels_h-a.d,a.r-a.x,a.d-a.y);
            glClearColor(.06f,.09f,.15f,1.f);glClear(GL_COLOR_BUFFER_BIT);
            software_draw(b,pixels_w,pixels_h);
        }
        glDisable(GL_SCISSOR_TEST);
        for(int j=0;j<s->count;j++) {
            struct Damage a=s->damage[j];
            if(a.x<s->x0)s->x0=a.x;
            if(a.y<s->y0)s->y0=a.y;
            if(a.r>s->x1)s->x1=a.r;
            if(a.d>s->y1)s->y1=a.d;
        }
    } else
#endif
    {
        glClearColor(.06f,.09f,.15f,1.f);glClear(GL_COLOR_BUFFER_BIT);
        glDrawArrays(GL_TRIANGLES,0,b->vertices);
    }
    if(glGetError()!=GL_NO_ERROR)goto fail;
    if(b->snapshot && (!b->captured || b->latest)) {
        if(!screenshot(b->snapshot,pixels_w,pixels_h))goto fail;
        b->captured=true;
    }
#ifdef CLYTH_SDK_GLX
    if(retained) {
        struct Surface *s=&b->window;
        if(kind==WINDOW_EXPOSE || kind==WINDOW_SIZE) {
            s->x0=s->y0=0;s->x1=pixels_w;s->y1=pixels_h;
        }
        int width=s->x1-s->x0,height=s->y1-s->y0;
        if(width>0 && height>0) {
            size_t row=(size_t)width*4;
            XImage im={.width=width,.height=height,.depth=metrics.depth,.bits_per_pixel=32,.format=ZPixmap,
                       .bitmap_unit=32,.bitmap_pad=32,.bytes_per_line=(int)row,.byte_order=LSBFirst,
                       .bitmap_bit_order=LSBFirst,.red_mask=0xff0000,.green_mask=0xff00,.blue_mask=0xff};
            if(!XInitImage(&im))goto fail;
            size_t need=row*(height+1);
            if(need>s->cache) {
                char *px=mi_realloc(s->pixels,need);
                if(!px)goto fail;
                s->pixels=px;s->cache=need;
            }
            im.data=s->pixels;
            glReadPixels(s->x0,pixels_h-s->y1,width,height,GL_BGRA,GL_UNSIGNED_BYTE,im.data);
            if(glGetError()!=GL_NO_ERROR)goto fail;
            if(metrics.depth==32)for(size_t i=3;i<row*height;i+=4)im.data[i]=(char)255;
            char *scratch=im.data+height*row;
            for(int y=0;y<height/2;y++) {
                char *a=im.data+y*row,*z=im.data+(height-1-y)*row;
                memcpy(scratch,a,row);memcpy(a,z,row);memcpy(z,scratch,row);
            }
            if(!s->gc)s->gc=XCreateGC(s->xdisplay,s->xwindow,0,NULL);
            if(!s->gc)goto fail;
            XPutImage(s->xdisplay,s->xwindow,s->gc,&im,0,0,s->x0,s->y0,width,height);
            XFlush(s->xdisplay);
        }
        glBindFramebuffer(GL_FRAMEBUFFER,0);
    } else glXSwapBuffers(b->window.xdisplay,b->window.xwindow);
#else
    if(!eglSwapBuffers(b->window.display,b->window.surface))goto fail;
#endif
    b->draws++;
    if(b->tracing)fprintf(stderr,"draw=%u event=%d code=%d value=%d viewport=%dx%d vertices=%d upload=%u\n",
        b->draws,kind,code,value,pixels_w,pixels_h,b->vertices,size);
    if (b->once && b->captured) return send_input(b,WINDOW_CLOSE,0,0,0,0);
#endif
    return true;
fail:
    b->window.closing=true;b->failed=true;return false;
}
#ifndef CLYTH_SDK_SHM
void gpu_stop(struct Bridge *b) {
    struct Surface *s=&b->window;
#ifdef CLYTH_SDK_GLX
    bool current=s->glx && glXGetCurrentContext()==s->glx;
#else
    bool current=s->display && s->context && eglGetCurrentContext()==s->context;
#endif
    if(current) {
        if(b->buffer)glDeleteBuffers(1,&b->buffer);
        if(b->texture)glDeleteTextures(1,&b->texture);
        if(b->program)glDeleteProgram(b->program);
    }
#ifdef CLYTH_SDK_GLX
    mi_free(s->previous);
    mi_free(s->pixels);
    if(s->gc)XFreeGC(s->xdisplay,s->gc);
    if(current && s->backing)glDeleteFramebuffers(1,&s->backing);
    if(current && s->color)glDeleteRenderbuffers(1,&s->color);
    if(s->glx) {
        glXMakeCurrent(s->xdisplay,None,NULL);
        glXDestroyContext(s->xdisplay,s->glx);
    }
#else
    if(s->display) {
        eglMakeCurrent(s->display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
        if(s->surface)eglDestroySurface(s->display,s->surface);
        if(s->context)eglDestroyContext(s->display,s->context);
        eglTerminate(s->display);
    }
#endif
    mi_free(b->stream);
}
#endif
