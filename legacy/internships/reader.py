"""本地只读微信快照、消息索引和招聘线索筛选。"""
import argparse
import csv
import hashlib
import hmac
import json
import os
import re
import shutil
import sqlite3
import struct
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

BASE = Path(__file__).resolve().parents[1]
DATA = Path(os.environ["WCHAT_LEGACY_DATA"]).expanduser().resolve()
if Path(__file__).resolve().parents[2] in (DATA,*DATA.parents):
    raise ValueError("WCHAT_LEGACY_DATA must be outside this repository")
SOURCE = Path.home() / 'Library/Containers/com.tencent.xinWeChat/Data/Documents/xwechat_files'
PAGE = 4096
MAGIC = b'SQLite format 3\0'
RECRUIT = re.compile(r'招聘|招募|内推|校招|社招|春招|秋招|实习生|应聘|投递|简历|急招|诚聘|hiring|job opening', re.I)
DETAIL = re.compile(r'岗位|职位|任职|薪资|工作地点|申请|面试|截止|部门|学历|本科|硕士|博士|实习|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}')
GROUP = re.compile(r'招聘|求职|就业|内推|实习|校招|找工作|招工')


def dump(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2))
    tmp.chmod(0o600)
    tmp.replace(path)


def accounts():
    return [{'account': p.parent.name, 'database_count': len(list(p.rglob('*.db'))),
             'message_bytes': sum(f.stat().st_size for f in (p / 'message').glob('*') if f.is_file())}
            for p in sorted(SOURCE.glob('*/db_storage'))]


def verify_page(page, number, key, salt):
    mac_key = hashlib.pbkdf2_hmac('sha512', key, bytes(x ^ 0x3A for x in salt), 2, 32)
    start = 16 if number == 1 else 0
    digest = hmac.new(mac_key, page[start:4032] + struct.pack('<I', number), 'sha512').digest()
    return hmac.compare_digest(digest, page[4032:4096])


def decrypt_page(page, number, key, salt):
    from Crypto.Cipher import AES
    if len(page) != PAGE or not verify_page(page, number, key, salt):
        raise ValueError('数据库页认证失败：第 %s 页' % number)
    start = 16 if number == 1 else 0
    plain = AES.new(key, AES.MODE_CBC, page[4016:4032]).decrypt(page[start:4016])
    return (MAGIC if number == 1 else b'') + plain + bytes(80)


def wal_checksum(data, previous, endian):
    if len(data) % 8:
        raise ValueError('WAL 校验长度错误')
    s0, s1 = previous
    words = struct.unpack(endian + 'I' * (len(data) // 4), data)
    for i in range(0, len(words), 2):
        s0 = (s0 + words[i] + s1) & 0xffffffff
        s1 = (s1 + words[i + 1] + s0) & 0xffffffff
    return s0, s1


def apply_wal(wal, output, key, salt):
    if not wal.exists() or wal.stat().st_size < 32:
        return 0
    with wal.open('rb') as stream:
        header = stream.read(32)
        magic, version, page_size = struct.unpack('>III', header[:12])
        if magic not in (0x377f0682, 0x377f0683) or page_size != PAGE or version != 3007000:
            raise ValueError('不支持的 WAL 格式')
        endian = '<' if magic == 0x377f0682 else '>'
        rolling = wal_checksum(header[:24], (0, 0), endian)
        if rolling != struct.unpack('>II', header[24:32]):
            raise ValueError('WAL 头校验失败')
        frames, last_commit, database_size = [], 0, 0
        while True:
            frame = stream.read(24)
            if len(frame) != 24:
                break
            page = stream.read(PAGE)
            if len(page) != PAGE or frame[8:16] != header[16:24]:
                break  # SQLite WAL 可以包含旧周期或尚未写完的尾部。
            expected = wal_checksum(frame[:8] + page, rolling, endian)
            if expected != struct.unpack('>II', frame[16:24]):
                break
            rolling = expected
            page_no, commit = struct.unpack('>II', frame[:8])
            if not page_no:
                raise ValueError('非法 WAL 页编号')
            frames.append((page_no, stream.tell() - PAGE))
            if commit:
                last_commit, database_size = len(frames), commit
        with output.open('r+b') as out:
            for page_no, position in frames[:last_commit]:
                if page_no > database_size:
                    continue
                stream.seek(position)
                out.seek((page_no - 1) * PAGE)
                out.write(decrypt_page(stream.read(PAGE), page_no, key, salt))
            if last_commit:
                out.truncate(database_size * PAGE)
    return last_commit


def snapshot(src, folder):
    files = [src] + ([Path(str(src) + '-wal')] if Path(str(src) + '-wal').exists() else [])
    for attempt in range(3):
        before = [(p.stat().st_size, p.stat().st_mtime_ns) for p in files]
        for p in files:
            # Replace cloud-evicted derived copies without hydrating them first.
            with tempfile.NamedTemporaryFile(dir=folder, prefix=p.name + '.', delete=False) as tmp:
                temporary = Path(tmp.name)
            try:
                shutil.copyfile(p, temporary)
                temporary.replace(folder / p.name)
            finally:
                temporary.unlink(missing_ok=True)
        after = [(p.stat().st_size, p.stat().st_mtime_ns) for p in files]
        if before == after:
            if len(files) == 1:
                Path(str(folder / src.name) + '-wal').unlink(missing_ok=True)
            return folder / src.name
        time.sleep(.2)
    raise RuntimeError('微信正在持续写入此数据库，请稍后重试：' + src.name)


def decrypt_database(src, output, credentials, cache):
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=output.name + '.', delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        frames = _decrypt_database(src, temporary, credentials, cache)
        temporary.replace(output)
        return frames
    finally:
        temporary.unlink(missing_ok=True)


def _decrypt_database(src, output, credentials, cache):
    with src.open('rb') as stream:
        first = stream.read(PAGE)
        if len(first) != PAGE:
            raise ValueError('空库或数据库尚未初始化')
        salt = first[:16]
        key = cache.get(salt.hex())
        if key is None:
            record = credentials.get(salt.hex()) if isinstance(credentials, dict) else None
            if record:
                candidate = bytes.fromhex(record['key'] if isinstance(record, dict) else record)
                if verify_page(first, 1, candidate, salt):
                    key = candidate
                    cache[salt.hex()] = key
            elif not isinstance(credentials, dict):
                for password in credentials:
                    candidate = hashlib.pbkdf2_hmac('sha512', bytes.fromhex(password), salt, 256000, 32)
                    if verify_page(first, 1, candidate, salt):
                        key = candidate
                        cache[salt.hex()] = key
                        break
        if key is None:
            raise ValueError('没有通过认证的密钥')
        with output.open('wb') as out:
            out.write(decrypt_page(first, 1, key, salt))
            number = 2
            while True:
                page = stream.read(PAGE)
                if not page:
                    break
                out.write(decrypt_page(page, number, key, salt))
                number += 1
    nwal = apply_wal(Path(str(src) + '-wal'), output, key, salt)
    with sqlite3.connect(output.as_uri() + '?mode=ro', uri=True) as con:
        if con.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('解密后数据库完整性检查失败')
    return nwal


def text(value):
    if value is None:
        return ''
    if isinstance(value, bytes):
        if value[:4] == b'\x28\xb5\x2f\xfd':
            import zstandard
            value = zstandard.ZstdDecompressor().decompress(value, max_output_size=64 * 1024 * 1024)
        return value.decode('utf-8', 'replace')
    return str(value)


def connect(path):
    con = sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)
    con.row_factory = sqlite3.Row
    con.text_factory = bytes
    return con


def table_names(con):
    return [text(r[0]) for r in con.execute("select name from sqlite_master where type='table'")]


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def index_messages(folder):
    names = {}
    decoded = folder / '完整导出' / '_解密库'
    for p in sorted(decoded.glob('*.db')):
        if not (p.name.startswith('contact_') or p.name.startswith('session_') or p.name.startswith('message_')):
            continue
        with connect(p) as con:
            for table in table_names(con):
                if table.lower() not in ('contact', 'sessiontable', 'name2id'):
                    continue
                for row in con.execute('SELECT * FROM ' + quote(table)):
                    d = dict(row)
                    user = text(d.get('username', d.get('user_name')))
                    if not user:
                        continue
                    label = text(d.get('remark')) or text(d.get('nick_name')) or names.get(user) or user
                    names[user] = label
    hashes = {hashlib.md5(user.encode()).hexdigest(): user for user in names}
    final_target = folder / '消息索引.sqlite'
    with tempfile.NamedTemporaryFile(dir=folder, prefix='消息索引.', suffix='.sqlite', delete=False) as tmp:
        target = Path(tmp.name)
    with sqlite3.connect(target) as out:
        out.execute('CREATE TABLE IF NOT EXISTS messages (source TEXT, table_name TEXT, row_id INTEGER, chat_id TEXT, chat_name TEXT, ts INTEGER, type INTEGER, sender TEXT, content TEXT, raw TEXT, PRIMARY KEY(source,table_name,row_id))')
        with out:
            out.execute('DELETE FROM messages')  # 仅重建本工具的派生索引。
            for p in sorted(decoded.glob('message_*.db')):
                if p.stem in ('message_message_fts', 'message_message_resource'):
                    continue
                with connect(p) as con:
                    for table in table_names(con):
                        if not re.fullmatch(r'Msg_[0-9a-fA-F]{32}', table):
                            continue
                        user = hashes.get(table[4:], 'unknown:' + table[4:])
                        for row in con.execute('SELECT rowid AS _rid, * FROM ' + quote(table)):
                            d = dict(row)
                            raw = text(d.get('message_content'))
                            kind = int(d.get('local_type') or 0) & 0xffffffff
                            sender = str(d.get('real_sender_id') or '')
                            body = raw
                            prefix = re.match(r'^([^:\n]{5,100}):\n', body)
                            if prefix:
                                sender = names.get(prefix[1], prefix[1])
                                body = body[prefix.end():]
                            if kind == 49:
                                try:
                                    root = ElementTree.fromstring(body)
                                    body = '\n'.join(v for v in [root.findtext('.//title'), root.findtext('.//des'), root.findtext('.//url')] if v)
                                except ElementTree.ParseError:
                                    pass
                            elif kind in (3, 34, 43, 47):
                                body = {3:'[图片：待识别]',34:'[语音：待转写]',43:'[视频]',47:'[表情]'}[kind]
                            out.execute('INSERT OR REPLACE INTO messages VALUES (?,?,?,?,?,?,?,?,?,?)',
                                        (p.name, table, d['_rid'], user, names.get(user, user), int(d.get('create_time') or 0), kind, sender, body, raw))
        stats = out.execute('SELECT COUNT(*),COUNT(DISTINCT chat_id),MIN(ts),MAX(ts) FROM messages').fetchone()
    out.close()
    target.replace(final_target)
    dump(folder / '索引状态.json', dict(zip(['messages','chats','first_timestamp','last_timestamp'], stats)))
    return stats


def sync(account):
    if account not in [a['account'] for a in accounts()]:
        raise ValueError('账号不存在，请先 inspect')
    folder = DATA / account
    secret = folder / 'all_keys.json'
    if not secret.exists():
        raise ValueError('尚无数据库密钥。需要先完成用户批准的首次密钥采集。')
    credentials = json.loads(secret.read_text())
    snapshots = folder / '加密快照'
    export_dir = folder / '完整导出'
    decoded = export_dir / '_解密库'
    snapshots.mkdir(parents=True, mode=0o700, exist_ok=True)
    export_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    decoded.mkdir(mode=0o700, exist_ok=True)
    results, cache = [], {}
    for src in sorted((SOURCE / account / 'db_storage').rglob('*.db')):
        relative = src.relative_to(SOURCE / account / 'db_storage')
        if relative.parts[0] not in ('message', 'contact', 'session') or src.name.startswith(('media_', 'message_fts', 'contact_fts', 'weclaw')):
            continue
        name = str(relative).replace('/', '_')
        if src.stat().st_size < PAGE:
            results.append({'database':str(relative),'status':'未初始化，跳过'})
            continue
        snap_dir = snapshots / relative.parent
        snap_dir.mkdir(mode=0o700, exist_ok=True)
        snap = snapshot(src, snap_dir)
        output = decoded / name
        wal = decrypt_database(snap, output, credentials, cache)
        results.append({'database':str(relative), 'status':'ok','committed_wal_frames':wal})
        print('已验证并解密：' + str(relative))
    dump(folder / '同步状态.json', {'time':datetime.now().isoformat(), 'databases':results})
    stats = index_messages(folder)
    print('已建立本地索引：%s 条消息，%s 个会话' % stats[:2])


def jobs(account, days):
    folder = DATA / account
    db = folder / '消息索引.sqlite'
    if not db.exists():
        raise ValueError('尚无消息索引，请先完成密钥采集并 sync。')
    since = int((datetime.now() - timedelta(days=days)).timestamp())
    grouped, images, unmatched = {}, 0, 0
    with connect(db) as con:
        rows = con.execute('SELECT * FROM messages WHERE ts>=? ORDER BY ts DESC', (since,))
        for row in rows:
            d = dict(row)
            body, chat = text(d['content']), text(d['chat_name'])
            user = text(d['chat_id'])
            if user.startswith('unknown:'):
                unmatched += 1
            if d['type'] == 3 and GROUP.search(chat):
                images += 1
            if not RECRUIT.search(body) or not DETAIL.search(body):
                continue
            fingerprint = hashlib.sha256(re.sub(r'\s+', '', body).encode()).hexdigest()[:24]
            source = {'群名或会话':chat,'会话ID':user,'时间':datetime.fromtimestamp(d['ts']).isoformat(' '),'消息定位':f"{text(d['source'])}/{text(d['table_name'])}/{d['row_id']}"}
            if fingerprint not in grouped:
                grouped[fingerprint] = {'编号':fingerprint,'原文':body, '链接':re.findall(r'https?://[^\s<>]+', body),'来源':[],'状态':'待核实有效期与岗位匹配'}
            grouped[fingerprint]['来源'].append(source)
    entries = list(grouped.values())
    dump(folder / '招聘线索.json', {'生成时间':datetime.now().isoformat(),'范围天数':days,'线索数':len(entries),'招聘群待识别图片数':images,'未匹配会话名称的消息数':unmatched,'线索':entries})
    with (folder / '招聘线索.csv').open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.writer(out)
        writer.writerow(['编号','最近发布时间','来源群或会话','转发出现次数','链接','原文','状态'])
        for item in entries:
            writer.writerow([item['编号'],item['来源'][0]['时间'],' / '.join(dict.fromkeys(s['群名或会话'] for s in item['来源'])),len(item['来源']),'\n'.join(item['链接']),item['原文'],item['状态']])
    print('已导出 %d 条去重后的招聘线索；招聘群还有 %d 张图片待识别。' % (len(entries), images))


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('inspect')
    for command in ('sync', 'jobs'):
        p = sub.add_parser(command)
        p.add_argument('--account', required=True)
        if command == 'jobs':
            p.add_argument('--days', type=int, default=30)
    args = parser.parse_args()
    try:
        if args.command == 'inspect':
            info = {'accounts':accounts(), 'has_candidate_key':any((DATA / a['account'] / 'all_keys.json').exists() for a in accounts())}
            dump(DATA / '本机状态.json', info)
            print(json.dumps(info, ensure_ascii=False, indent=2))
        elif args.command == 'sync':
            sync(args.account)
        elif args.command == 'jobs':
            if args.days <= 0:
                raise ValueError('days 必须大于 0')
            if args.account not in [a['account'] for a in accounts()]:
                raise ValueError('账号不存在')
            jobs(args.account, args.days)
    except (ValueError, RuntimeError, sqlite3.DatabaseError) as error:
        parser.exit(1, str(error) + '\n')


if __name__ == '__main__':
    main()
