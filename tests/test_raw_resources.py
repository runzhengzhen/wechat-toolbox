import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zstandard
from tools.editorial_workspace import instant, normalize
from tools.export_raw import collect, verified_snapshot
from tools.media_resources import collect as resources


class RawResourceTests(unittest.TestCase):
    def test_xml_and_compressed_text_survive_export_and_forward_parsing(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'snapshot.db';chat='wxid_friend'
            table='Msg_'+hashlib.md5(chat.encode()).hexdigest()
            xml='<msg><appmsg><type>19</type><title>资料</title><recorditem><![CDATA[<recordinfo><datalist><dataitem><sourcename>示例原作者</sourcename><datadesc>修改标题</datadesc></dataitem></datalist></recordinfo>]]></recorditem></appmsg></msg>'
            with sqlite3.connect(path) as c:
                c.execute('CREATE TABLE Name2Id(user_name TEXT)');c.execute('INSERT INTO Name2Id VALUES (?)',(chat,))
                c.execute(f'CREATE TABLE {table}(local_type INT,create_time INT,message_content BLOB,real_sender_id INT,server_id INT)')
                c.execute(f'INSERT INTO {table} VALUES(49,?,?,?,?)',(1767225600,xml,1,100))
                c.execute(f'INSERT INTO {table} VALUES(1,?,?,?,?)',(1767225660,zstandard.ZstdCompressor().compress('合成文本'.encode()),9,101))
            before = path.read_bytes();bundle=collect([path],chat)
            self.assertEqual(path.read_bytes(),before);self.assertEqual(bundle['count'],2)
            row=bundle['items'][0];self.assertEqual(row['raw'],xml)
            normalized=normalize(row,'M1','F1',0,None)
            self.assertEqual(normalized['children'][0]['speaker'],'示例原作者')
            self.assertEqual(bundle['items'][1]['raw'],'合成文本')
            self.assertEqual(bundle['items'][1]['sender_name'],'未知发送者')
            filtered=collect([path],chat,instant('2026-01-01T08:00:00'),instant('2026-01-01T08:01:00'))
            self.assertEqual(filtered['count'],1)
            self.assertEqual(collect([path],'demo-no-table')['count'],0)
            # Separate snapshots retain equal server IDs as separately traceable records.
            self.assertEqual(collect([path,path],chat)['count'],4)
            Path(str(path)+'-wal').write_bytes(b'pending')
            with self.assertRaisesRegex(ValueError,'WAL/journal'):verified_snapshot(path)

    def test_resource_candidates_are_scoped_and_not_assumed_to_be_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'resource.db'
            with sqlite3.connect(path) as c:
                c.execute('CREATE TABLE ChatName2Id(user_name TEXT)')
                c.executemany('INSERT INTO ChatName2Id VALUES (?)',[('wxid_friend',),('demo-other',)])
                c.execute('CREATE TABLE MessageResourceInfo(message_id INT,chat_id INT,message_svr_id INT,message_local_id INT,message_local_type INT,message_create_time INT,packed_info BLOB)')
                c.executemany('INSERT INTO MessageResourceInfo VALUES(?,?,?,?,?,?,?)',[(1,1,9,2,3,10,b'hash:'+b'a'*32+b';'+b'a'*32),(2,1,10,3,3,11,b'unsupported'),(3,2,11,4,3,12,b'b'*32)])
            result=resources(path,'wxid_friend');self.assertEqual(len(result['items']),2)
            self.assertEqual(result['items'][0]['hash_candidates'],['a'*32])
            self.assertEqual(result['items'][0]['status'],'candidates_unverified')
            self.assertEqual(result['items'][1]['status'],'no_supported_hash')
            self.assertEqual(resources(path,'demo-missing')['items'],[])


if __name__=='__main__':unittest.main()
