"""Export an explicit chat from completed decrypted SQLite snapshots, preserving XML."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from contextlib import closing

from wechat_local_reader.core import connect, quote, table_names, text
if __package__:
    from .editorial_workspace import instant, output_path, TZ
else:
    from editorial_workspace import instant, output_path, TZ
from datetime import datetime


def verified_snapshot(value):
    path = Path(value).expanduser().resolve(strict=True)
    with path.open("rb") as handle:
        header = handle.read(16)
    if not path.is_file() or header != b"SQLite format 3\0":
        raise ValueError("Expected a completed decrypted SQLite snapshot")
    for suffix in ('-wal', '-journal'):
        sidecar = Path(str(path)+suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise ValueError("Snapshot has a WAL/journal; finish snapshotting first, without modifying the original")
    return path


def file_digest(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024*1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def collect(paths, chat, start=None, end=None):
    table = 'Msg_' + hashlib.md5(chat.encode()).hexdigest()
    result, sources = [], []
    for file_number, value in enumerate(paths, 1):
        path = verified_snapshot(value)
        digest = file_digest(path)
        count = 0
        with closing(connect(path)) as connection:
            tables = table_names(connection)
            if table not in tables:
                sources.append({'file_id': f'F{file_number:03d}', 'path': str(path), 'sha256': digest, 'chat_table_present': False})
                continue
            columns = {text(r[1]) for r in connection.execute('PRAGMA table_info('+quote(table)+')')}
            if not {'local_type', 'create_time', 'message_content'}.issubset(columns):
                raise ValueError('Unsupported message table schema')
            names = {r[0]: text(r[1]) for r in connection.execute('SELECT rowid,user_name FROM Name2Id')} if 'Name2Id' in tables else {}
            terms, args = [], []
            if start:terms.append('create_time>=?');args.append(start.timestamp())
            if end:terms.append('create_time<?');args.append(end.timestamp())
            sql = 'SELECT rowid AS export_row_id,* FROM '+quote(table)
            if terms:sql += ' WHERE '+' AND '.join(terms)
            sql += ' ORDER BY create_time,export_row_id'
            for row in connection.execute(sql, args):
                row = dict(row);rid = row['export_row_id'];count += 1
                sender = names.get(row.get('real_sender_id'))
                try:stamp = datetime.fromtimestamp(row['create_time'], TZ).isoformat()
                except (ValueError,TypeError,OverflowError,OSError):stamp = None
                result.append({'chat_id': chat, 'time': stamp, 'ts': row['create_time'],
                    'type': int(row['local_type']) & 0xffffffff, 'raw': text(row['message_content']),
                    'sender_id': sender, 'sender_name': sender or '未知发送者',
                    'ref': f'F{file_number:03d}-R{rid}', 'source': str(path), 'table_name': table,
                    'row_id': rid, 'local_id': row.get('local_id'), 'server_id': row.get('server_id')})
        if file_digest(path) != digest:
            raise ValueError('Snapshot changed during export; use a completed static snapshot')
        sources.append({'file_id': f'F{file_number:03d}', 'path': str(path), 'sha256': digest, 'chat_table_present': True, 'records': count})
    result.sort(key=lambda row: (row['time'] is None, row['time'] or '', row['ref']))
    return {'items': result, 'sources': sources, 'count': len(result), 'method':
        'No content deduplication. All selected snapshot rows retained with file/table/row provenance. Sender IDs are not contact nicknames. Raw XML is untrusted private data.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshots', nargs='+');p.add_argument('--chat', required=True)
    p.add_argument('--start');p.add_argument('--end');p.add_argument('--output', required=True)
    args = p.parse_args()
    start, end = instant(args.start), instant(args.end)
    if start and end and start >= end:p.error('Start must precede exclusive end')
    paths = [verified_snapshot(v) for v in args.snapshots]
    destination = output_path(args.output, [path.parent for path in paths])
    bundle = collect(paths, args.chat, start, end)
    os.umask(0o077);destination.mkdir(parents=True, mode=0o700)
    (destination/'messages.json').write_text(json.dumps(bundle, ensure_ascii=False, indent=2))
    print(f"Exported {bundle['count']} rows with original XML; output is private")


if __name__ == '__main__':main()
