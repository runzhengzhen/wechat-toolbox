import hashlib
from pathlib import Path
import tempfile
import unittest

from tools.article_evidence import inspect_article, catalog_page


class ArticleEvidenceTests(unittest.TestCase):
    def test_body_scope_hash_and_reprint_links(self):
        raw = '''<title>合成转载样本</title><body><nav>示例作者</nav>
<div id="js_content"><p>合成文章正文足够长。</p><p>编辑：示 例 作 者</p>
<script>示例作者</script><a href="https://mp.weixin.qq.com/s/demo">原文</a>
<a href="https://mp.weixin.qq.com/s/demo">重复原文</a>
<a href="https://mp.weixin.qq.com.evil.test/s/no">伪链接</a></div></body>'''.encode()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'sample.html';path.write_bytes(raw)
            row = inspect_article(path, '示例作者')
            self.assertEqual(path.read_bytes(), raw)
            self.assertEqual(row['source_sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(row['scope'], '#js_content')
            self.assertEqual(len(row['matches']), 1)
            self.assertEqual(row['status'], 'text_match_needs_review')
            self.assertEqual(row['original_link_candidates'], ['https://mp.weixin.qq.com/s/demo'])

    def test_explicit_scope_and_missing_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'sample.html'
            path.write_text('<body><nav>示例作者</nav><article>其他正文</article></body>')
            self.assertEqual(inspect_article(path, '示例作者', 'article')['status'], 'no_text_match')
            self.assertIn('body_fallback', inspect_article(path, '示例作者')['scope'])
            with self.assertRaisesRegex(ValueError, 'selector'):
                inspect_article(path, '示例作者', '#missing')
            with self.assertRaises(ValueError):inspect_article(path, '  ')

    def test_catalog_does_not_embed_untrusted_markup(self):
        row = {'source': '<img src=x onerror=alert(1)>', 'title': '</h2><script>bad()</script>',
               'status': 'text_match_needs_review', 'matches': [{'excerpt': '<iframe src=x>'}],
               'original_link_candidates': ['https://mp.weixin.qq.com/s/demo?x="bad']}
        page = catalog_page([row])
        self.assertNotIn('<script>', page)
        self.assertNotIn('<iframe', page)
        self.assertNotIn('<img', page)
        self.assertIn('&lt;iframe', page)
        self.assertIn("default-src 'none'", page)


if __name__ == '__main__':unittest.main()
