#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Exercise actual Wayland seat events inside an isolated, nested Weston session."""
import argparse
import json
import os
import re
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import tempfile
import time

from Xlib import X, XK, display
from Xlib.ext import xtest

ROOT=Path(__file__).resolve().parents[1]


def wait(fn,what,timeout=10):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        result=fn()
        if result:return result
        time.sleep(.04)
    raise RuntimeError("Timed out waiting for "+what)


def stop(p):
    if p is not None and p.poll() is None:
        os.killpg(p.pid,signal.SIGTERM)
        try:p.wait(timeout=4)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL);p.wait()


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build",type=Path,required=True)
    ap.add_argument("--client",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--scratch-parent",type=Path,required=True,help="short writable directory for private display sockets")
    ap.add_argument("--weston-lib",type=Path,help="private musl Weston usr/lib path; default uses installed weston")
    args=ap.parse_args()
    out=args.out.resolve();out.mkdir(exist_ok=True,parents=True)
    audit=out/"client.jsonl"
    if audit.exists():audit.unlink()
    parent=os.environ.copy()
    dnum=next(n for n in range(151,201) if not Path(f"/tmp/.X11-unix/X{n}").exists() and not Path(f"/tmp/.X{n}-lock").exists())
    nested=f":{dnum}"
    with tempfile.TemporaryDirectory(prefix="gui-",dir=args.scratch_parent.resolve()) as home:
        home=Path(home);auth=home/"Xauthority";auth.touch(mode=0o600)
        subprocess.run(["xauth","-f",auth,"add",nested,".",secrets.token_hex(16)],check=True)
        env=dict(parent,DISPLAY=nested,XAUTHORITY=str(auth),XDG_RUNTIME_DIR=str(home),
                 XDG_CONFIG_HOME=str(home/"cfg"),XDG_DATA_HOME=str(home/"data"),XDG_CACHE_HOME=str(home/"cache"),
                 XDG_STATE_HOME=str(home/"state"),CLYTH_GPU_TRACE="1",XDG_SESSION_TYPE="wayland")
        for k in ("WAYLAND_DISPLAY","WAYLAND_SOCKET","SESSION_MANAGER","DBUS_SESSION_BUS_ADDRESS"):
            env.pop(k,None)
        # No test input is sent to the parent desktop. The input connection is
        # authenticated against this private Xephyr instance and only this instance.
        xe=kw=app=None;conn=None
        with (out/"xephyr.log").open("w") as xlog,(out/"weston.log").open("w") as klog,(out/"display.log").open("w") as plog:
            try:
                xe=subprocess.Popen(["Xephyr",nested,"-auth",auth,"-screen","1160x760","-nolisten","tcp","-no-host-grab","-title","Isolated Clyth Wayland test"],env=parent,stdout=xlog,stderr=xlog,start_new_session=True)
                os.environ["XAUTHORITY"]=str(auth)
                def connect():
                    try:return display.Display(nested)
                    except Exception:return None
                conn=wait(connect,"private X display")
                assert conn.get_display_name()==nested
                launch=["weston"]
                weston_env=dict(env)
                if args.weston_lib:
                    lib=args.weston_lib.resolve();r=Path(parent["CLYTH_MUSL_ROOT"])
                    launch=[r/"lib/ld-musl-x86_64.so.1","--library-path",f"{lib}:{lib}/weston:{r}/usr/lib:{r}/lib",lib.parent/"bin/weston"]
                    weston_env["WESTON_MODULE_MAP"]=f"x11-backend.so={lib}/libweston-14/x11-backend.so;kiosk-shell.so={lib}/weston/kiosk-shell.so"
                    weston_env["XKB_CONFIG_ROOT"]=str(r/"usr/share/X11/xkb")
                kw=subprocess.Popen([*launch,"--backend=x11","--renderer=pixman","--shell=kiosk-shell.so",
                    "--socket=clyth-test","--width=1160","--height=760","--no-config","--idle-time=0"],
                    env=weston_env,stdout=klog,stderr=klog,start_new_session=True)
                wait(lambda: (home/"clyth-test").is_socket(),"private Wayland socket")
                env["WAYLAND_DISPLAY"]="clyth-test"
                def globals_ready():
                    if kw.poll() is not None:
                        raise RuntimeError("Private Weston exited "+str(kw.returncode))
                    observed=subprocess.run(["wayland-info"],env=env,capture_output=True,text=True,timeout=5)
                    (out/"globals.log").write_text(observed.stdout+observed.stderr)
                    return "xdg_wm_base" in observed.stdout and "wl_seat" in observed.stdout
                wait(globals_ready,"Wayland shell and seat globals")
                app=subprocess.Popen([ROOT/"run-presenter.sh",args.build.resolve(),"--backend","wayland","--title","Clyth private input test",
                    "--",sys.executable,ROOT/"tests/observe-client.py",audit,args.client.resolve()],env=dict(env,WAYLAND_DEBUG="1"),stdout=plog,stderr=plog,start_new_session=True)
                def state(test):
                    if not audit.exists():return None
                    rows=[]
                    for line in audit.read_bytes().splitlines():
                        try:r=json.loads(line)
                        except ValueError:continue
                        if "rows" in r:rows.append(r)
                    return rows[-1] if rows and test(rows[-1]) else None
                def row(s,t):return next((r for r in s["rows"] if r["text"]==t),None)
                s=wait(lambda:state(lambda s:row(s,"Compiler")),"real client's first scene")
                wait(lambda:"draw=1" in (out/"display.log").read_text(),"Wayland EGL")
                # Weston's nested output is the only sizable X11 window on this
                # private display. Map output-local input through its X position.
                root=conn.screen().root
                def output():
                    for w in root.query_tree().children:
                        a=w.get_attributes();g=w.get_geometry()
                        if a.map_state==X.IsViewable and g.width>=800 and g.height>=500:return w
                win=wait(output,"private compositor output")
                conn.set_input_focus(win,X.RevertToParent,X.CurrentTime);conn.sync()
                def key(name):
                    k=conn.keysym_to_keycode(XK.string_to_keysym(name));assert k
                    xtest.fake_input(conn,X.KeyPress,k);xtest.fake_input(conn,X.KeyRelease,k);conn.sync();time.sleep(.035)
                def pointer(r,button):
                    # The test compositor uses the kiosk shell and gives the client the full output.
                    pos=root.translate_coords(win,0,0)
                    local_x=r["x"]+r["w"]//2;local_y=r["y"]+r["h"]//2
                    x=pos.x+local_x;y=pos.y+local_y
                    # A newly mapped or resized surface may still have a pending
                    # commit. Wait for the compositor to deliver motion in the
                    # target coordinate space before sending the button press.
                    for attempt in range(5):
                        mark=(out/"display.log").stat().st_size
                        xtest.fake_input(conn,X.MotionNotify,x=x-1,y=y)
                        conn.sync();time.sleep(.06)
                        xtest.fake_input(conn,X.MotionNotify,x=x,y=y)
                        conn.sync();time.sleep(.08)
                        new=(out/"display.log").read_bytes()[mark:].decode()
                        coords=re.findall(r"wl_pointer#\d+\.(?:motion|enter)\([^)]*?, ([-\d.]+), ([-\d.]+)\)",new)
                        if not coords:continue
                        px,py=map(float,coords[-1])
                        if abs(local_x-px)<=3 and abs(local_y-py)<=3:break
                        x+=round(local_x-px);y+=round(local_y-py)
                    else:
                        raise RuntimeError("The private compositor did not place the pointer inside the requested component")
                    xtest.fake_input(conn,X.ButtonPress,button);conn.sync();time.sleep(.04)
                    xtest.fake_input(conn,X.ButtonRelease,button);conn.sync()
                # Tab starts at the first focusable component, the text field.
                pointer(next(r for r in s["rows"] if r["role"]==17),1)
                wait(lambda: audit.exists() and '"input": [1, 5,' in audit.read_text(),"Wayland pointer focus")
                key("g")
                s=wait(lambda:state(lambda s:row(s,"Current filter: g")),"Wayland keyboard text")
                assert [r["text"] for r in s["rows"] if r["role"]==15]==["Debugger","Graphics","Package manager"]
                key("Tab");key("space")
                s=wait(lambda:state(lambda s:s["theme"]==1 and row(s,"[x] Light theme")),"Wayland keyboard checkbox")
                key("Tab");key("Return")
                s=wait(lambda:state(lambda s:s["theme"]==1 and row(s,"Current filter: All packages")),"reset action")
                pointer(row(s,"Compiler"),5)
                s=wait(lambda:state(lambda s:next((r["text"] for r in s["rows"] if r["role"]==15),None)=="Standard library"),"Wayland scroll")
                pointer(row(s,"Graphics"),1)
                s=wait(lambda:state(lambda s:row(s,"Graphics") and row(s,"Graphics")["state"]==1),"Wayland pointer selection")
                win.configure(width=960,height=640);conn.sync()
                s=wait(lambda:state(lambda s:s["rows"][0]["w"]==960 and s["rows"][0]["h"]==640),"Wayland compositor resize")
                wait(lambda:"viewport=960x640" in (out/"display.log").read_text(),"resized GPU surface")
                if "llvmpipe" in (out/"display.log").read_text():
                    wait(lambda:re.search(r"create_buffer\([^\n]*960, 640,", (out/"display.log").read_text()),"compositor-visible 960×640 SHM buffer")
                time.sleep(.15)
                pointer(row(s,"Close"),1)
                assert app.wait(timeout=5)==0
                print("Native Wayland xdg_toplevel resized to 960x640 and received keyboard focus/text, checkbox/reset activation, scroll and pointer selection in a private compositor. All three application processes exited cleanly.")
            finally:
                stop(app);stop(kw);stop(xe)
                if conn:
                    try:conn.close()
                    except Exception:pass


if __name__=="__main__":
    main()
