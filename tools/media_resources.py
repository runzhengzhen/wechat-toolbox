"""Index image-resource hash candidates from an explicit decrypted resource snapshot."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import re

from wechat_local_reader.core import connect, table_names
if __package__:
    from .editorial_workspace import output_path
    from .export_raw import verified_snapshot, file_digest
else:
    from editorial_workspace import output_path
    from export_raw import verified_snapshot, file_digest


def collect(snapshot, chat):
    path = verified_snapshot(snapshot)
    initial_digest = file_digest(path)
    items = []
    with closing(connect(path)) as connection:
        if not {'ChatName2Id','MessageResourceInfo'}.issubset(table_names(connection)):
            raise ValueError('Unsupported resource schema; expected ChatName2Id and MessageResourceInfo')
        query = ('SELECT message_id,message_svr_id,message_local_id,message_local_type,message_create_time,packed_info '
                 'FROM MessageResourceInfo WHERE chat_id IN (SELECT rowid FROM ChatName2Id WHERE user_name=?) ORDER BY message_create_time,message_id')
        for row in connection.execute(query, (chat,)):
            packed = row['packed_info'] or b''
            if isinstance(packed, str):packed = packed.encode()
            hashes = list(dict.fromkeys(m.decode().lower() for m in re.findall(rb'(?<![a-fA-F0-9])[a-fA-F0-9]{32}(?![a-fA-F0-9])', packed)))
            items.append({'resource_row_id': row['message_id'], 'server_id': row['message_svr_id'],
                          'local_id': row['message_local_id'], 'type': row['message_local_type'],
                          'ts': row['message_create_time'], 'hash_candidates': hashes,
                          'status': 'candidates_unverified' if hashes else 'no_supported_hash',
                          'note': 'Byte-pattern candidates only; not proof of the correct image, filename, resolution or successful recovery'})
    if file_digest(path) != initial_digest:
        raise ValueError('Resource snapshot changed during reading; use a completed static snapshot')
    return {'chat_id': chat, 'source_sha256': initial_digest, 'items': items}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot');p.add_argument('--chat', required=True);p.add_argument('--output', required=True)
    args = p.parse_args();path = verified_snapshot(args.snapshot)
    dest = output_path(args.output, [path.parent]);result = collect(path, args.chat)
    os.umask(0o077);dest.mkdir(parents=True, mode=0o700)
    (dest/'resources.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"Indexed {len(result['items'])} resource rows; hashes are unverified candidates")


if __name__ == '__main__':main()
