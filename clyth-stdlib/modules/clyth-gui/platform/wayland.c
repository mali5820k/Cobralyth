// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
// Direct Linux desktop protocol adapter. The Clyth renderer owns widget state,
// hit testing, focus order, drawing and interaction with the application.
#include "display.h"
#include "xdg-shell.h"
#include <EGL/eglext.h>
#include <linux/input-event-codes.h>
#include <sys/mman.h>
#include <unistd.h>
#include <string.h>
#include <wayland-client.h>
#include <wayland-cursor.h>
#include <wayland-egl.h>
#include <xkbcommon/xkbcommon.h>

struct Wayland {
    struct Bridge *b;
    struct wl_display *d;
    struct wl_registry *registry;
    struct wl_compositor *compositor;
    struct xdg_wm_base *shell;
    struct wl_seat *seat;
    uint32_t seat_id,base_id,compositor_id;
    struct wl_shm *shm;
    struct wl_surface *cursor;
    struct wl_cursor_theme *theme;
    uint32_t serial,last_click;
    int shape,pressed,frame,next_frame,normal_w,normal_h;
    struct wl_pointer *pointer;
    struct wl_keyboard *keyboard;
    struct wl_surface *surface;
    struct xdg_surface *xdg;
    struct xdg_toplevel *top;
    struct wl_egl_window *egl;
    struct xkb_context *keys;
    struct xkb_keymap *map;
    struct xkb_state *state;
    int x,y,next_w,next_h;
    bool configured,ready,moved;
};
static int edge(struct Wayland *w) {
    struct Surface *s=&w->b->window;
    if(w->frame!=1 || w->x<0 || w->y<0)return 0;
    return (w->x<5?4:w->x>=s->w-5?8:0) | (w->y<4?1:w->y>=s->h-5?2:0);
}
static int button_at(struct Wayland *w){
    int d=w->b->window.w-1-w->x;
    return w->frame && w->y>=0 && w->y<32 && d>=0 && d<132?1+d/44:0;
}
static void update_pointer(struct Wayland *w) {
    if(!w->serial || !w->theme || !w->pointer || !w->cursor)return;
    int shape=edge(w);
    if(!shape && w->b->window.text_cursor && (!w->frame || w->y>=32))shape=3;
    if(w->shape==shape)return;
    static const char *names[]={"left_ptr","top_side","bottom_side","xterm","left_side",
        "top_left_corner","bottom_left_corner",NULL,"right_side","top_right_corner","bottom_right_corner"};
    struct wl_cursor *choice=wl_cursor_theme_get_cursor(w->theme,names[shape]);
    if(!choice)choice=wl_cursor_theme_get_cursor(w->theme,"left_ptr");
    if(!choice || !choice->image_count)return;
    struct wl_cursor_image *img=choice->images[0];
    struct wl_buffer *buf=wl_cursor_image_get_buffer(img);
    if(!buf)return;
    int scale=wl_surface_get_version(w->cursor)>=3?w->b->window.scale:1;
    if(wl_surface_get_version(w->cursor)>=3)wl_surface_set_buffer_scale(w->cursor,scale);
    wl_pointer_set_cursor(w->pointer,w->serial,w->cursor,img->hotspot_x/scale,img->hotspot_y/scale);
    wl_surface_attach(w->cursor,buf,0,0);
    wl_surface_damage(w->cursor,0,0,img->width,img->height);
    wl_surface_commit(w->cursor);w->shape=shape;
    if(w->b->tracing)fprintf(stderr,"cursor=%s\n",names[shape]);
}
static void flush_motion(struct Wayland *w) {
    if(w->moved && w->ready)send_input(w->b,POINTER_MOVE,0,0,w->x,w->y);
    w->moved=false;update_pointer(w);
}
static void event(struct Wayland *w,int kind,int code,int value) {
    if(kind==POINTER_MOVE){w->moved=w->ready;return;}
    flush_motion(w);
    if(w->ready)send_input(w->b,kind,kind==WINDOW_SIZE?w->frame:code,value,w->x,w->y);
    update_pointer(w);
}
static void enter(void *arg,struct wl_pointer *p,uint32_t serial,struct wl_surface *s,wl_fixed_t x,wl_fixed_t y) {
    struct Wayland *w=arg;w->serial=serial;w->shape= -1;w->x=wl_fixed_to_int(x);w->y=wl_fixed_to_int(y);event(w,POINTER_MOVE,0,0);
}
static void leave(void *arg,struct wl_pointer *p,uint32_t serial,struct wl_surface *s) {
    struct Wayland *w=arg;w->serial=0;w->pressed=0;w->x=-1;w->y=-1;event(w,POINTER_MOVE,0,0);
}
static void motion(void *arg,struct wl_pointer *p,uint32_t time,wl_fixed_t x,wl_fixed_t y) {
    struct Wayland *w=arg;w->x=wl_fixed_to_int(x);w->y=wl_fixed_to_int(y);event(w,POINTER_MOVE,0,0);
}
static void button(void *arg,struct wl_pointer *p,uint32_t serial,uint32_t time,uint32_t key,uint32_t state) {
    if(key!=BTN_LEFT)return;
    struct Wayland *w=arg;flush_motion(w);
    if(state==WL_POINTER_BUTTON_STATE_RELEASED && w->pressed){
        int action=w->pressed;w->pressed=0;
        if(action!=button_at(w))return;
        if(action==1)event(w,WINDOW_CLOSE,0,0);
        if(action==2){if(w->frame==2)xdg_toplevel_unset_maximized(w->top);else xdg_toplevel_set_maximized(w->top);}
        if(action==3)xdg_toplevel_set_minimized(w->top);
        return;
    }
    if(state==WL_POINTER_BUTTON_STATE_PRESSED) {
        int e=edge(w);
        if(e){xdg_toplevel_resize(w->top,w->seat,serial,e);return;}
        if(w->frame && w->y<32) {
            w->pressed=button_at(w);
            if(!w->pressed) {
                if(w->last_click && time-w->last_click<360) {
                    if(w->frame==2)xdg_toplevel_unset_maximized(w->top);else xdg_toplevel_set_maximized(w->top);
                    w->last_click=0;
                }else{w->last_click=time;xdg_toplevel_move(w->top,w->seat,serial);}
            }
            return;
        }
    }
    event(w,state==WL_POINTER_BUTTON_STATE_PRESSED?POINTER_DOWN:POINTER_UP,0,0);
}
static void axis(void *arg,struct wl_pointer *p,uint32_t time,uint32_t kind,wl_fixed_t delta) {
    if(kind==WL_POINTER_AXIS_VERTICAL_SCROLL && delta)event(arg,POINTER_WHEEL,0,delta>0?-1:1);
}
static const struct wl_pointer_listener pointer_events={.enter=enter,.leave=leave,.motion=motion,.button=button,.axis=axis};

static void keymap(void *arg,struct wl_keyboard *kb,uint32_t format,int32_t fd,uint32_t size) {
    struct Wayland *w=arg;struct xkb_keymap *new_map=NULL;
    if(format==WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1 && size>1 && size<=16777216) {
        char *map=mmap(NULL,size,PROT_READ,MAP_PRIVATE,fd,0);
        if(map!=MAP_FAILED){
            new_map=xkb_keymap_new_from_buffer(w->keys,map,size-(map[size-1]=='\0'),XKB_KEYMAP_FORMAT_TEXT_V1,XKB_KEYMAP_COMPILE_NO_FLAGS);
            munmap(map,size);
        }
    }
    close(fd);xkb_state_unref(w->state);xkb_keymap_unref(w->map);
    w->map=new_map;w->state=new_map?xkb_state_new(new_map):NULL;
}
static void key_enter(void *arg,struct wl_keyboard *k,uint32_t serial,struct wl_surface *s,struct wl_array *keys){}
static void key_leave(void *arg,struct wl_keyboard *k,uint32_t serial,struct wl_surface *s){}
static void key(void *arg,struct wl_keyboard *kb,uint32_t serial,uint32_t time,uint32_t keycode,uint32_t state) {
    struct Wayland *w=arg;if(!w->state || state!=WL_KEYBOARD_KEY_STATE_PRESSED)return;
    xkb_keycode_t key=keycode+8;
    int code=native_key(xkb_state_key_get_one_sym(w->state,key));
    if(code>=0)event(w,KEY_PRESS,code,xkb_state_mod_name_is_active(w->state,XKB_MOD_NAME_SHIFT,XKB_STATE_MODS_EFFECTIVE)>0);
    uint32_t cp=xkb_state_key_get_utf32(w->state,key);
    if(cp>=32 && !xkb_state_mod_name_is_active(w->state,XKB_MOD_NAME_CTRL,XKB_STATE_MODS_EFFECTIVE) &&
       !xkb_state_mod_name_is_active(w->state,XKB_MOD_NAME_ALT,XKB_STATE_MODS_EFFECTIVE))event(w,TEXT_INPUT,0,cp);
}
static void modifiers(void *arg,struct wl_keyboard *kb,uint32_t serial,uint32_t depressed,uint32_t latched,uint32_t locked,uint32_t group){
    struct Wayland *w=arg;if(w->state)xkb_state_update_mask(w->state,depressed,latched,locked,0,0,group);
}
static void repeat(void *arg,struct wl_keyboard *kb,int32_t rate,int32_t delay){}
static const struct wl_keyboard_listener keyboard_events={.keymap=keymap,.enter=key_enter,.leave=key_leave,.key=key,.modifiers=modifiers,.repeat_info=repeat};
static void caps(void *arg,struct wl_seat *seat,uint32_t c) {
    struct Wayland *w=arg;
    if((c&WL_SEAT_CAPABILITY_POINTER)&&!w->pointer) {
        w->pointer=wl_seat_get_pointer(seat);wl_pointer_add_listener(w->pointer,&pointer_events,w);
    } else if(!(c&WL_SEAT_CAPABILITY_POINTER)&&w->pointer){wl_pointer_destroy(w->pointer);w->pointer=NULL;}
    if((c&WL_SEAT_CAPABILITY_KEYBOARD)&&!w->keyboard) {
        w->keyboard=wl_seat_get_keyboard(seat);wl_keyboard_add_listener(w->keyboard,&keyboard_events,w);
    } else if(!(c&WL_SEAT_CAPABILITY_KEYBOARD)&&w->keyboard){wl_keyboard_destroy(w->keyboard);w->keyboard=NULL;}
}
static void seat_name(void *arg,struct wl_seat *seat,const char *name){}
static const struct wl_seat_listener seat_events={.capabilities=caps,.name=seat_name};
static void ping(void *arg,struct xdg_wm_base *shell,uint32_t serial){xdg_wm_base_pong(shell,serial);}
static const struct xdg_wm_base_listener shell_events={.ping=ping};
static void global(void *arg,struct wl_registry *r,uint32_t id,const char *type,uint32_t max) {
    struct Wayland *w=arg;
    if(!strcmp(type,wl_shm_interface.name)&&!w->shm) {
        w->shm=wl_registry_bind(r,id,&wl_shm_interface,1);
    }else if(!strcmp(type,wl_compositor_interface.name)&&!w->compositor) {
        w->compositor=wl_registry_bind(r,id,&wl_compositor_interface,max<6?max:6);w->compositor_id=id;
    }else if(!strcmp(type,xdg_wm_base_interface.name)&&!w->shell){
        w->shell=wl_registry_bind(r,id,&xdg_wm_base_interface,1);w->base_id=id;
        xdg_wm_base_add_listener(w->shell,&shell_events,w);
    }else if(!strcmp(type,wl_seat_interface.name)&&!w->seat){
        w->seat=wl_registry_bind(r,id,&wl_seat_interface,max<4?max:4);w->seat_id=id;
        wl_seat_add_listener(w->seat,&seat_events,w);
    }
}
static void removed(void *arg,struct wl_registry *r,uint32_t id){
    struct Wayland *w=arg;
    if(id==w->base_id || id==w->compositor_id)event(w,WINDOW_CLOSE,0,0);
    if(id==w->seat_id && w->seat){
        caps(w,w->seat,0);wl_seat_destroy(w->seat);w->seat=NULL;
    }
}
static const struct wl_registry_listener registry_events={.global=global,.global_remove=removed};
static void configure(void *arg,struct xdg_surface *xdg,uint32_t serial) {
    struct Wayland *w=arg;xdg_surface_ack_configure(xdg,serial);w->configured=true;
    struct Surface *s=&w->b->window;
    if (w->frame==1) {w->normal_w=s->w;w->normal_h=s->h;}
    if(w->next_frame==1 && (!w->next_w || !w->next_h)){w->next_w=w->normal_w;w->next_h=w->normal_h;}
    if(w->next_w>0 && w->next_h>0 && w->next_w<=32767 && w->next_h<=32767 &&
       (s->w!=w->next_w || s->h!=w->next_h || w->frame!=w->next_frame)){
        w->frame=w->next_frame;
        s->w=w->next_w;s->h=w->next_h;
        xdg_surface_set_window_geometry(w->xdg,0,0,s->w,s->h);
#ifndef CLYTH_SDK_SHM
        if(w->egl)wl_egl_window_resize(w->egl,s->w*s->scale,s->h*s->scale,0,0);
#endif
        event(w,WINDOW_SIZE,0,0);
    }
}
static const struct xdg_surface_listener surface_events={.configure=configure};
static void top_size(void *arg,struct xdg_toplevel *top,int32_t width,int32_t height,struct wl_array *states){
    struct Wayland *w=arg;w->next_w=width;w->next_h=height;
    uint32_t *item;w->next_frame=1;
    wl_array_for_each(item,states) {
        if(*item==XDG_TOPLEVEL_STATE_FULLSCREEN){w->next_frame=0;break;}
        if(*item==XDG_TOPLEVEL_STATE_MAXIMIZED)w->next_frame=2;
    }
    if(w->b->tracing)fprintf(stderr,"window-frame=%d size=%dx%d\n",w->next_frame,width,height);
}
static void top_close(void *arg,struct xdg_toplevel *top){event(arg,WINDOW_CLOSE,0,0);}
static const struct xdg_toplevel_listener top_events={.configure=top_size,.close=top_close};

static void output_change(void *arg, struct wl_surface *surface, struct wl_output *output) {}
static void output_hint(void *arg, struct wl_surface *surface, uint32_t transform) {}
static void preferred_scale(void *arg, struct wl_surface *surface, int32_t scale) {
    struct Wayland *w = arg;
    struct Surface *s = &w->b->window;
    if (s->fixed_scale || scale < 1 || scale > 4 || scale == s->scale) return;
    s->scale = scale;
    wl_surface_set_buffer_scale(surface, scale);
#ifndef CLYTH_SDK_SHM
    if (w->egl) wl_egl_window_resize(w->egl, s->w * scale, s->h * scale, 0, 0);
#endif
    event(w, WINDOW_EXPOSE, 0, 0);
}
static const struct wl_surface_listener buffer_events = {
    .enter=output_change, .leave=output_change,
    .preferred_buffer_scale=preferred_scale, .preferred_buffer_transform=output_hint
};

// Single-threaded default queue. A prepared read must be paired with a read
// or cancellation, including a timeout and an outbound-only wakeup.
static int dispatch_frame(struct Wayland *w) {
    if (!w->b->next_tick) return wl_display_dispatch(w->d);
    while (wl_display_prepare_read(w->d) != 0) {
        if (wl_display_dispatch_pending(w->d) < 0) return -1;
        flush_motion(w);
        if (w->b->window.closing || !w->b->next_tick) return 0;
    }
    short interests = POLLIN;
    if (wl_display_flush(w->d) < 0) {
        if (errno != EAGAIN) { wl_display_cancel_read(w->d); return -1; }
        interests |= POLLOUT;
    }
    int ready = wait_tick(w->b,wl_display_get_fd(w->d),interests);
    if (ready <= 0 || !(ready & POLLIN)) {
        wl_display_cancel_read(w->d);
        if (ready == 0) event(w,WINDOW_TICK,0,0);
        return ready;
    }
    if (wl_display_read_events(w->d) < 0) return -1;
    return wl_display_dispatch_pending(w->d);
}

int run_wayland(struct Bridge *b,const char *title,const char *atlas) {
    struct Wayland w={.b=b};struct Surface *s=&b->window;int rc=1;
    s->wayland_surface=true;
    w.d=wl_display_connect(NULL);w.keys=xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    if(!w.d || !w.keys)goto done;
    fprintf(stderr,"backend=Wayland (native xdg_toplevel)\n");
    w.registry=wl_display_get_registry(w.d);wl_registry_add_listener(w.registry,&registry_events,&w);
    if(wl_display_roundtrip(w.d)<0 || !w.compositor || !w.shell)goto done;
#ifdef CLYTH_SDK_SHM
    if(!w.shm)goto done;
#else
    if(!egl_start(s,EGL_PLATFORM_WAYLAND_EXT,w.d))goto done;
#endif
    w.surface=wl_compositor_create_surface(w.compositor);if(!w.surface)goto done;
    wl_surface_add_listener(w.surface,&buffer_events,&w);
    if(s->scale!=1 && wl_surface_get_version(w.surface)>=3)wl_surface_set_buffer_scale(w.surface,s->scale);
    else s->scale=1;
    w.frame=w.next_frame=1;w.normal_w=s->w;w.normal_h=s->h;
    if(w.shm) {
        w.cursor=wl_compositor_create_surface(w.compositor);
        w.theme=wl_cursor_theme_load(NULL,24*s->scale,w.shm);
    }
    w.xdg=xdg_wm_base_get_xdg_surface(w.shell,w.surface);xdg_surface_add_listener(w.xdg,&surface_events,&w);
    w.top=xdg_surface_get_toplevel(w.xdg);xdg_toplevel_add_listener(w.top,&top_events,&w);
    xdg_toplevel_set_min_size(w.top,240,128);
    xdg_toplevel_set_title(w.top,title);xdg_toplevel_set_app_id(w.top,"org.clyth.Graphics");
    xdg_surface_set_window_geometry(w.xdg,0,0,s->w,s->h);
    wl_surface_commit(w.surface);
    while(!w.configured)if(wl_display_dispatch(w.d)<0)goto done;
#ifdef CLYTH_SDK_SHM
    s->shm=w.shm;s->native_surface=w.surface;
    if(!gpu_start(b,atlas))goto done;
#else
    w.egl=wl_egl_window_create(w.surface,s->w*s->scale,s->h*s->scale);
    if(!w.egl || !egl_window(s,(EGLNativeWindowType)w.egl) || !gpu_start(b,atlas))goto done;
#endif
    w.ready=true;event(&w,WINDOW_SIZE,0,0);
    while(!s->closing) { if(dispatch_frame(&w)<0)goto done; flush_motion(&w);
#ifdef CLYTH_SDK_SHM
        if(!submit_shm(b))goto done;
#endif
    }
    rc=b->failed?1:0;
done:
#ifdef CLYTH_SDK_SHM
    if(rc)fprintf(stderr,"Wayland shared-memory presentation failed\n");
#else
    if(rc)fprintf(stderr,"Wayland/EGL initialization or presentation failed (EGL %x)\n",eglGetError());
#endif
    gpu_stop(b);
#ifndef CLYTH_SDK_SHM
    if(w.egl)wl_egl_window_destroy(w.egl);
#endif
    if(w.top)xdg_toplevel_destroy(w.top);
    if(w.xdg)xdg_surface_destroy(w.xdg);
    if(w.cursor)wl_surface_destroy(w.cursor);
    if(w.theme)wl_cursor_theme_destroy(w.theme);
    if(w.shm)wl_shm_destroy(w.shm);
    if(w.surface)wl_surface_destroy(w.surface);
    if(w.pointer)wl_pointer_destroy(w.pointer);
    if(w.keyboard)wl_keyboard_destroy(w.keyboard);
    if(w.seat)wl_seat_destroy(w.seat);
    if(w.shell)xdg_wm_base_destroy(w.shell);
    if(w.compositor)wl_compositor_destroy(w.compositor);
    if(w.registry)wl_registry_destroy(w.registry);
    xkb_state_unref(w.state);xkb_keymap_unref(w.map);xkb_context_unref(w.keys);
    if(w.d)wl_display_disconnect(w.d);
    return rc;
}
