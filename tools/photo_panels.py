"""Make the existing uncropped two-photo panel as PNG and self-contained SVG."""
import argparse
import base64
import hashlib
import html
import io
import json
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path

W, H = 1600, 1900


def uri(image):
    buffer = io.BytesIO();image.save(buffer, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode()


def render(images, font, title='', footer=''):
    if len(images) != 2:
        raise ValueError('Exactly two images are required')
    canvas=Image.new('RGB',(W,H),'#f0e9f6');d=ImageDraw.Draw(canvas)
    d.ellipse((1180,-210,1800,400),fill='#fbe9bd')
    d.ellipse((-230,1560,450,2210),fill='#e4d9ed')
    if title:d.text((110,70),title,font=ImageFont.truetype(str(font),28),fill='#76578d')
    d.line((390,88,1410,88),fill='#d2c0df',width=2)
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1900" viewBox="0 0 1600 1900">',
         '<rect width="1600" height="1900" fill="#f0e9f6"/><circle cx="1490" cy="95" r="310" fill="#fbe9bd"/><circle cx="110" cy="1900" r="340" fill="#e4d9ed"/>',
         '<text x="110" y="96" font-family="sans-serif" font-size="28" fill="#76578d">'+html.escape(title)+'</text><path d="M390 88H1410" stroke="#d2c0df" stroke-width="2"/>']
    for i, image in enumerate(images):
        x,y,pw,ph=116,184+i*826,1368,728
        src=ImageOps.exif_transpose(image).convert('RGB')
        backdrop=ImageOps.fit(src,(pw,ph),method=Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(32))
        backdrop=Image.blend(backdrop,Image.new('RGB',backdrop.size,'#f7f1fa'),.5)
        tile=backdrop.copy();fit=ImageOps.contain(src,(pw,ph),method=Image.Resampling.LANCZOS)
        tile.paste(fit,((pw-fit.width)//2,(ph-fit.height)//2))
        shadow=Image.new('RGBA',canvas.size)
        ImageDraw.Draw(shadow).rounded_rectangle((x-20,y-14,x+pw+24,y+ph+46),radius=6,fill=(60,30,90,35))
        shadow=shadow.filter(ImageFilter.GaussianBlur(15))
        canvas=Image.alpha_composite(canvas.convert('RGBA'),shadow).convert('RGB')
        ImageDraw.Draw(canvas).rectangle((x-18,y-18,x+pw+18,y+ph+30),fill='white');canvas.paste(tile,(x,y))
        tx=x+90 if i==0 else x+pw-340
        color='#dcc7e9' if i==0 else '#efd59c'
        ImageDraw.Draw(canvas).polygon([(tx,y-38),(tx+225,y-49),(tx+240,y+14),(tx+8,y+29)],fill=color)
        svg += [f'<rect x="{x-18}" y="{y-18}" width="{pw+36}" height="{ph+48}" fill="white"/>',
                f'<image x="{x}" y="{y}" width="{pw}" height="{ph}" href="{uri(backdrop)}"/>',
                f'<image x="{x}" y="{y}" width="{pw}" height="{ph}" preserveAspectRatio="xMidYMid meet" href="{uri(src)}"/>',
                f'<path d="M{tx},{y-38} l225,-11 15,63 -232,15Z" fill="{color}"/>']
    d=ImageDraw.Draw(canvas)
    if footer:d.text((110,1840),footer,font=ImageFont.truetype(str(font),25),fill='#76578d')
    d.line((1120,1855,1484,1855),fill='#c7b4d8',width=2)
    svg+=['<text x="110" y="1867" font-family="sans-serif" font-size="25" fill="#76578d">'+html.escape(footer)+'</text><path d="M1120 1855H1484" stroke="#c7b4d8" stroke-width="2"/></svg>']
    return canvas, '\n'.join(svg)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images',nargs=2);parser.add_argument('--font',required=True)
    parser.add_argument('--title',default='');parser.add_argument('--footer',default='')
    parser.add_argument('--output',required=True);args=parser.parse_args()
    paths=[Path(p).expanduser().resolve(strict=True) for p in args.images]
    font=Path(args.font).expanduser().resolve(strict=True)
    destination=output_path(args.output,[font.parent,*[p.parent for p in paths]])
    images=[]
    for p in paths:
        with Image.open(p) as im:images.append(ImageOps.exif_transpose(im).convert('RGB'))
    canvas,svg=render(images,font,args.title,args.footer)
    os.umask(0o077);destination.mkdir(parents=True,mode=0o700)
    canvas.save(destination/'panel.png');(destination/'panel.svg').write_text(svg,encoding='utf-8')
    preview=canvas.copy();preview.thumbnail((400,475));preview.save(destination/'preview.jpg')
    (destination/'manifest.json').write_text(json.dumps({'sources':[{'path':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths],
        'size':[W,H],'foreground_cropped':False,'background_cropped_and_blurred':True,
        'svg_text':'editable; font not embedded','svg_matches_png':'same photos and layout; raster shadows and font metrics may differ'},ensure_ascii=False,indent=2))
    print('Rendered uncropped two-photo panel; originals unchanged')


if __name__=='__main__':main()
