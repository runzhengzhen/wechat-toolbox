# -*- coding: utf-8 -*-
"""Build a reproducible, outlined-vector word cloud from local chat counts."""
import csv, json, math, re, io, argparse, os
from pathlib import Path
from xml.sax.saxutils import escape
import numpy as np
from PIL import Image, ImageFont
from wordcloud import WordCloud
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen

parser=argparse.ArgumentParser(description="Render a local word-frequency JSON as outlined SVG and PNG")
parser.add_argument("data",type=Path)
parser.add_argument("--output",required=True,type=Path)
parser.add_argument("--fonts",required=True,type=Path,help="Directory containing SourceHanSansSC Regular/Medium/Bold/Heavy OTF fonts")
parser.add_argument("--title",default="我们说过的话")
parser.add_argument("--subtitle",default="从日常里，拾起反复出现的词。")
args=parser.parse_args()
os.umask(0o077)
ROOT=args.output.expanduser().resolve()
if Path(__file__).resolve().parents[1] in (ROOT,*ROOT.parents): raise SystemExit("Output must be outside this repository")
ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
DATA = json.loads(args.data.read_text(encoding='utf-8'))
FONTS = args.fonts
P, L, Y, C, M = '#6d398a', '#ded0f1', '#f9de89', '#fffaf0', '#a0ccc3'
INKS = [P, '#8659a1', '#9674af', '#54877f', '#a17b32']
W, H = 2400, 2400
CW, CH = 2020, 1510
yy, xx = np.ogrid[:CH, :CW]
mask = np.where(((xx-CW/2)/(CW*.493))**2 + ((yy-CH/2)/(CH*.483))**2 > 1,255,0).astype(np.uint8)
rows = DATA['words'][:150]
if not rows: raise SystemExit('No words passed the selected threshold')
freqs = {r['word']: math.sqrt(r['count']) for r in rows}

def color(word, font_size, position, orientation, random_state=None, **kwargs):
    if font_size >= 115: return P
    return random_state.choices(INKS, weights=[35,22,12,21,10])[0]

wc = WordCloud(font_path=str(FONTS/'SourceHanSansSC-Bold.otf'), width=CW,height=CH,
    mask=mask, mode='RGBA',background_color=None,max_words=150,
    max_font_size=208,min_font_size=35,margin=18,prefer_horizontal=1,
    relative_scaling=1,random_state=73,collocations=False,color_func=color)
wc.generate_from_frequencies(freqs)

class Vector:
    def __init__(self):
        self.parts=[]; self.defs={}; self.fonts={}
    def shape(self, s): self.parts.append(s)
    def font(self, weight):
        if weight not in self.fonts:
            ft=TTFont(str(FONTS/('SourceHanSansSC-'+weight+'.otf')))
            self.fonts[weight]=(ft,ft.getGlyphSet(),ft.getBestCmap(),ft['head'].unitsPerEm)
        return self.fonts[weight]
    def width(self, text, size, weight='Regular',spacing=0):
        ft,gs,cm,up=self.font(weight)
        return sum(gs[cm[ord(c)]].width for c in text)*size/up+max(0,len(text)-1)*spacing
    def text(self,text,x,y,size,fill=P,weight='Regular',align='left',spacing=0):
        # Coordinates use a true baseline. Glyph outlines make the file portable.
        ft,gs,cm,up=self.font(weight)
        if align=='center':x-=self.width(text,size,weight,spacing)/2
        elif align=='right':x-=self.width(text,size,weight,spacing)
        uses=[];off=0
        for c in text:
            gn=cm.get(ord(c))
            if gn is None:raise ValueError('Missing glyph: '+c)
            gid=weight+'-'+str(ord(c))
            if gid not in self.defs:
                pen=SVGPathPen(gs);gs[gn].draw(pen)
                self.defs[gid]='<path id="%s" d="%s"/>'%(gid,pen.getCommands())
            uses.append('<use xlink:href="#%s" transform="translate(%.4f,0)"/>'%(gid,off))
            off+=gs[gn].width+spacing*up/size
        self.parts.append('<g aria-label="%s" fill="%s" transform="translate(%.3f,%.3f) scale(%.6f,-%.6f)">%s</g>'%(escape(text),fill,x,y,size/up,size/up,''.join(uses)))
    def svg(self, width=W,height=H):
        return '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="%s" height="%s" viewBox="0 0 %s %s"><title>Local chat word cloud</title><defs>%s</defs>%s</svg>'%(width,height,width,height,''.join(self.defs.values()),''.join(self.parts))

v=Vector()
v.shape('<rect width="2400" height="2400" fill="%s"/>'%C)
# Faint graph-paper texture echoes the user's recent purple scrapbook designs.
for x in range(68,W,56): v.shape('<path d="M%d 0V2400" stroke="#6d398a" stroke-opacity=".025"/>'%x)
for y in range(52,H,56): v.shape('<path d="M0 %dH2400" stroke="#6d398a" stroke-opacity=".025"/>'%y)
v.shape('<path d="M0 0H2400V30Q2020 80 1660 34T970 40T300 34T0 38Z" fill="%s"/>'%L)
v.text(args.title,174,350,155,weight='Heavy',spacing=5)
v.shape('<path d="M184 400Q304 417 425 400T665 402" fill="none" stroke="%s" stroke-width="15" stroke-linecap="round"/>'%Y)

def star(x,y,r,fill):
    pts=[]
    for j in range(8):
        a=math.pi*j/4;rr=r if j%2==0 else r*.26
        pts.append('%.1f,%.1f'%(x+math.cos(a)*rr,y+math.sin(a)*rr))
    v.shape('<polygon points="%s" fill="%s"/>'%(' '.join(pts),fill))

# Broad, quiet shapes frame the word cloud without cutting across its text.
v.shape('<ellipse cx="1200" cy="1345" rx="1050" ry="830" fill="#f4edf7"/>')
v.shape('<path d="M299 822Q222 1014 273 1154" fill="none" stroke="%s" stroke-width="18" stroke-linecap="round"/>'%L)
v.shape('<path d="M2100 1608Q2170 1758 2080 1893" fill="none" stroke="%s" stroke-width="16" stroke-linecap="round"/>'%M)
star(2135,676,48,Y);star(226,1998,42,M);star(2156,2056,25,L)

ox,oy=190,599
placed=[]
for (word,relative),size,(py,px),orientation,fill in wc.layout_:
    assert orientation is None
    font=ImageFont.truetype(wc.font_path,size)
    (sx,sy),(dx,dy)=font.font.getsize(word)
    ascent,descent=font.getmetrics()
    bx=ox+int(px)-dx;by=oy+int(py)+ascent-dy
    v.text(word,bx,by,size,fill,'Bold')
    placed.append(dict(word=word,count=next(r['count'] for r in rows if r['word']==word),font_size=size,x=bx,y=by,color=fill))

for i,c in enumerate([P,L,Y,M]):v.shape('<circle cx="%d" cy="2295" r="12" fill="%s"/>'%(1100+i*66,c))

svg=v.svg()
(ROOT/'wordcloud.svg').write_text(svg,encoding='utf-8')
wc.to_image().save(ROOT/'wordcloud.png',dpi=(300,300))
with (ROOT/'frequencies.csv').open('w',encoding='utf-8-sig',newline='') as f:
    wr=csv.DictWriter(f,fieldnames=['word','count'],extrasaction='ignore');wr.writeheader();wr.writerows(DATA['words'])
(ROOT/'layout.json').write_text(json.dumps(placed,ensure_ascii=False,indent=2),encoding='utf-8')
(ROOT/'method.json').write_text(json.dumps({'message_count':DATA['message_count'],'included_messages':DATA['included_messages'],'method':DATA['method'],'scaling':'square root','words_rendered':len(placed)},ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'placed':len(placed),'output':str(ROOT)},ensure_ascii=False))
