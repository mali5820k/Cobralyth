#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Send input events only to the identified test window and inspect the client's real frames."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

from Xlib import X, XK, display, protocol

ROOT=Path(__file__).resolve().parents[1]


def wait(fn,description,timeout=6):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        result=fn()
        if result:
            return result
        time.sleep(.03)
    raise RuntimeError("Timed out waiting for "+description)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build",type=Path,required=True)
    ap.add_argument("--client",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--invoice-workshop",type=Path,help="use the qualified CDB invoice workshop and CDB GUI as --client")
    ap.add_argument("--session-host",type=Path,help="installed CDB session host for genuine replay and branching")
    ap.add_argument("--recorder",type=Path,help="compiled invoice.clyth")
    args=ap.parse_args()
    out=args.out.resolve();out.mkdir(exist_ok=True,parents=True)
    title="Clyth GUI input qualification "+str(os.getpid())
    audit=out/"client.jsonl"
    if audit.exists(): audit.unlink()
    conn=display.Display()
    root=conn.screen().root
    def find():
        clients=root.get_full_property(conn.intern_atom("_NET_CLIENT_LIST"),X.AnyPropertyType)
        if clients is not None:
            for value in clients.value:
                win=conn.create_resource_object("window",value)
                if win.get_wm_name()==title: return win
        for win in root.query_tree().children:
            if win.get_wm_name()==title: return win
        return None
    def latest():
        if not audit.exists():return []
        rows=[]
        for line in audit.read_bytes().splitlines():
            try: row=json.loads(line)
            except ValueError: continue
            if "rows" in row: rows.append(row)
        return rows
    def state(fn,desc):
        def matches():
            states=latest()
            return states[-1] if states and fn(states[-1]) else None
        return wait(matches,desc)
    def item(s,text):
        return next((r for r in s["rows"] if r["text"]==text),None)
    client_args=[args.client.resolve()]
    presenter_args=[]
    if args.invoice_workshop:
        w=args.invoice_workshop.resolve(strict=True)
        if not args.session_host or not args.recorder:
            ap.error("invoice qualification uses --session-host and --recorder")
        directory=out/("session-"+str(os.getpid()))
        directory.mkdir()
        original=directory/"ordinary.cdbt";branch=directory/"five.cdbt"
        subprocess.run([args.recorder.resolve(),original,"4"],check=True)
        client_args.insert(0,args.session_host.resolve())
        client_args.extend([original,"--source",w/"workshop/invoice.clyth",
                            "--recorder",args.recorder.resolve(),"--output",branch])
        presenter_args.extend(["--snapshot-latest",out/"current.ppm"])
    with (out/"display.log").open("w") as log:
        p=subprocess.Popen([ROOT/"run-presenter.sh",args.build.resolve(),"--backend","x11","--title",title,
            *presenter_args,"--",sys.executable,ROOT/"tests/observe-client.py",audit,*client_args],
            env=dict(os.environ,CLYTH_GPU_TRACE="1"),stdout=log,stderr=log,start_new_session=True)
        try:
            win=wait(find,"the named X11 window")
            if args.invoice_workshop:
                width,height=1160,760
            else:
                width,height=840,620
            win.configure(width=width,height=height);conn.sync()
            s=state((lambda s:item(s,"Step 0 of 20")) if args.invoice_workshop else
                    (lambda s:s["rows"][0]["w"]==width and s["rows"][0]["h"]==height),"the client layout")
            def event(cls,mask,x=0,y=0,detail=0,modifiers=0):
                ev=cls(time=X.CurrentTime,root=root,window=win,child=X.NONE,root_x=x,root_y=y,
                       event_x=x,event_y=y,state=modifiers,detail=detail,same_screen=1)
                win.send_event(ev,event_mask=mask,propagate=False);conn.sync()
            def click(row):
                x=row["x"]+row["w"]//2;y=row["y"]+row["h"]//2
                event(protocol.event.MotionNotify,X.PointerMotionMask,x,y)
                event(protocol.event.ButtonPress,X.ButtonPressMask,x,y,1)
                event(protocol.event.ButtonRelease,X.ButtonReleaseMask,x,y,1)
            def key(name):
                keycode=conn.keysym_to_keycode(XK.string_to_keysym(name))
                assert keycode
                event(protocol.event.KeyPress,X.KeyPressMask,detail=keycode)
            if args.invoice_workshop:
                from PIL import Image
                def activate(s,id,condition):
                    row=next(r for r in s["rows"] if r["id"]==id)
                    mark=(out/"display.log").stat().st_size
                    click(row)
                    s=state(condition,"CDB action "+str(id))
                    wait(lambda: "event=4" in (out/"display.log").read_bytes()[mark:].decode(),"completed button-up draw")
                    return s
                def save(name):
                    with Image.open(out/"current.ppm") as pixels:
                        pixels.save(out/name)
                s=activate(s,10013,lambda t:item(t,"Step 13 of 20"))
                assert item(s,"total = 30") and item(s,"preview") and item(s,"Object 1   ·   Owner paid")
                save("invoice-ownership.png")
                s=activate(s,21,lambda t:item(t,"Frame 1   checkout"))
                s=activate(s,22,lambda t:item(t,"Thread 1   checkout"))
                row=next(r for r in s["rows"] if r["role"]==19 and r["text"]=="66")
                s=activate(s,row["id"],lambda t:any(r["text"].startswith("Breakpoint") and r["text"].endswith(":66") for r in t["rows"]))
                save("invoice-breakpoint.png")
                s=activate(s,2,lambda t:item(t,"Step 14 of 20"))
                s=activate(s,1,lambda t:item(t,"Step 13 of 20"))
                s=activate(s,30,lambda t:item(t,"Branch with new input"))
                s=activate(s,33,lambda t:item(t,"Run replay"))
                s=activate(s,53,lambda t:any("Replay verified." in r["text"] for r in t["rows"]))
                s=activate(s,30,lambda t:item(t,"Branch with new input"))
                s=activate(s,34,lambda t:item(t,"Create branch"))
                field=next(r for r in s["rows"] if r["id"]==51)
                assert field["text"]=="4"
                click(field);key("BackSpace");key("5")
                state(lambda t:any(r["id"]==51 and r["text"]=="5" for r in t["rows"]),"updated branch input")
                save("invoice-branch-dialog.png")
                s=activate(s,53,lambda t:any("Branch saved." in r["text"] for r in t["rows"]))
                assert branch.is_file()
                cli=args.session_host.resolve().with_name("cdb")
                result=subprocess.check_output([cli,"get",branch,"13","1","total"],text=True)
                assert "37" in result,result
                (out/"branch-result.txt").write_text(result)
                close=protocol.event.ClientMessage(window=win,client_type=conn.intern_atom("WM_PROTOCOLS"),
                    data=(32,[conn.intern_atom("WM_DELETE_WINDOW"),X.CurrentTime,0,0,0]))
                win.send_event(close,event_mask=0);conn.flush()
                assert p.wait(timeout=5)==0
                print("CDB invoice: scrubbed to 13, read total=30, inspected the owner, view, stack and thread, set line 66, stepped both ways and replayed the original and saved a verified quantity-5 branch with total=37.")
                return
            field=next(r for r in s["rows"] if r["role"]==17)
            click(field);key("g")
            s=state(lambda s:item(s,"Current filter: g"),"pointer focus and text input")
            assert [r["text"] for r in s["rows"] if r["role"]==15]==["Debugger","Graphics","Package manager"]
            key("Tab");key("space")
            s=state(lambda s:s["theme"]==1 and item(s,"[x] Light theme"),"keyboard focus and checkbox activation")
            key("Tab");key("Return")
            s=state(lambda s:s["theme"]==1 and item(s,"Current filter: All packages"),"keyboard activation of reset")
            first=item(s,"Compiler")
            event(protocol.event.ButtonPress,X.ButtonPressMask,first["x"]+8,first["y"]+8,5)
            s=state(lambda s:s["theme"]==1 and next((r["text"] for r in s["rows"] if r["role"]==15),None)=="Standard library","wheel scroll")
            click(item(s,"Graphics"))
            s=state(lambda s:item(s,"Graphics") and item(s,"Graphics")["state"]==1,"selected row")
            click(item(s,"Close"))
            assert p.wait(timeout=5)==0
            print("X11 resized to 840x620, received targeted pointer and keyboard input, filtered, switched theme, reset, scrolled, selected and exited cleanly.")
        finally:
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGTERM);p.wait(timeout=4)
            conn.close()


if __name__=="__main__":
    main()
