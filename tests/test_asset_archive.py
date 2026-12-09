import base64
import io
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET
from PIL import Image, ImageFont
import zstandard

from tools.layered_psd import write_psd
from tools.photo_panels import render as panels
from tools.photo_scrapbook import render as scrapbook
from tools.recover_text_frames import recover
from tools.editorial_cover import render as cover


class AssetArchiveTests(unittest.TestCase):
    def test_layered_psd_roundtrip_and_overwrite_guard(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'layers.psd'
            background=Image.new('RGBA',(16,12),'blue')
            top=Image.new('RGBA',(16,12));top.paste((255,0,0,128),(4,3,10,9))
            expected=write_psd(path,[('Background',background),('合成图层😀',top)])
            with Image.open(path) as loaded:
                self.assertEqual(loaded.size,(16,12))
                self.assertEqual(loaded.convert('RGB').tobytes(),expected.convert('RGB').tobytes())
                self.assertEqual(loaded.n_frames,2)
                loaded.seek(2);loaded.load()
                self.assertEqual(loaded.convert('RGBA').getpixel((5,4)),(0,0,255,255))
                loaded.seek(1);loaded.load()
                self.assertEqual(loaded.convert('RGBA').getpixel((5,4)),(255,0,0,128))
            self.assertIn('合成图层😀'.encode('utf-16be'),path.read_bytes())
            with self.assertRaises(FileExistsError):write_psd(path,[('Background',background)])
            with self.assertRaises(ValueError):write_psd(Path(directory)/'bad.psd',[('a',background),('b',Image.new('RGBA',(1,1)))])

    def test_panel_svg_retains_complete_source_dimensions(self):
        images=[Image.new('RGB',(15,31),'red'),Image.new('RGB',(40,12),'blue')]
        canvas,svg=panels(images,None,'','')
        self.assertEqual(canvas.size,(1600,1900))
        root=ET.fromstring(svg);embedded=root.findall('{http://www.w3.org/2000/svg}image')
        for node,source in zip([embedded[1],embedded[3]],images):
            self.assertEqual(node.attrib['preserveAspectRatio'],'xMidYMid meet')
            data=base64.b64decode(node.attrib['href'].split(',',1)[1])
            with Image.open(io.BytesIO(data)) as restored:
                self.assertEqual(restored.size,source.size)
                self.assertEqual(restored.tobytes(),source.tobytes())

    def test_scrapbook_accepts_wide_and_tall_photos_without_mutation(self):
        images=[Image.new('RGB',(13,40),'red'),Image.new('RGB',(40,13),'blue')]
        before=[im.tobytes() for im in images]
        canvas=scrapbook(images)
        self.assertEqual(canvas.width,1600)
        self.assertGreater(canvas.height,1000)
        self.assertEqual([im.tobytes() for im in images],before)

    def test_dual_cover_svg_keeps_text_separate_and_escaped(self):
        font=ImageFont.load_default()
        with patch('tools.editorial_cover.ImageFont.truetype',return_value=font):
            layers,image,svg=cover(Image.new('RGB',(20,30),'green'),
                ['Demo','<script>bad()</script>','Second line','Footer'],None,None,width=200)
        self.assertEqual(image.size,(200,290))
        self.assertEqual(len(layers),7)
        root=ET.fromstring(svg)
        self.assertEqual(len(root.findall('{http://www.w3.org/2000/svg}text')),8)
        self.assertNotIn('<script>',svg)
        self.assertIn('&lt;script&gt;',svg)

    def test_orphan_frame_candidates_are_not_claimed_as_messages(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'static.db'
            frame=zstandard.ZstdCompressor().compress('合成帧：示例关键词'.encode())
            with sqlite3.connect(path) as connection:
                connection.execute('CREATE TABLE payload(data BLOB)')
                connection.execute('INSERT INTO payload VALUES (?)',(frame,))
            before=path.read_bytes();result=recover(path,['示例关键词'])
            self.assertEqual(path.read_bytes(),before)
            self.assertEqual(len(result['items']),1)
            row=result['items'][0]
            self.assertEqual(before[row['byte_offset']:row['byte_offset']+4],frame[:4])
            self.assertIsNone(row['sender']);self.assertIsNone(row['time'])
            self.assertEqual(row['status'],'unverified_frame_candidate')
            self.assertEqual(recover(path,['不存在'])['items'],[])
            with self.assertRaises(ValueError):recover(path,[''])


if __name__=='__main__':unittest.main()
