#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Muhammad H. Ali
# SPDX-License-Identifier: MIT
"""Regenerate the GPU alpha atlas and metrics from the original, pinned fonts."""
import hashlib
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

root=Path(__file__).resolve().parents[1]
fonts=["Inter-Regular.ttf","Inter-SemiBold.ttf","LiberationMono-Regular.ttf"]
# Pack glyphs into one 2048 × 1024 texture. The presenter checks this device limit.
points=[*range(256),*range(0x370,0x400),*range(0x400,0x500),*range(0x2000,0x2070),
        *range(0x2190,0x219a),0x2713]
atlas=Image.new("L",(2048,1024))
x=2; y=2; tallest=0
draw=ImageDraw.Draw(atlas)
atlas.putpixel((0,0),255)
tables=[]
for face,name in enumerate(fonts):
    path=root/"assets"/name
    font=ImageFont.truetype(path,size=28)
    metrics=bytearray()
    for cp in points:
        ch=chr(cp) if cp>=32 and not 127<=cp<160 else "?"
        l,t,r,b=font.getbbox(ch,anchor="ls")
        width=r-l; height=b-t
        if x+width+2>atlas.width:
            x=2; y+=tallest+4; tallest=0
        assert y+height+2<=atlas.height and 0<=l+32<256 and 0<=t+32<256
        draw.text((x-l,y-t),ch,255,font=font,anchor="ls",stroke_width=0)
        advance=round(font.getlength(ch)*4)
        assert 0<=advance<256
        metrics.extend([l+32,t+32,width,height,advance,x%256,x//256,y%256,y//256])
        x+=width+4; tallest=max(height,tallest)
    tables.append(metrics.hex())
    print(name,hashlib.sha256(path.read_bytes()).hexdigest())
header="""// SPDX-FileCopyrightText: 2026 Muhammad H. Ali
// SPDX-FileCopyrightText: 2016 The Inter Project Authors
// SPDX-FileCopyrightText: 2010 Google Corporation
// SPDX-FileCopyrightText: 2012 Red Hat, Inc.
// SPDX-License-Identifier: MIT AND OFL-1.1
// Glyph metrics from Inter and Liberation Mono. Original notices in third-party-notices/.
// Regenerate with scripts/build-font.py.
"""
source=header+"struct GpuFont {\n    string data;\n    constructor() {\n"
source+='        this.data="'+tables[0]+'"+\n            "'+tables[1]+'"+\n            "'+tables[2]+'";\n    }\n'
source+="    int32 metric(int32 face,int32 cp,int32 field) {\n        int32 at=((face*779+cp)*9+field)*2;\n        return gpuHex(this.data[at])*16+gpuHex(this.data[at+1]);\n    }\n}\n"
(root/"src/graphics/font.clyth").write_text(source)
(root/"assets/inter-atlas.gray").write_bytes(atlas.tobytes())
print("atlas",atlas.size,hashlib.sha256(atlas.tobytes()).hexdigest())
