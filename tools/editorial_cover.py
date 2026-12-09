"""Render the existing purple photo/collage cover in horizontal and square layouts."""
import argparse
import base64
import hashlib
import html
import io
import json
import os
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
if __package__:
    from .editorial_workspace import output_path
    from .layered_psd import write_psd
else:
    from editorial_workspace import output_path
    from layered_psd import write_psd


def render(photo, lines, medium, bold, width=2000, cutouts=()):
    if len(lines)!=4 or not 200<=width<=2000 or len(cutouts)>3:
        raise ValueError('Expected four title lines, width 200–2000, and up to three cutouts')
    scale=width/2000;size=(width,round(2905*scale))
    layers=[(name,Image.new('RGBA',size)) for name in
            ['Original photographs or gradient','Purple overlay','Photo cutouts','Text shadow','Decorative rule','Titles','Divider']]
    bg,tone,people,shadow,accents,texts,divider=[im for _,im in layers]
    svg_parts=[]
    for y0,ph in [(0,900),(905,2000)]:
        pw=width;h=round(ph*scale);top=round(y0*scale)
        if cutouts:
            yn,xn=np.mgrid[0:h,0:pw];xn=xn/pw;yn=yn/h
            base=np.zeros((h,pw,3),np.float32);base[:]=[249,232,196]
            for cx,cy,rx,ry,color,strength in [(0.85,.45,.53,.72,[141,103,176],.78),(.35,.8,.65,.5,[179,151,201],.55),(.87,.02,.38,.36,[252,202,116],.75),(.04,.08,.35,.35,[255,218,132],.4)]:
                a=np.exp(-(((xn-cx)/rx)**2+((yn-cy)/ry)**2)*2)*strength
                base=base*(1-a[:,:,None])+np.array(color)[None,None,:]*a[:,:,None]
            base=np.clip(base+np.random.default_rng(12).normal(0,.8,(h,pw,1)),0,255).astype('uint8')
            bg.alpha_composite(Image.fromarray(base).convert('RGBA'),(0,top))
            centers=[380,1010,1630] if ph>1000 else [1170,1500,1800]
            for i,source in enumerate(cutouts):
                p=ImageOps.exif_transpose(source).convert('RGBA')
                bbox=p.getchannel('A').getbbox()
                if bbox is None:continue
                p=p.crop(bbox);height=round((970 if ph>1000 else 760)*scale)
                p=p.resize((max(1,round(p.width*height/p.height)),height),Image.Resampling.LANCZOS)
                pad=max(2,round(30*scale));stroke=max(1,round(10*scale))
                tile=Image.new('RGBA',(p.width+pad*2,p.height+pad*2));mask=Image.new('L',tile.size)
                mask.paste(p.getchannel('A').point(lambda v:255 if v>80 else 0),(pad,pad))
                mask=mask.filter(ImageFilter.MaxFilter(stroke*2+1))
                white=Image.new('RGBA',tile.size,'white');white.putalpha(mask);tile.alpha_composite(white);tile.alpha_composite(p,(pad,pad))
                x=round(centers[i]*scale-p.width/2)-pad
                y=top+round((1050 if ph>1000 else 150)*scale)-pad
                people.alpha_composite(tile,(x,y))
        else:
            src=ImageOps.exif_transpose(photo).convert('RGB')
            if ph==900:src=src.crop((0,0,src.width,max(1,round(src.height*.53))))
            # Intentional background crop; input originals are never modified.
            panel=ImageOps.fit(src,(pw,h),method=Image.Resampling.LANCZOS,centering=(.5,0))
            bg.paste(panel,(0,top))
            arr=np.zeros((h,pw,4),dtype=np.uint8);arr[:,:,:3]=[43,23,75]
            arr[:,:,3]=np.clip(np.linspace(192,42,pw)[None,:]+np.linspace(0,32,h)[:,None],0,215).astype('uint8')
            tone.alpha_composite(Image.fromarray(arr),(0,top))
        if ph==900:
            rows=[(lines[0],145,142,53,medium,500),(lines[1],135,256,115,bold,900),
                  (lines[2],132,407,145,bold,900),(lines[3],145,662,51,medium,500)]
            rule=(145,620,790,624)
        else:
            rows=[(lines[0],145,166,62,medium,500),(lines[1],134,303,150,bold,900),
                  (lines[2],129,501,176,bold,900),(lines[3],145,773,60,medium,500)]
            rule=(145,728,900,733)
        color='#542369' if cutouts else 'white'
        draw=ImageDraw.Draw(texts)
        for text,x,y,sz,font,weight in rows:
            x=round(x*scale);y=round((y+y0)*scale);sz=max(1,round(sz*scale))
            draw.text((x,y),text,font=ImageFont.truetype(str(font),sz),fill=color,anchor='lt')
            svg_parts.append(f'<text x="{x}" y="{y}" dominant-baseline="text-before-edge" font-family="sans-serif" font-size="{sz}" font-weight="{weight}" fill="{color}">{html.escape(text)}</text>')
        ImageDraw.Draw(accents).rectangle(tuple(round(v*scale) for v in (rule[0],rule[1]+y0,rule[2],rule[3]+y0)),fill=(215,196,235,240))
    shadow.alpha_composite(texts,(max(1,round(5*scale)),max(1,round(6*scale))))
    blurred=shadow.filter(ImageFilter.GaussianBlur(max(1,6*scale)))
    shadow.paste((12,4,22,0),(0,0,*size));shadow.putalpha(blurred.getchannel('A').point(lambda v:int(v*.32)))
    ImageDraw.Draw(divider).rectangle((0,round(900*scale),width,round(904*scale)),fill=(242,237,248,255))
    merged=Image.new('RGBA',size);backing=Image.new('RGBA',size)
    for name,im in layers:
        merged.alpha_composite(im)
        if name!='Titles':backing.alpha_composite(im)
    buffer=io.BytesIO();backing.save(buffer,format='PNG')
    encoded=base64.b64encode(buffer.getvalue()).decode()
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{size[1]}" viewBox="0 0 {width} {size[1]}"><image width="{width}" height="{size[1]}" href="data:image/png;base64,{encoded}"/>'+''.join(svg_parts)+'</svg>'
    return layers,merged,svg


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photo');parser.add_argument('--line',action='append',required=True,help='Repeat exactly four times')
    parser.add_argument('--font-medium',required=True);parser.add_argument('--font-bold',required=True)
    parser.add_argument('--cutouts',nargs='*',default=[],help='Optional pre-cut RGBA portraits, up to three')
    parser.add_argument('--width',type=int,default=2000);parser.add_argument('--output',required=True)
    args=parser.parse_args()
    if len(args.line)!=4 or not 200<=args.width<=2000 or len(args.cutouts)>3:parser.error('Four lines, width 200–2000, at most three cutouts required')
    paths=[Path(p).expanduser().resolve(strict=True) for p in [args.photo,*args.cutouts]]
    fonts=[Path(p).expanduser().resolve(strict=True) for p in [args.font_medium,args.font_bold]]
    dest=output_path(args.output,[p.parent for p in paths+fonts]);images=[]
    for p in paths:
        with Image.open(p) as im:images.append(ImageOps.exif_transpose(im).convert('RGBA'))
    layers,merged,svg=render(images[0],args.line,*fonts,width=args.width,cutouts=images[1:])
    os.umask(0o077);dest.mkdir(parents=True,mode=0o700)
    merged.convert('RGB').save(dest/'combined.png')
    scale=args.width/2000
    merged.crop((0,0,args.width,round(900*scale))).convert('RGB').save(dest/'horizontal.png')
    merged.crop((0,round(905*scale),args.width,merged.height)).convert('RGB').save(dest/'square.png')
    write_psd(dest/'cover.psd',layers)
    (dest/'editable-text.svg').write_text(svg,encoding='utf-8')
    (dest/'manifest.json').write_text(json.dumps({'sources':[{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths],
        'size':merged.size,'style':'portrait_collage' if args.cutouts else 'photo_overlay',
        'photo_background_cropped':not bool(args.cutouts),'svg_text':'editable; fonts not embedded',
        'psd_text':'raster layer; edit text in SVG','source_specific_masks_and_identity_constants':'not included'},ensure_ascii=False,indent=2))
    print('Rendered dual-layout PNG, raster-layer PSD and editable-text SVG')


if __name__=='__main__':main()
