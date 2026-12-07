#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2022 Muhammad H. Ali (mali5820k)
# SPDX-License-Identifier: MIT
"""Extract unchanged upstream CPU functions; record rlgl commands, no fake window."""
import argparse,hashlib,json,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();r=Path(__file__).resolve().parents[2];out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
for name in ['module-src','third-party','scripts']:shutil.copytree(r/name,out/name,dirs_exist_ok=True)
m=out/'module-src/runtime/raylib_reference';(m/'src').mkdir(parents=True,exist_ok=True);(m/'c-binding/src').mkdir(parents=True,exist_ok=True);(m/'licenses').mkdir(exist_ok=True)
up=r/'ecosystem/upstream/raylib';source=(up/'src/rshapes.c').read_text()
names=['CheckCollisionPointRec','CheckCollisionPointCircle','CheckCollisionPointTriangle','CheckCollisionRecs','CheckCollisionCircles','CheckCollisionCircleRec','GetCollisionRec','DrawLineV','DrawTriangle','DrawRectanglePro']
parts=[];hashes={}
for name in names:
 import re
 match=re.search(r'^(?:bool|void|Rectangle) '+name+r'\(',source,re.M);assert match,name
 start=match.start();cur=source.index('{',match.end());depth=1;end=cur+1
 while depth:
  if source[end]=='{':depth+=1
  if source[end]=='}':depth-=1
  end+=1
 text=source[start:end];parts.append(text);hashes[name]=hashlib.sha256(text.encode()).hexdigest()
prefix='\n'.join('#define '+n+' upstream_'+n for n in names)+'\n#include "raylib.h"\n#include <math.h>\n#include <stdint.h>\n#define RL_LINES 1\n#define RL_TRIANGLES 4\n#define DEG2RAD (3.14159265358979323846f/180.0f)\n'
prefix+='''static float vertices[1024];static uint32_t colors[512];static int modes[512],count,mode;static uint32_t color;
static void rlBegin(int m){mode=m;}static void rlEnd(void){}
static void rlColor4ub(unsigned char r,unsigned char g,unsigned char b,unsigned char a){color=(uint32_t)r|((uint32_t)g<<8)|((uint32_t)b<<16)|((uint32_t)a<<24);}
static void rlVertex2f(float x,float y){if(count<512){vertices[count*2]=x;vertices[count*2+1]=y;colors[count]=color;modes[count++]=mode;}}
'''
suffix='''
int32_t rlc_collision(int32_t kind,const float *v){Vector2 p={v[0],v[1]},q={v[2],v[3]},r={v[4],v[5]},s={v[6],v[7]};Rectangle a={v[2],v[3],v[4],v[5]},b={v[6],v[7],v[8],v[9]};
switch(kind){case 0:return CheckCollisionPointRec(p,a);case 1:return CheckCollisionPointCircle(p,q,v[4]);case 2:return CheckCollisionPointTriangle(p,q,r,s);case 3:return CheckCollisionRecs(a,b);case 4:return CheckCollisionCircles(p,v[4],q,v[5]);case 5:return CheckCollisionCircleRec(p,v[6],a);}return 0;}
void rlc_overlap(const float*v,float*out){Rectangle a={v[2],v[3],v[4],v[5]},b={v[6],v[7],v[8],v[9]},c=GetCollisionRec(a,b);out[0]=c.x;out[1]=c.y;out[2]=c.width;out[3]=c.height;}
void rlc_draw(float rotation){count=0;Color c={17,93,201,255};DrawLineV((Vector2){1,2},(Vector2){3,4},c);DrawTriangle((Vector2){-1,2},(Vector2){3,-4},(Vector2){9,6},c);DrawRectanglePro((Rectangle){7,9,23,17},(Vector2){3,5},rotation,c);}
int32_t rlc_count(void){return count;}float rlc_coordinate(int32_t i){return vertices[i];}uint32_t rlc_color(int32_t i){return colors[i];}int32_t rlc_mode(int32_t i){return modes[i];}
int32_t rlc_hit(float x,float y){return CheckCollisionPointRec((Vector2){x,y},(Rectangle){-100,-50,200,100});}
'''
(m/'c-binding/src/reference.c').write_text(prefix+'\n\n'.join(parts)+suffix)
shutil.copy2(up/'src/raylib.h',m/'c-binding/src/raylib.h');shutil.copy2(up/'LICENSE',m/'licenses/raylib-LICENSE')
(m/'src/reference.clyth').write_text('''extern C int32 rlc_collision(int32 kind,float32* values)
extern C void rlc_overlap(float32* values,float32* output)
extern C void rlc_draw(float32 rotation)
extern C int32 rlc_count()
extern C float32 rlc_coordinate(int32 i)
extern C uint32 rlc_color(int32 i)
extern C int32 rlc_mode(int32 i)
extern C int32 rlc_hit(float32 x,float32 y)
''')
(m/'project.json').write_text('{"ProjectName":"raylib_reference","ProjectType":"Module","Version":"5.5","Entry":"src/reference.clyth","License":"Zlib","LicensePath":"licenses/raylib-LICENSE"}')
(m/'package.json').write_text('{"Dependencies":[]}')
(out/'reference.json').write_text(json.dumps({'upstream_revision':'c1ab645ca298a2801097931d1079b10ff7eb9df8','function_text_sha256':hashes,'backend':'CPU command recording, not window or GPU validation'},indent=2));print(out)
# Exact input-query bodies from rcore, with a deterministic state injection seam.
core=(up/'src/rcore.c').read_text();input_names=['IsKeyPressed','IsKeyPressedRepeat','IsKeyDown','IsKeyReleased','IsKeyUp','IsMouseButtonPressed','IsMouseButtonDown','IsMouseButtonReleased','IsMouseButtonUp','IsGamepadAvailable','IsGamepadButtonPressed','IsGamepadButtonDown','IsGamepadButtonReleased','IsGamepadButtonUp','GetGamepadAxisMovement']
input_parts=[]
for name in input_names:
 match=re.search(r'^(?:bool|float) '+name+r'\(',core,re.M);assert match,name
 start=match.start();cur=core.index('{',match.end());depth=1;end=cur+1
 while depth:
  if core[end]=='{':depth+=1
  if core[end]=='}':depth-=1
  end+=1
 text=core[start:end];input_parts.append(text);hashes[name]=hashlib.sha256(text.encode()).hexdigest()
input_prefix='\n'.join('#define '+n+' upstream_'+n for n in input_names)+'''
#define MAX_KEYBOARD_KEYS 512
#define MAX_GAMEPADS 4
#define MAX_GAMEPAD_BUTTONS 32
#define MAX_GAMEPAD_AXIS 8
static struct {struct {
 struct {unsigned char previousKeyState[512],currentKeyState[512],keyRepeatInFrame[512];} Keyboard;
 struct {unsigned char previousButtonState[8],currentButtonState[8];} Mouse;
 struct {unsigned char previousTouchState[8],currentTouchState[8];} Touch;
 struct {bool ready[4];unsigned char previousButtonState[4][32],currentButtonState[4][32];float axisState[4][8];} Gamepad;
} Input;} CORE;
'''
input_suffix='''
void rlc_input_set(int k,int i,int current,int previous,int repeat){switch(k){
case 0:CORE.Input.Keyboard.currentKeyState[i]=current;CORE.Input.Keyboard.previousKeyState[i]=previous;CORE.Input.Keyboard.keyRepeatInFrame[i]=repeat;break;
case 1:CORE.Input.Mouse.currentButtonState[i]=current;CORE.Input.Mouse.previousButtonState[i]=previous;break;
case 2:CORE.Input.Touch.currentTouchState[i]=current;CORE.Input.Touch.previousTouchState[i]=previous;break;
case 3:CORE.Input.Gamepad.currentButtonState[i/32][i%32]=current;CORE.Input.Gamepad.previousButtonState[i/32][i%32]=previous;break;
case 4:CORE.Input.Gamepad.ready[i]=current;break;}}
void rlc_axis_set(int gamepad,int axis,float value){CORE.Input.Gamepad.axisState[gamepad][axis]=value;}
int rlc_input_query(int kind,int index){switch(kind){case 0:return IsKeyPressed(index);case 1:return IsKeyPressedRepeat(index);case 2:return IsKeyDown(index);case 3:return IsKeyReleased(index);case 4:return IsKeyUp(index);case 5:return IsMouseButtonPressed(index);case 6:return IsMouseButtonDown(index);case 7:return IsMouseButtonReleased(index);case 8:return IsMouseButtonUp(index);}return 0;}
int rlc_gamepad_query(int kind,int gamepad,int button){switch(kind){case 0:return IsGamepadAvailable(gamepad);case 1:return IsGamepadButtonPressed(gamepad,button);case 2:return IsGamepadButtonDown(gamepad,button);case 3:return IsGamepadButtonReleased(gamepad,button);case 4:return IsGamepadButtonUp(gamepad,button);}return 0;}
float rlc_axis(int gamepad,int axis){return GetGamepadAxisMovement(gamepad,axis);}
'''
f=m/'c-binding/src/reference.c';f.write_text(f.read_text()+input_prefix+'\n\n'.join(input_parts)+input_suffix)
f=m/'src/reference.clyth';f.write_text(f.read_text()+'''extern C void rlc_input_set(int32 kind,int32 index,int32 current,int32 previous,int32 repeat)
extern C void rlc_axis_set(int32 gamepad,int32 axis,float32 value)
extern C int32 rlc_input_query(int32 kind,int32 index)
extern C int32 rlc_gamepad_query(int32 kind,int32 gamepad,int32 button)
extern C float32 rlc_axis(int32 gamepad,int32 axis)
''')
(out/'reference.json').write_text(json.dumps({'upstream_revision':'c1ab645ca298a2801097931d1079b10ff7eb9df8','function_text_sha256':hashes,'backend':'CPU commands and injected input states; no window/GPU/device polling validation'},indent=2))
