import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.article_index import collect as index_articles, extract, identity
from tools.collect_artifacts import collect as copy_artifacts


class HistoricalArchiveTests(unittest.TestCase):
    def test_saved_multi_article_json_preserves_variants_and_sources(self):
        first='https://mp.weixin.qq.com/s?__biz=DEMO&mid=12&idx=1&chksm=one'
        second='https://mp.weixin.qq.com/s?idx=1&mid=12&__biz=DEMO&chksm=two'
        payload={'general_msg_list':json.dumps({'list':[
            {'comm_msg_info':{'datetime':123},'app_msg_ext_info':{'title':'Main','content_url':first,
             'multi_app_msg_item_list':[{'title':'Second','content_url':'https://mp.weixin.qq.com/s/demo-two'}]}},
            {'title':'Variant','url':second}]})}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'listing.json';path.write_text(json.dumps(payload))
            before=path.read_bytes();result=index_articles([path]);self.assertEqual(path.read_bytes(),before)
            self.assertEqual(len(result['articles']),2)
            occurrences=result['articles'][0]['occurrences']
            self.assertEqual([x['url'] for x in occurrences],[first,second])
            self.assertEqual(occurrences[0]['publish_time'],123)
            self.assertEqual(result['sources'][0]['sha256'],hashlib.sha256(before).hexdigest())

    def test_review_ids_require_matching_explicit_book(self):
        raw=json.dumps({'data':[{'title':'Demo','reviewId':'MP_WXS_123_ab-c'},
                               {'title':'Other','reviewId':'MP_WXS_999_wrong'}]}).encode()
        self.assertEqual(extract(raw,'json'),[])
        rows=extract(raw,'json','MP_WXS_123')
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['url'],'https://mp.weixin.qq.com/s/ab-c')
        for url in ['https://mp.weixin.qq.com.evil.test/s/a','https://secret@mp.weixin.qq.com/s/a',
                    'javascript:alert(1)','https://mp.weixin.qq.com/login']:
            self.assertIsNone(identity(url))

    def test_html_links_and_bad_listing_report(self):
        rows=extract(b'<a href="/s/demo?x=1&amp;y=2">Sample</a>','html')
        self.assertEqual(rows[0]['url'],'https://mp.weixin.qq.com/s/demo?x=1&y=2')
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bad.json';path.write_text('{broken')
            result=index_articles([path])
            self.assertEqual(result['articles'],[]);self.assertEqual(len(result['failures']),1)
        with self.assertRaises(ValueError):extract(b'{"publish_info":"{broken"}','json')

    def test_copy_deduplicates_contents_but_keeps_originals_and_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);inputs=root/'inputs';inputs.mkdir()
            a=inputs/'a.txt';b=inputs/'b.html';c=inputs/'version.txt'
            a.write_bytes(b'original');b.write_bytes(b'original');c.write_bytes(b'changed')
            result=copy_artifacts([a,b,c],root/'output')
            self.assertEqual(result['unique_files'],2);self.assertEqual(result['source_occurrences'],3)
            self.assertEqual(len(result['records'][0]['sources']),2)
            self.assertEqual(a.read_bytes(),b'original');self.assertEqual(b.read_bytes(),b'original')
            for row in result['records']:
                copy=root/'output'/row['copy']
                self.assertEqual(hashlib.sha256(copy.read_bytes()).hexdigest(),row['sha256'])
                self.assertEqual(copy.stat().st_mode&0o777,0o600)
            with self.assertRaises(ValueError):copy_artifacts([a],root/'output')
            with self.assertRaises(ValueError):copy_artifacts([inputs],root/'bad-output')


if __name__=='__main__':unittest.main()
