"""Authenticated local snapshots; derived from the MIT-licensed upstream workflow.

See THIRD_PARTY_NOTICES.md. This module never writes to the source container.
"""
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
from contextlib import closing
from pathlib import Path
from xml.etree import ElementTree

PAGE = 4096
MAGIC = b"SQLite format 3\0"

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
    def inventory():
        wal = Path(str(src) + '-wal')
        if src.is_symlink() or wal.is_symlink():
            raise ValueError("Source database and WAL must not be symbolic links")
        return [src] + ([wal] if wal.exists() else [])

    def signatures(files):
        return [(p.stat().st_ino, p.stat().st_size, p.stat().st_mtime_ns) for p in files]

    for attempt in range(3):
        files = inventory()
        before = signatures(files)
        for p in files:
            # Replace cloud-evicted derived copies without hydrating them first.
            with tempfile.NamedTemporaryFile(dir=folder, prefix=p.name + '.', delete=False) as tmp:
                temporary = Path(tmp.name)
            try:
                shutil.copyfile(p, temporary)
                temporary.replace(folder / p.name)
            finally:
                temporary.unlink(missing_ok=True)
        after_files = inventory()
        try:
            after = signatures(after_files)
        except FileNotFoundError:
            continue
        if files == after_files and before == after:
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
    with closing(sqlite3.connect(output.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)) as con:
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
    con = sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)
    con.row_factory = sqlite3.Row
    con.text_factory = bytes
    return con


def table_names(con):
    return [text(r[0]) for r in con.execute("select name from sqlite_master where type='table'")]


def quote(name):
    return '"' + name.replace('"', '""') + '"'
