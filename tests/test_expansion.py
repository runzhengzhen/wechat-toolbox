import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import wave

from tools.editorial_workspace import normalize
from tools.chat_report import summarize, page
from tools.media_images import decode, to_image, V2
from tools.article_archive import checked_url, offline_html, archive
from tools.extract_links import extract
from tools.transcribe_audio import read_wav, cache_key, validate_model, model_digest


def record(i, time, chat="demo-a", speaker="示例甲", content="测试", kind=1):
    return normalize({"chat_id": chat, "time": time, "sender_name": speaker,
                      "type": kind, "content": content}, f"M{i}", "F1", i, None)


class ExpansionTests(unittest.TestCase):
    def test_report_timezones_system_and_per_chat_sessions(self):
        rows = [record(1, "2026-01-01T00:00:00Z"),
                record(2, "2026-01-01T08:15:00+08:00", chat="demo-b"),
                record(3, "2026-01-01T08:30:00+08:00"),
                record(4, "2026-01-01T09:01:00+08:00", kind=10000),
                record(5, "missing", content="读书讨论")]
        result = summarize(rows, 30, {"阅读": ["读书"], "讨论": ["讨论"]})
        self.assertEqual(result["records"], 5)
        self.assertEqual(result["unknown_time_records"], 1)
        self.assertEqual(result["non_system_records"], 4)
        self.assertEqual(result["hours"]["08"], 3)
        self.assertEqual([r["messages"] for r in result["sessions"]], [2, 1, 1])
        self.assertEqual(result["topic_hits"], {"阅读": 1, "讨论": 1})

    def test_report_html_keeps_untrusted_content_in_json(self):
        row = record(1, "2026-01-01", content='</script><script>alert(1)</script>')
        result = page({"records": [row], "summary": summarize([row])}, '<img onerror="evil">')
        self.assertNotIn('</script><script>alert(1)', result)
        self.assertIn('\\u003c/script', result)
        self.assertNotIn('<img onerror=', result)
        self.assertIn('connect-src \'none\'', result)

    def test_plain_and_xor_image_recover_identical_pixels(self):
        from PIL import Image
        image = Image.new("RGB", (8, 6), (23, 41, 67)); stream = io.BytesIO();image.save(stream, format="PNG")
        raw = stream.getvalue()
        decoded, method = decode(bytes(x ^ 123 for x in raw))
        self.assertEqual(decoded, raw)
        self.assertEqual(method, "legacy-xor")
        self.assertEqual(to_image(decoded).getpixel((0, 0)), (23, 41, 67, 255))
        self.assertEqual(decode(raw), (raw, "plain"))

    def test_v2_roundtrip_and_truncated_invalid_lengths(self):
        from Crypto.Cipher import AES
        from Crypto.Util.Padding import pad
        clear = b'\x89PNG\r\n\x1a\n' + bytes(range(60)); key = b'0123456789abcdef'
        head, middle, tail = clear[:23], clear[23:-11], clear[-11:]
        encrypted = AES.new(key, AES.MODE_ECB).encrypt(pad(head, 16))
        data = V2 + struct.pack('<II', len(head), len(tail)) + b'\0' + encrypted + middle + bytes(x ^ 77 for x in tail)
        self.assertEqual(decode(data, key, 77), (clear, "v2"))
        with self.assertRaises(ValueError):decode(data)
        with self.assertRaises(ValueError):decode(data[:20], key, 77)
        bad = V2 + struct.pack('<II', len(head), 999999) + b'\0' + encrypted
        with self.assertRaises(ValueError):decode(bad, key, 77)

    def test_wxgf_requires_supported_stream_and_explicit_ffmpeg(self):
        with self.assertRaises(ValueError):to_image(b'wxgf' + b'\0'*20)
        with self.assertRaises(ValueError):decode(b'unsupported')

    def test_archive_preserves_original_and_removes_active_content(self):
        raw = b'''<html><h1 id="activity-name">Demo</h1><div id="js_content"><p onclick="evil()">Synthetic article long enough.</p><script>evil()</script><iframe src="https://example.com"></iframe><a href="javascript:evil()">bad</a><img src="https://mmbiz.qpic.cn/demo.png" onerror="evil()"></div></html>'''
        text, metadata = offline_html(raw)
        self.assertNotIn('<script', text)
        self.assertNotIn('onclick', text)
        self.assertNotIn('javascript:', text)
        self.assertNotIn('<iframe', text)
        self.assertNotIn('src="https:', text)
        self.assertEqual(metadata["assets"][0]["status"], 'not_downloaded')
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory)/'archive';archive(raw, dest)
            self.assertEqual((dest/'original.html').read_bytes(), raw)
            self.assertTrue((dest/'manifest.json').is_file())
        with self.assertRaises(ValueError):offline_html(b'<html>Login required</html>')

    def test_archive_url_boundary_and_failed_images(self):
        for url in ['http://mp.weixin.qq.com/s/demo', 'https://localhost/x',
                    'https://mp.weixin.qq.com.evil.test/', 'https://user@mp.weixin.qq.com/x',
                    'https://mp.weixin.qq.com:444/x']:
            with self.assertRaises(ValueError):checked_url(url)
        self.assertEqual(checked_url('https://mp.weixin.qq.com/s/demo'), 'https://mp.weixin.qq.com/s/demo')
        raw = b'<div id="js_content">Synthetic text long enough<img src="https://mmbiz.qpic.cn/missing.png"></div>'
        def fail(url):raise ValueError('unavailable')
        text, meta = offline_html(raw, fail)
        self.assertEqual(meta['assets'][0]['status'], 'failed')
        self.assertNotIn('src="https:', text)

    def test_links_deduplicate_but_retain_each_author_and_source(self):
        row = record(1, "2026-01-01", content='https://mp.weixin.qq.com/s/demo?a=1&amp;b=2。')
        row['children'] = [{'id': 'M1.1', 'kind': 'forward', 'speaker': '示例乙', 'body': 'https://mp.weixin.qq.com/s/demo?a=1&b=2'}]
        links = extract([row])
        self.assertEqual(len(links), 1)
        self.assertTrue(links[0]['is_wechat_article'])
        self.assertEqual([r['speaker'] for r in links[0]['occurrences']], ['示例甲','示例乙'])

    def test_wav_stereo_resampling_and_resume_content_identity(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'sample.wav'
            with wave.open(str(path), 'wb') as output:
                output.setnchannels(2);output.setsampwidth(2);output.setframerate(24000)
                output.writeframes(np.full((2400,2), 4096, dtype='<i2').tobytes())
            data = read_wav(path)
            self.assertEqual(len(data), 1600)
            self.assertAlmostEqual(float(data[800]), .125, places=3)
            before = cache_key(path, 'model-a', 'zh', '')
            self.assertNotEqual(before, cache_key(path, 'model-b', 'zh', ''))
            self.assertNotEqual(before, cache_key(path, 'model-a', 'en', ''))
            path.write_bytes(b'changed audio')
            self.assertNotEqual(before, cache_key(path, 'model-a', 'zh', ''))


    def test_model_validation_rejects_download_fragments_and_hashes_only_loaded_files(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory)
            (model/'config.json').write_text('{"n_mels": 80}')
            (model/'weights.npz').write_bytes(b'PK truncated download')
            with self.assertRaisesRegex(ValueError, 'incomplete or corrupt'):
                validate_model(model)
            np.savez(model/'weights.npz', sample=np.array([1.,2.]))
            self.assertEqual(len(validate_model(model)), 2)
            digest = model_digest(model)
            (model/'download.log').write_text('progress changed')
            self.assertEqual(model_digest(model), digest)
            header = json.dumps({'tensor': {'dtype':'F32','shape':[1],'data_offsets':[0, 4]}}).encode()
            (model/'weights.safetensors').write_bytes(struct.pack('<Q',len(header))+header+b'xx')
            with self.assertRaisesRegex(ValueError,'incomplete or invalid'):
                validate_model(model)

    def test_truncated_wav_is_rejected(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'truncated.wav'
            with wave.open(str(path), 'wb') as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(np.zeros(160,dtype='<i2').tobytes())
            raw = path.read_bytes();path.write_bytes(raw[:-8])
            with self.assertRaisesRegex(ValueError, 'truncated'):
                read_wav(path)


if __name__ == '__main__':unittest.main()
