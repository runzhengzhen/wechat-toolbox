"""Render the existing two-photo travel scrapbook without adding decorative text."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps, ImageFilter
if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path

P='#6d398a'; L='#ded0f1'; Y='#f9de89'; C='#fffaf0'; M='#a0ccc3'
S=1600

def star(d,x,y,r,fill=P):
    pts=[]
    for j in range(8):
        a=math.pi*j/4; rr=r if j%2==0 else r*.29
        pts.append((x+math.cos(a)*rr,y+math.sin(a)*rr))
    d.polygon(pts,fill=fill)

def wave(d,x,y,w,color=P):
    pts=[(x+t,y+math.sin(t/18)*9) for t in range(w)]
    d.line(pts,fill=color,width=5)

def plane(d,x,y,scale=1):
    pts=[(x,y+30*scale),(x+112*scale,y),(x+68*scale,y+94*scale),(x+52*scale,y+51*scale)]
    d.polygon(pts,fill=C)
    d.line(pts+[pts[0]],fill=P,width=5)
    d.line([(x+52*scale,y+51*scale),(x+112*scale,y),(x+68*scale,y+94*scale)],fill=P,width=4)

def path(d,pts,fill=P):
    for k in range(len(pts)-1):
        x,y=pts[k]; xx,yy=pts[k+1]; length=math.hypot(xx-x,yy-y)
        steps=max(1,int(length/22))
        for j in range(steps):
            if j%2==0:
                a=j/steps;b=(j+.6)/steps
                d.line((x+(xx-x)*a,y+(yy-y)*a,x+(xx-x)*b,y+(yy-y)*b),fill=fill,width=4)

def camera(d,x,y):
    d.rounded_rectangle((x,y,x+116,y+80),radius=14,fill=Y,outline=P,width=5)
    d.rounded_rectangle((x+23,y-13,x+61,y+8),radius=5,fill=Y,outline=P,width=4)
    d.ellipse((x+39,y+17,x+83,y+61),fill=C,outline=P,width=5)
    d.ellipse((x+89,y+13,x+100,y+24),fill=P)

def globe(d,x,y):
    d.ellipse((x-53,y-53,x+53,y+53),fill=M,outline=P,width=5)
    d.ellipse((x-25,y-53,x+25,y+53),outline=P,width=4)
    d.arc((x-53,y-28,x+53,y+28),0,360,fill=P,width=4)
    d.line((x-53,y,x+53,y),fill=P,width=4)

def ticket(d,x,y):
    d.rounded_rectangle((x,y,x+215,y+90),radius=12,fill=Y,outline=P,width=4)
    for yy in range(y+8,y+83,15):d.line((x+155,yy,x+155,yy+6),fill=P,width=3)
    for k in range(8):d.line((x+18+k*12,y+58,x+18+k*12,y+76),fill=P,width=2+k%3)
    star(d,x+185,y+44,20)

def photo_card(im,width,angle,tape_color):
    im=ImageOps.exif_transpose(im).convert('RGB')
    target_h=round(im.height/im.width*width)
    if target_h>1050:
        width=round(width*1050/target_h);target_h=1050
    im=im.resize((width,target_h),Image.Resampling.LANCZOS)
    border=26;bottom=58
    card=Image.new('RGBA',(width+border*2,target_h+border+bottom),(255,255,255,255))
    card.paste(im,(border,border))
    cd=ImageDraw.Draw(card)
    cd.rectangle((1,1,card.width-2,card.height-2),outline='#eee4f2',width=2)
    card=card.rotate(angle,resample=Image.Resampling.BICUBIC,expand=True)
    return card

def render(images, alternate=False):
    if len(images) != 2:
        raise ValueError("Exactly two images are required")
    n = int(alternate)
    cards=[photo_card(im,1310,(-2.2 if i==0 else 2.0)*(1 if n%2==0 else -1),L) for i,im in enumerate(images)]
    H=170+sum(c.height for c in cards)+95+155
    canvas=Image.new('RGBA',(S,H),C); d=ImageDraw.Draw(canvas)
    # Quiet graph paper gives the scrapbook a common visual rhythm.
    for x in range(30,S,48):d.line((x,0,x,H),fill='#ece3ef',width=1)
    for y in range(16,H,48):d.line((0,y,S,y),fill='#ece3ef',width=1)
    d.polygon([(0,0),(1250,0),(1160,124),(980,98),(810,131),(635,102),(480,137),(300,101),(145,133),(0,95)],fill=L)
    d.ellipse((1300,-140,1760,350),fill=Y)
    path(d,[(850,65),(980,84),(1120,58),(1280,80)],P)
    plane(d,1340,70,.85)
    y=162
    for i,card in enumerate(cards):
        x=(S-card.width)//2+(-24 if i==0 else 18)
        shadow=Image.new('RGBA',canvas.size)
        shadow.paste((79,45,95,48),(x+8,y+12,x+card.width+8,y+card.height+12))
        shadow=shadow.filter(ImageFilter.GaussianBlur(15))
        canvas=Image.alpha_composite(canvas,shadow);canvas.alpha_composite(card,(x,y));d=ImageDraw.Draw(canvas)
        tx=230 if i==0 else 1150;ty=y+12
        d.polygon([(tx,ty-26),(tx+210,ty-12),(tx+206,ty+47),(tx-10,ty+34)],fill=L if i==0 else Y)
        d.line((tx+15,ty-16,tx+194,ty-4),fill='#c5acd8' if i==0 else '#e7be5f',width=2)
        if i==0:
            star(d,86,y+card.height-55,43,Y);star(d,1510,y+card.height-25,27,P)
        else:
            star(d,1448,y+card.height-35,40,Y)
        y+=card.height+95
        if i==0:
            camera(d,155,y-90);wave(d,680,y-42,195);star(d,975,y-40,26,P)
            path(d,[(1090,y-58),(1230,y-34),(1380,y-67)],'#9879ae')
    d=ImageDraw.Draw(canvas)
    globe(d,175,H-90); ticket(d,1210,H-132)
    wave(d,640,H-83,250,P)
    star(d,525,H-80,20,Y);star(d,981,H-77,23,M)
    return canvas.convert('RGB')


def divider():
    im=Image.new('RGB',(1600,230),'white');d=ImageDraw.Draw(im)
    path(d,[(220,118),(430,92),(580,124),(730,86),(920,115),(1130,89)],'#ac90bc')
    star(d,155,113,36,Y);star(d,480,67,22,M);star(d,1000,142,27,L)
    plane(d,1260,57,1.0)
    return im


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images', nargs=2)
    parser.add_argument('--alternate', action='store_true')
    parser.add_argument('--output', required=True)
    args=parser.parse_args()
    paths=[Path(p).expanduser().resolve(strict=True) for p in args.images]
    destination=output_path(args.output, [p.parent for p in paths])
    images=[];sources=[]
    for p in paths:
        with Image.open(p) as im:
            images.append(ImageOps.exif_transpose(im).convert('RGB'))
        sources.append({'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    canvas=render(images, args.alternate)
    os.umask(0o077);destination.mkdir(parents=True,mode=0o700)
    canvas.save(destination/'panel.png')
    preview=canvas.copy();preview.thumbnail((400,650));preview.save(destination/'preview.jpg')
    divider().save(destination/'divider.png')
    (destination/'manifest.json').write_text(json.dumps({'sources':sources,'size':canvas.size,
        'foreground_cropped':False,'new_decorative_text':False,'alternate':args.alternate},ensure_ascii=False,indent=2))
    print('Rendered scrapbook and divider; originals unchanged')


if __name__=='__main__':main()
