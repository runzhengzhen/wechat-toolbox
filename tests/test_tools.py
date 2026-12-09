import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from tools.chat_words import direct_text, count_rows
from tools.export_chat import collect
from wechat_local_reader.cli import demo
from wechat_local_reader.config import Config

class ToolTests(unittest.TestCase):
    def test_quoted_original_and_forward_excluded(self):
        quote='<msg><appmsg><type>57</type><title>new words</title><refermsg><content>secret original</content></refermsg></appmsg></msg>'
        self.assertEqual(direct_text({'type':49,'raw':quote}), 'new words')
        self.assertEqual(direct_text({'type':49,'raw':quote.replace('57','19')}), '')
        self.assertEqual(direct_text({'type':49,'raw':'<msg/>'}), '')
        counts,included,_=count_rows([{'type':1,'raw':'hello hello'},{'type':3,'raw':'hidden'}],str.split,set())
        self.assertEqual((counts['hello'], included),(2,1))

    def test_demo_export_and_normalizer_missing_app(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            config=Config(data=root/'private',source=root/'original')
            demo(config)
            result=collect(config,'wxid_demo','wxid_friend')
            self.assertEqual(result['count'],3)
            row={'ref':'demo-1','local_type':49,'message_content':'<msg/>','time':'2026-01-01','speaker':'demo','source':'synthetic','table':'Msg_demo','_rid':1,'local_id':1,'server_id':1}
            (root/'messages_raw.json').write_text(json.dumps([row]))
            tool=Path(__file__).resolve().parents[1]/'tools/normalize.py'
            process=subprocess.run([sys.executable,str(tool),str(root)],capture_output=True,text=True)
            self.assertEqual(process.returncode,0,process.stderr)
            self.assertEqual(len(json.loads((root/'messages.json').read_text())),1)

    def test_export_pagination(self):
        from unittest.mock import patch
        snapshots=[]
        def fake(*args,**kwargs):
            snapshots.append(kwargs['snapshot'])
            return {'items':[kwargs['offset']], 'snapshot':'a'*32,'next_offset':500 if kwargs['offset']==0 else None}
        with patch('tools.export_chat.query',side_effect=fake):
            self.assertEqual(collect(None,'demo','friend')['items'],[0,500])
        self.assertEqual(snapshots,[None,'a'*32])

if __name__=='__main__':unittest.main()
