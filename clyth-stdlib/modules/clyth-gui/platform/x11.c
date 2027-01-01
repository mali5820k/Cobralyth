// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-License-Identifier: MIT
#include "display.h"
#ifndef CLYTH_SDK_GLX
#include <EGL/eglext.h>
#endif
#include <X11/Xlib.h>
#include <X11/cursorfont.h>
#include <X11/Xutil.h>
#include <X11/XKBlib.h>
#include <X11/Xresource.h>
#ifndef CLYTH_SDK_GLX
#include <xkbcommon/xkbcommon.h>
#endif
#include <locale.h>
#include <stdlib.h>
#include <string.h>

static int desktop_scale(Display *display) {
    const char *settings = XResourceManagerString(display);
    if (!settings) return 1;
    XrmInitialize();
    XrmDatabase db = XrmGetStringDatabase(settings);
    if (!db) return 1;
    char *type = NULL;
    XrmValue value = {0};
    int scale = 1;
    if (XrmGetResource(db, "Xft.dpi", "Xft.Dpi", &type, &value) && value.addr) {
        double dpi = strtod(value.addr, NULL);
        if (dpi >= 48 && dpi <= 768) {
            int rounded = (int)(dpi / 96.0 + 0.5);
            scale = rounded < 1 ? 1 : rounded > 4 ? 4 : rounded;
        }
    }
    XrmDestroyDatabase(db);
    return scale;
}

int run_x11(struct Bridge *b,const char *title,const char *atlas) {
    struct Surface *s=&b->window;
    Display *d=XOpenDisplay(NULL);
    if(!d){fprintf(stderr,"X11 display unavailable\n");return 1;}
    if(!s->fixed_scale)s->scale=desktop_scale(d);
    fprintf(stderr,"backend=X11 display=%s scale=%d\n",DisplayString(d),s->scale);
    Cursor arrow=XCreateFontCursor(d,XC_left_ptr),text=XCreateFontCursor(d,XC_xterm);bool editing=false;
    int rc=1;Window win=0;Colormap colors=0;XVisualInfo *visual=NULL;
#ifdef CLYTH_SDK_GLX
    XIM im=NULL;XIC ic=NULL;
    int attrs[]={GLX_RGBA,GLX_DOUBLEBUFFER,GLX_RED_SIZE,8,GLX_GREEN_SIZE,8,GLX_BLUE_SIZE,8,None};
    visual=glXChooseVisual(d,DefaultScreen(d),attrs);
    if(!visual)goto done;
    s->xdisplay=d;
#else
    if(!egl_start(s,EGL_PLATFORM_X11_EXT,d))goto done;
    EGLint id=0;
    if(!eglGetConfigAttrib(s->display,s->config,EGL_NATIVE_VISUAL_ID,&id))goto done;
    XVisualInfo want={.visualid=(VisualID)id};int count=0;
    visual=XGetVisualInfo(d,VisualIDMask,&want,&count);
    if(!visual || count<1)goto done;
#endif
    Window root=RootWindow(d,visual->screen);
    colors=XCreateColormap(d,root,visual->visual,AllocNone);
    XSetWindowAttributes opts={.colormap=colors,.border_pixel=0,
        .event_mask=ExposureMask|StructureNotifyMask|KeyPressMask|ButtonPressMask|ButtonReleaseMask|PointerMotionMask};
    win=XCreateWindow(d,root,0,0,s->w*s->scale,s->h*s->scale,0,visual->depth,InputOutput,visual->visual,
                      CWColormap|CWBorderPixel|CWEventMask,&opts);
    if(!win)goto done;
    XDefineCursor(d,win,arrow);
    XStoreName(d,win,title);
    XClassHint cls={.res_name="clyth-graphics",.res_class="ClythGraphics"};XSetClassHint(d,win,&cls);
    Atom close=XInternAtom(d,"WM_DELETE_WINDOW",False);XSetWMProtocols(d,win,&close,1);
    XMapWindow(d,win);XFlush(d);
#ifdef CLYTH_SDK_GLX
    s->xwindow=win;s->glx=glXCreateContext(d,visual,NULL,True);
    if(!s->glx || !glXMakeCurrent(d,win,s->glx))goto done;
    setlocale(LC_CTYPE,"");
    XSetLocaleModifiers("");
    im=XOpenIM(d,NULL,NULL,NULL);
    if(im)ic=XCreateIC(im,XNInputStyle,XIMPreeditNothing|XIMStatusNothing,XNClientWindow,win,XNFocusWindow,win,NULL);
    if(ic)XSetICFocus(ic);
    fprintf(stderr,"presentation=SDK GLX\n");
#else
    if(!egl_window(s,(EGLNativeWindowType)win))goto done;
#endif
    if(!gpu_start(b,atlas))goto done;
    send_input(b,WINDOW_SIZE,0,0,0,0);
    while(!s->closing) {
        if(editing!=s->text_cursor) {
            editing=s->text_cursor;XDefineCursor(d,win,editing?text:arrow);XFlush(d);
        }
        if (b->next_tick && (!XPending(d) || now_ms()>=b->next_tick)) {
            int ready=wait_tick(b,ConnectionNumber(d),POLLIN);
            if (ready<0) goto done;
            if (!ready) { send_input(b,WINDOW_TICK,0,0,0,0); continue; }
        }
        XEvent e;XNextEvent(d,&e);
        switch(e.type) {
        case ClientMessage:
            if((Atom)e.xclient.data.l[0]==close)send_input(b,WINDOW_CLOSE,0,0,0,0);
            break;
        case DestroyNotify:
            win=0;send_input(b,WINDOW_CLOSE,0,0,0,0);break;
        case ConfigureNotify: {
            int w=e.xconfigure.width/s->scale,h=e.xconfigure.height/s->scale;
            if(w>0 && h>0 && (s->w!=w || s->h!=h)) {
                s->w=w;s->h=h;send_input(b,WINDOW_SIZE,0,0,0,0);
            }break;
        }
        case Expose: if(e.xexpose.count==0)send_input(b,WINDOW_EXPOSE,0,0,0,0);break;
        case MotionNotify: {
            // Keep the newest contiguous motion. Never cross a button,
            // keyboard, resize or other event in the X11 queue.
            int pending=XPending(d);
            while (pending-->0) {
                XEvent next;
                XPeekEvent(d,&next);
                if (next.type!=MotionNotify || next.xmotion.window!=win ||
                    next.xmotion.state!=e.xmotion.state) break;
                XNextEvent(d,&e);
            }
            send_input(b,POINTER_MOVE,0,0,e.xmotion.x/s->scale,e.xmotion.y/s->scale);
            break;
        }
        case ButtonPress: case ButtonRelease: {
            XButtonEvent *a=&e.xbutton;
            if(a->button==Button1)send_input(b,e.type==ButtonPress?POINTER_DOWN:POINTER_UP,0,0,a->x/s->scale,a->y/s->scale);
            else if(e.type==ButtonPress && (a->button==Button4||a->button==Button5))
                send_input(b,POINTER_WHEEL,0,a->button==Button4?1:-1,a->x/s->scale,a->y/s->scale);
            break;
        }
        case KeyPress: {
            KeySym sym=0;unsigned consumed=0;
            if(!XkbLookupKeySym(d,e.xkey.keycode,e.xkey.state,&consumed,&sym))break;
            int code=native_key(sym);
            if(code>=0)send_input(b,KEY_PRESS,code,(e.xkey.state&ShiftMask)!=0,0,0);
#ifdef CLYTH_SDK_GLX
            // Xlib's input context handles the locale keymap and compose.
            // Legacy keysyms for non-Latin layouts are translated here by XIM.
            if ((e.xkey.state&(ControlMask|Mod1Mask)) || s->closing)break;
            wchar_t text[64];
            Status status=XLookupNone;
            int length=ic?XwcLookupString(ic,&e.xkey,text,64,NULL,&status):0;
            if(length>0 && length<=64 && (status==XLookupChars || status==XLookupBoth)) {
                for(int at=0;at<length;at++){
                    uint32_t ch=(uint32_t)text[at];
                    if(ch>=32 && ch<=0x10ffff && !(ch>=0xd800 && ch<=0xdfff))
                        send_input(b,TEXT_INPUT,0,(int)ch,0,0);
                }
                break;
            }
            uint32_t cp=sym<=255?(uint32_t)sym:(sym>>24)==1?(uint32_t)(sym&0xffffff):0;
#else
            uint32_t cp=xkb_keysym_to_utf32((xkb_keysym_t)sym);
#endif
            if(cp>=32 && !(e.xkey.state&(ControlMask|Mod1Mask)) && !s->closing)
                send_input(b,TEXT_INPUT,0,(int)cp,0,0);
            break;
        }
        }
    }
    rc=b->failed?1:0;
done:
#ifdef CLYTH_SDK_GLX
    if(ic)XDestroyIC(ic);
    if(im)XCloseIM(im);
    if(rc)fprintf(stderr,"SDK X11/GLX initialization or presentation failed\n");
#else
    if(rc)fprintf(stderr,"X11/EGL initialization or presentation failed (EGL %x)\n",eglGetError());
#endif
    gpu_stop(b);
    if(win)XDestroyWindow(d,win);
    if(colors)XFreeColormap(d,colors);
    if(visual)XFree(visual);
    if(arrow)XFreeCursor(d,arrow);if(text)XFreeCursor(d,text);
    XCloseDisplay(d);return rc;
}
