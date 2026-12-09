import hashlib
import hmac
import json
import os
import sqlite3
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Crypto.Cipher import AES
from wechat_local_reader import core
from wechat_local_reader.cli import demo, timestamp
from wechat_local_reader.config import Config, REPO, private_dir
from wechat_local_reader.mcp_server import call_tool, dispatch
from wechat_local_reader.store import build_index, index_path, query, sync


def encrypt(page, number, key, salt):
    start = 16 if number == 1 else 0
    iv = bytes([number]) * 16
    payload = (salt if start else b'') + AES.new(key, AES.MODE_CBC, iv).encrypt(page[start:4016]) + iv
    mk = hashlib.pbkdf2_hmac('sha512', key, bytes(x ^ 0x3a for x in salt), 2, 32)
    return payload + hmac.new(mk, payload[start:] + struct.pack('<I', number), 'sha512').digest()


class CryptoTests(unittest.TestCase):
    def test_page_authentication_rejects_corruption(self):
        key, salt = bytes(range(32)), bytes(range(16))
        plain = core.MAGIC + bytes(4080)
        page = encrypt(plain, 1, key, salt)
        self.assertEqual(core.decrypt_page(page, 1, key, salt), plain)
        bad = bytearray(page)
        bad[30] ^= 1
        with self.assertRaises(ValueError):
            core.decrypt_page(bytes(bad), 1, key, salt)

    def test_wal_only_applies_valid_committed_transactions(self):
        key, salt = bytes(range(32)), bytes(range(16))
        with tempfile.TemporaryDirectory() as tmp:
            target, wal = Path(tmp) / 'out.db', Path(tmp) / 'out.db-wal'
            target.write_bytes(bytes(8192))
            header = struct.pack('>IIII', 0x377f0682, 3007000, 4096, 0) + b'abcdefgh'
            rolling = core.wal_checksum(header, (0, 0), '<')
            content = header + struct.pack('>II', *rolling)
            for i, commit in [(1, 2), (2, 0)]:
                head = struct.pack('>II', 2, commit) + b'abcdefgh'
                page = encrypt(bytes([i]) * 4016 + bytes(80), 2, key, salt)
                rolling = core.wal_checksum(head[:8] + page, rolling, '<')
                content += head + struct.pack('>II', *rolling) + page
            wal.write_bytes(content)
            self.assertEqual(core.apply_wal(wal, target, key, salt), 1)
            self.assertEqual(target.read_bytes()[4096:8112], bytes([1]) * 4016)

    def test_encrypted_sqlite_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with sqlite3.connect(root / 'plain.db') as con:
                con.execute('VACUUM')
            page = bytearray((root / 'plain.db').read_bytes())
            page[20] = 80
            page[105:107] = struct.pack('>H', 4016)
            password, salt = bytes(range(32)), bytes(range(16))
            key = hashlib.pbkdf2_hmac('sha512', password, salt, 256000, 32)
            source, target = root / 'cipher.db', root / 'out.db'
            source.write_bytes(encrypt(bytes(page), 1, key, salt))
            original = source.read_bytes()
            self.assertEqual(core.decrypt_database(source, target, [password.hex()], {}), 0)
            self.assertEqual(source.read_bytes(), original)
            with sqlite3.connect(target) as con:
                self.assertEqual(con.execute('PRAGMA quick_check').fetchone()[0], 'ok')

    def test_failed_decryption_keeps_previous_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / 'bad.db', Path(tmp) / 'out.db'
            source.write_bytes(b'bad')
            target.write_bytes(b'previous')
            with self.assertRaises(ValueError):
                core.decrypt_database(source, target, {}, {})
            self.assertEqual(target.read_bytes(), b'previous')

    def test_snapshot_does_not_open_evicted_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, folder = root / 'source.db', root / 'copy'
            folder.mkdir()
            source.write_bytes(b'new')
            target = folder / source.name
            target.write_bytes(b'old')
            (folder / 'source.db-wal').write_bytes(b'stale')
            original_copy = core.shutil.copyfile
            def guarded(src, dst):
                self.assertNotEqual(Path(dst), target)
                return original_copy(src, dst)
            with patch.object(core.shutil, 'copyfile', side_effect=guarded):
                core.snapshot(source, folder)
            self.assertEqual(target.read_bytes(), b'new')
            self.assertEqual(source.read_bytes(), b'new')
            self.assertFalse((folder / 'source.db-wal').exists())

    def test_new_wal_during_snapshot_triggers_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, folder = root / 'source.db', root / 'copy'
            folder.mkdir()
            source.write_bytes(b'database')
            original_copy = core.shutil.copyfile
            created = False
            def copy_and_create_wal(src, dst):
                nonlocal created
                result = original_copy(src, dst)
                if not created:
                    Path(str(source) + '-wal').write_bytes(b'new committed data')
                    created = True
                return result
            with patch.object(core.shutil, 'copyfile', side_effect=copy_and_create_wal):
                core.snapshot(source, folder)
            self.assertEqual((folder / 'source.db-wal').read_bytes(), b'new committed data')

    def test_symlinked_wal_is_rejected_without_reading_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source, folder = root / 'source.db', root / 'copy'
            folder.mkdir()
            source.write_bytes(b'database')
            secret = root / 'unrelated.txt'
            secret.write_bytes(b'unrelated data')
            Path(str(source) + '-wal').symlink_to(secret)
            with self.assertRaises(ValueError):
                core.snapshot(source, folder)
            self.assertEqual(list(folder.iterdir()), [])


class QueryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.config = Config(root / 'original', root / 'private')
        demo(self.config)

    def tearDown(self):
        self.tmp.cleanup()

    def test_sender_mapping_pagination_and_literal_search(self):
        page = query(self.config, 'wxid_demo', sender='other', limit=1)
        self.assertEqual(len(page['items']), 1)
        self.assertEqual(page['next_offset'], 1)
        self.assertEqual(page['items'][0]['sender_id'], 'wxid_friend')
        self.assertEqual(page['items'][0]['is_self'], 0)
        second = query(self.config, 'wxid_demo', sender='other', offset=1)
        self.assertEqual(len(second['items']), 1)
        self.assertIsNone(second['next_offset'])
        self.assertEqual(len(query(self.config, 'wxid_demo', text="' OR 1=1 --")['items']), 0)
        self.assertNotIn('raw', page['items'][0])

    def test_exclusive_date_end(self):
        rows = query(self.config, 'wxid_demo', since=1761955200, until=1761955260)['items']
        self.assertEqual(len(rows), 1)
        self.assertEqual(timestamp('2026-01-02', 'Asia/Shanghai') -
                         timestamp('2026-01-01', 'Asia/Shanghai'), 86400)

    def test_invalid_scope_and_limits_rejected(self):
        for account in ('../wxid_demo', '/tmp', '', 'x/y'):
            with self.assertRaises(ValueError):
                index_path(self.config, account)
        for limit in (0, 501, True, '10'):
            with self.assertRaises(ValueError):
                query(self.config, 'wxid_demo', limit=limit)
        with self.assertRaises(ValueError):
            query(self.config, 'wxid_demo', since=10, until=1)
        with self.assertRaises(ValueError):
            Config(self.config.source, REPO / 'private')
        with self.assertRaises(ValueError):
            Config(self.config.source, self.config.source / 'output')

    def test_private_roots_reject_git_worktrees_and_output_symlinks(self):
        root = Path(self.tmp.name)
        checkout = root / 'checkout'
        checkout.mkdir()
        (checkout / '.git').mkdir()
        with self.assertRaises(ValueError):
            Config(self.config.source, checkout / 'private')
        target = root / 'unrelated'
        target.mkdir()
        link = root / 'linked-output'
        link.symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            private_dir(link)

    def test_malformed_attachment_does_not_expose_raw_xml(self):
        decoded = Path(self.tmp.name) / 'attachments'
        decoded.mkdir()
        table = 'Msg_' + hashlib.md5(b'wxid_friend').hexdigest()
        with sqlite3.connect(decoded / 'message_demo.db') as con:
            con.execute('CREATE TABLE Name2Id (user_name TEXT)')
            con.execute('INSERT INTO Name2Id VALUES (?)', ('wxid_friend',))
            con.execute(f'CREATE TABLE {table} (local_type INT, create_time INT, message_content TEXT, real_sender_id INT)')
            con.execute(f'INSERT INTO {table} VALUES (49,1,?,1)', ('<msg><aeskey>synthetic-private-value',))
        target = Path(self.tmp.name) / 'attachments.sqlite'
        build_index(decoded, target, self_id='wxid_demo')
        with sqlite3.connect(target) as con:
            content = con.execute('SELECT content FROM messages').fetchone()[0]
        self.assertNotIn('synthetic-private-value', content)
        self.assertIn('malformed metadata', content)

    def test_pagination_can_stay_on_original_snapshot(self):
        first = query(self.config, 'wxid_demo', limit=1)
        folder = self.config.account_dir('wxid_demo')
        old_run = index_path(self.config, 'wxid_demo').parent
        import shutil
        import uuid
        run_id = uuid.uuid4().hex
        new_run = old_run.parent / run_id
        shutil.copytree(old_run, new_run)
        with sqlite3.connect(new_run / 'messages.sqlite') as con:
            con.execute("UPDATE messages SET content='new snapshot'")
        (folder / 'current.json').write_text(json.dumps({'run_id': run_id}))
        self.assertEqual(query(self.config, 'wxid_demo')['items'][0]['content'], 'new snapshot')
        pinned = query(self.config, 'wxid_demo', snapshot=first['snapshot'], offset=first['next_offset'])
        self.assertEqual(pinned['items'][0]['content'], 'Synthetic reply: thank you.')
        self.assertEqual(call_tool(self.config, 'wxid_demo', 'read_messages',
                                  {'chat': 'wxid_friend'}, snapshot=first['snapshot'])['snapshot'], first['snapshot'])

    def test_invalid_mcp_params_do_not_crash_server(self):
        for params in ([], None, 'not an object', 42):
            response = dispatch(self.config, 'wxid_demo', {
                'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': params})
            self.assertEqual(response['error']['code'], -32602)

    def test_failed_sync_does_not_publish_a_partial_index(self):
        original = index_path(self.config, 'wxid_demo')
        source = self.config.source / 'wxid_demo/db_storage/contact'
        source.mkdir(parents=True)
        (source / 'bad.db').write_bytes(bytes(8192))
        keyfile = Path(self.tmp.name) / 'synthetic-keys.json'
        keyfile.write_text('{}')
        with self.assertRaises(ValueError):
            sync(self.config, 'wxid_demo', keys=keyfile)
        self.assertEqual(index_path(self.config, 'wxid_demo'), original)
        self.assertEqual(len(query(self.config, 'wxid_demo')['items']), 3)

    def test_mcp_is_scoped_read_only_and_rejects_unknown_arguments(self):
        self.assertEqual(len(call_tool(self.config, 'wxid_demo', 'read_messages',
                                     {'chat': 'wxid_friend'})['items']), 3)
        for name, args in [('send_message', {}), ('read_messages', {}),
                           ('read_messages', {'chat': 'wxid_friend', 'account': 'other'}),
                           ('list_chats', {'limit': '10'})]:
            with self.assertRaises(ValueError):
                call_tool(self.config, 'wxid_demo', name, args)
        response = dispatch(self.config, 'wxid_demo', {'jsonrpc': '2.0', 'id': 1,
                            'method': 'tools/call', 'params': {'name': 'send_message'}})
        self.assertTrue(response['result']['isError'])

    def test_stdio_protocol_has_only_json_on_stdout(self):
        requests = [dict(jsonrpc='2.0', id=1, method='initialize', params={'protocolVersion': '2024-11-05'}),
                    dict(jsonrpc='2.0', method='notifications/initialized'),
                    dict(jsonrpc='2.0', id=2, method='tools/list'),
                    dict(jsonrpc='2.0', id=3, method='tools/call', params={
                        'name': 'read_messages', 'arguments': {'chat': 'wxid_friend', 'limit': 1}})]
        result = subprocess.run([sys.executable, '-m', 'wechat_local_reader', '--data-dir',
                                 str(self.config.data), 'mcp', '--account', 'wxid_demo'],
                                input='\n'.join(map(json.dumps, requests)) + '\n',
                                text=True, capture_output=True, check=True, cwd=REPO)
        responses = list(map(json.loads, result.stdout.splitlines()))
        self.assertEqual([r['id'] for r in responses], [1, 2, 3])
        self.assertEqual(len(responses[1]['result']['tools']), 3)
        self.assertEqual(len(json.loads(responses[2]['result']['content'][0]['text'])['items']), 1)
        self.assertEqual(result.stderr, '')


if __name__ == '__main__':
    unittest.main()
