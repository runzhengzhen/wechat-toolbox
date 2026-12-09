"""Write the existing uncompressed RGBA-layer PSD format from explicit PNG layers."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
from PIL import Image
if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path


def write_psd(path, layers):
    """Layers are bottom to top, full-canvas RGBA; names may contain Unicode."""
    if not 1 <= len(layers) <= 100:
        raise ValueError('Expected 1–100 layers')
    size=layers[0][1].size;width,height=size
    if min(size)<1 or max(size)>30000 or width*height*len(layers)>100_000_000:
        raise ValueError('PSD dimensions or layer memory budget exceeded')
    if any(im.size!=size or im.mode!='RGBA' for _,im in layers):
        raise ValueError('All layers must be full-canvas RGBA images with identical dimensions')
    merged=Image.new('RGBA',size)
    for _,im in layers:merged.alpha_composite(im)
    pack=lambda fmt,*values:struct.pack('>'+fmt,*values)
    records=bytearray(pack('h',len(layers)));pixels=bytearray()
    for name,original in reversed(layers):
        x0,y0,x1,y1=original.getbbox() or (0,0,1,1)
        im=original.crop((x0,y0,x1,y1))
        records.extend(pack('iiiiH',y0,x0,y1,x1,4))
        for channel in (0,1,2,-1):records.extend(pack('hI',channel,2+im.width*im.height))
        records.extend(b'8BIMnorm'+bytes([255,0,0,0]))
        ascii_name=str(name).encode('ascii','replace')[:255]
        pascal=bytes([len(ascii_name)])+ascii_name;pascal+=bytes((-len(pascal))%4)
        unicode_name=str(name).encode('utf-16be')
        extra=pack('II',0,0)+pascal+b'8BIMluni'+pack('I',4+len(unicode_name))+pack('I',len(unicode_name)//2)+unicode_name
        if len(extra)%2:extra+=b'\0'
        records.extend(pack('I',len(extra))+extra)
        for band in im.split():pixels.extend(pack('H',0)+band.tobytes())
    layer_info=records+pixels
    if len(layer_info)%2:layer_info+=b'\0'
    layer_mask=pack('I',len(layer_info))+layer_info+pack('I',0)
    header=b'8BPS'+pack('H',1)+bytes(6)+pack('HIIHH',3,height,width,8,3)
    preview=merged.convert('RGB')
    # Exclusive creation preserves any previously generated file.
    with Path(path).open('xb') as handle:
        handle.write(header+pack('II',0,0)+pack('I',len(layer_mask))+layer_mask+pack('H',0))
        for band in preview.split():handle.write(band.tobytes())
    return merged


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layers',nargs='+',help='RGBA PNG layers, bottom to top')
    parser.add_argument('--output',required=True);args=parser.parse_args()
    paths=[Path(p).expanduser().resolve(strict=True) for p in args.layers]
    destination=output_path(args.output,[p.parent for p in paths])
    layers=[]
    for p in paths:
        with Image.open(p) as im:layers.append((p.stem,im.convert('RGBA')))
    # Validate memory and dimensions before creating output.
    if len(layers)>100 or not layers or any(im.size!=layers[0][1].size for _,im in layers):
        parser.error('Expected up to 100 layers with matching canvas sizes')
    os.umask(0o077);destination.mkdir(parents=True,mode=0o700)
    merged=write_psd(destination/'layers.psd',layers);merged.save(destination/'preview.png')
    (destination/'manifest.json').write_text(json.dumps({'order':'bottom_to_top',
        'layers':[{'name':p.stem,'source':str(p),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths],
        'size':merged.size,'format':'PSD v1, raster RGBA layers, RGB merged preview; no editable text layers'},ensure_ascii=False,indent=2))
    print('Created layered raster PSD; originals unchanged')


if __name__=='__main__':main()
