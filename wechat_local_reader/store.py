"""Versioned private snapshots and bounded, read-only query APIs."""
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

from . import core
from .config import private_dir, within


def write_json(path, value):
    private_dir(path.parent)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as out:
        tmp = Path(out.name)
        json.dump(value, out, ensure_ascii=False, indent=2)
    try:
        tmp.chmod(0o600)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def accounts(config):
    results = []
    for folder in sorted(config.source.glob("*/db_storage")):
        if folder.is_dir() and folder.resolve().parent.parent == config.source:
            results.append({"account": folder.parent.name,
                            "database_count": len(list(folder.rglob("*.db")))})
    return results


def _mapping(con):
    result = {}
    if "Name2Id" in core.table_names(con):
        for row in con.execute('SELECT rowid AS _rid, * FROM "Name2Id"'):
            d = dict(row)
            user = core.text(d.get("user_name", d.get("username")))
            if user:
                result[int(d["_rid"])] = user
    return result


def build_index(decoded, target, *, self_id):
    """Build from this run only. Never read stale databases from an earlier run."""
    names = {}
    for path in sorted(decoded.glob("*.db")):
        with closing(core.connect(path)) as con:
            for table in core.table_names(con):
                if table.lower() not in ("contact", "sessiontable", "name2id"):
                    continue
                for row in con.execute("SELECT * FROM " + core.quote(table)):
                    d = dict(row)
                    user = core.text(d.get("username", d.get("user_name")))
                    if user:
                        names[user] = (core.text(d.get("remark")) or
                                       core.text(d.get("nick_name", d.get("nickname"))) or
                                       names.get(user) or user)
    hashes = {hashlib.md5(user.encode()).hexdigest(): user for user in names}
    with closing(sqlite3.connect(target)) as out:
        out.execute("CREATE TABLE messages (source TEXT, table_name TEXT, row_id INTEGER, "
                    "chat_id TEXT, chat_name TEXT, ts INTEGER, type INTEGER, sender_id TEXT, "
                    "sender_name TEXT, is_self INTEGER, content TEXT, "
                    "PRIMARY KEY(source,table_name,row_id))")
        with out:
            for path in sorted(decoded.glob("message_*.db")):
                if path.stem in ("message_message_fts", "message_message_resource"):
                    continue
                with closing(core.connect(path)) as con:
                    sender_map = _mapping(con)
                    for table in core.table_names(con):
                        if not re.fullmatch(r"Msg_[0-9a-fA-F]{32}", table):
                            continue
                        chat = hashes.get(table[4:], "unknown:" + table[4:])
                        for row in con.execute("SELECT rowid AS _rid, * FROM " + core.quote(table)):
                            d = dict(row)
                            body = core.text(d.get("message_content"))
                            kind = int(d.get("local_type") or 0) & 0xffffffff
                            sender = sender_map.get(int(d.get("real_sender_id") or 0), "")
                            prefix = re.match(r"^([^:\n]{1,128}):\n", body)
                            if chat.endswith("@chatroom") and prefix:
                                sender, body = prefix[1], body[prefix.end():]
                            if kind == 49:
                                try:
                                    root = ElementTree.fromstring(body)
                                    body = "\n".join(v for v in (
                                        root.findtext(".//appmsg/title"),
                                        root.findtext(".//appmsg/des"),
                                        root.findtext(".//appmsg/url")) if v)
                                except ElementTree.ParseError:
                                    body = "[attachment: malformed metadata; inspect locally]"
                            elif kind in (3, 34, 43, 47):
                                body = {3: "[image: not decoded]", 34: "[audio: not transcribed]",
                                        43: "[video]", 47: "[sticker]"}[kind]
                            is_self = int(sender == self_id) if sender else None
                            out.execute("INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                                path.name, table, d["_rid"], chat, names.get(chat, chat),
                                int(d.get("create_time") or 0), kind, sender,
                                names.get(sender, sender), is_self, body))
            out.execute("CREATE INDEX messages_chat_time ON messages(chat_id,ts)")
            out.execute("CREATE INDEX messages_time ON messages(ts)")
        if out.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("Index integrity check failed")
        row = out.execute("SELECT COUNT(*),COUNT(DISTINCT chat_id),MIN(ts),MAX(ts) FROM messages").fetchone()
    target.chmod(0o600)
    return dict(zip(("messages", "chats", "first_timestamp", "last_timestamp"), row))


def sync(config, account, *, keys=None, self_id=None):
    folder = config.account_dir(account)
    source = config.account_dir(account, original=True) / "db_storage"
    if not source.is_dir():
        raise ValueError("Account has no local db_storage directory")
    if not within(source.resolve(), config.account_dir(account, original=True)):
        raise ValueError("Source db_storage escapes its account directory")
    keyfile = Path(keys).expanduser().resolve() if keys else folder / "all_keys.json"
    if not keyfile.is_file():
        raise ValueError("Missing local keys; see docs/SETUP.md for the opt-in initial capture")
    credentials = json.loads(keyfile.read_text())
    private_dir(config.data)
    private_dir(folder)
    runs = private_dir(folder / "runs")
    run_id = uuid.uuid4().hex
    run = private_dir(runs / run_id)
    snapshots, decoded = private_dir(run / "snapshots"), private_dir(run / "decoded")
    results, cache = [], {}
    for src in sorted(source.rglob("*.db")):
        relative = src.relative_to(source)
        if (len(relative.parts) != 2 or relative.parts[0] not in ("message", "contact", "session")
                or src.name.startswith(("media_", "message_fts", "contact_fts", "weclaw"))):
            continue
        if not within(src.resolve(), source.resolve()):
            raise ValueError("Source database escapes the account directory")
        if src.stat().st_size < core.PAGE:
            continue
        snap = core.snapshot(src, private_dir(snapshots / relative.parent))
        output = decoded / str(relative).replace("/", "_")
        frames = core.decrypt_database(snap, output, credentials, cache)
        results.append({"database": str(relative), "committed_wal_frames": frames})
    if not results:
        raise ValueError("No supported databases found; previous index remains active")
    # Account storage directories normally append a device suffix to the self ID.
    # Callers can supply --self-id for other layouts; unknown senders remain null.
    self_id = self_id or re.sub(r"_[0-9a-fA-F]{4}$", "", account)
    stats = build_index(decoded, run / "messages.sqlite", self_id=self_id)
    report = {"run_id": run_id, "synced_at": datetime.now(timezone.utc).isoformat(),
              "databases": results, **stats}
    write_json(run / "status.json", report)
    # Publish only after every database and the complete index have passed checks.
    write_json(folder / "current.json", report)
    return report


def index_path(config, account, run_id=None):
    folder = config.account_dir(account)
    manifest = folder / "current.json"
    if run_id is None:
        if manifest.is_symlink() or not manifest.is_file():
            raise ValueError("No valid completed snapshot; run sync or demo first")
        run_id = json.loads(manifest.read_text()).get("run_id", "")
    if not isinstance(run_id, str) or not re.fullmatch(r"[a-f0-9]{32}", run_id):
        raise ValueError("Invalid snapshot manifest")
    path = (folder / "runs" / run_id / "messages.sqlite").resolve()
    if not within(path, folder) or not path.is_file():
        raise ValueError("Snapshot index is missing or outside the account directory")
    return path


def bounded(value, maximum, *, minimum=0):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Expected an integer between {minimum} and {maximum}")
    return value


def query(config, account, *, chat=None, text=None, since=None, until=None,
          sender="all", limit=100, offset=0, chats=False, snapshot=None):
    limit, offset = bounded(limit, 500, minimum=1), bounded(offset, 10000000)
    if sender not in ("all", "self", "other"):
        raise ValueError("sender must be all, self or other")
    clauses, params = [], []
    if chat is not None:
        clauses.append("chat_id=?")
        params.append(chat)
    if text is not None:
        if not isinstance(text, str) or not 1 <= len(text) <= 1000:
            raise ValueError("Search text must contain 1 to 1000 characters")
        clauses.append("instr(" + ("chat_name" if chats else "content") + ",?)>0")
        params.append(text)
    for value, expression in ((since, "ts>=?"), (until, "ts<?")):
        if value is not None:
            bounded(value, 253402300799)
            clauses.append(expression)
            params.append(value)
    if since is not None and until is not None and since >= until:
        raise ValueError("since must be earlier than until; until is exclusive")
    if sender != "all":
        clauses.append("is_self=?")
        params.append(1 if sender == "self" else 0)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    sql = ("SELECT chat_id,chat_name,COUNT(*) AS messages,MAX(ts) AS last_timestamp "
           "FROM messages" + where + " GROUP BY chat_id,chat_name ORDER BY last_timestamp DESC,chat_id"
           if chats else "SELECT * FROM messages" + where + " ORDER BY ts,source,table_name,row_id")
    path = index_path(config, account, snapshot)
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as con:
        con.row_factory = sqlite3.Row
        records = [dict(r) for r in con.execute(sql + " LIMIT ? OFFSET ?", params + [limit + 1, offset])]
    more = len(records) > limit
    return {"items": records[:limit], "next_offset": offset + limit if more else None,
            "limit": limit, "offset": offset, "snapshot": path.parent.name}
