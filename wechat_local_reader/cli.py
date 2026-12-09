import argparse
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import Config, private_dir
from .store import accounts, query, sync, write_json, build_index


def timestamp(value, zone):
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(zone))
    return int(parsed.timestamp())


def demo(config):
    account = "wxid_demo"
    folder = config.account_dir(account)
    if folder.exists():
        raise ValueError("Demo account already exists; choose another empty --data-dir")
    private_dir(config.data)
    private_dir(folder)
    run_id = uuid.uuid4().hex
    run = private_dir(private_dir(folder / "runs") / run_id)
    decoded = private_dir(run / "decoded")
    import hashlib
    friend = "wxid_friend"
    table = "Msg_" + hashlib.md5(friend.encode()).hexdigest()
    with sqlite3.connect(decoded / "message_demo.db") as con:
        con.execute("CREATE TABLE Name2Id (user_name TEXT)")
        con.executemany("INSERT INTO Name2Id VALUES (?)", [(account,), (friend,)])
        con.execute(f"CREATE TABLE {table} (local_type INT, create_time INT, message_content TEXT, real_sender_id INT)")
        con.executemany(f"INSERT INTO {table} VALUES (?,?,?,?)", [
            (1, 1761955200, "Synthetic message: the library opens at ten.", 2),
            (1, 1761955260, "Synthetic reply: thank you.", 1),
            (1, 1761955320, "Synthetic message: bring your library card.", 2)])
    stats = build_index(decoded, run / "messages.sqlite", self_id=account)
    for path in decoded.iterdir():
        path.chmod(0o600)
    report = {"run_id": run_id, "synthetic": True, **stats}
    write_json(folder / "current.json", report)
    return {"account": account, **report}


def parser():
    result = argparse.ArgumentParser(description="Local read-only WeChat history; private output stays outside this repository.")
    defaults = Config.environment()
    result.add_argument("--data-dir", default=str(defaults.data))
    result.add_argument("--source-dir", default=str(defaults.source))
    sub = result.add_subparsers(dest="command", required=True)
    sub.add_parser("inspect", help="List local account folders without reading messages")
    sub.add_parser("demo", help="Create three fictional messages in an unused private data directory")
    p = sub.add_parser("sync", help="Copy, authenticate and index one explicitly selected local account")
    p.add_argument("--account", required=True)
    p.add_argument("--keys", help="Path to a local salt-to-key JSON file; never echoed")
    p.add_argument("--self-id", help="Own username if the storage-folder naming convention differs")
    for command in ("chats", "messages", "search"):
        p = sub.add_parser(command)
        p.add_argument("--account", required=True)
        p.add_argument("--limit", type=int, default=100)
        p.add_argument("--offset", type=int, default=0)
        p.add_argument("--snapshot", help="Snapshot ID from a prior page, for consistent pagination")
        if command == "chats":
            p.add_argument("--query")
        else:
            p.add_argument("--chat", required=command == "messages")
            p.add_argument("--since", help="ISO date/time, inclusive")
            p.add_argument("--until", help="ISO date/time, exclusive")
            p.add_argument("--timezone", default="Asia/Shanghai")
            p.add_argument("--sender", choices=("all", "self", "other"), default="all")
        if command == "search":
            p.add_argument("--query", required=True)
    p = sub.add_parser("mcp", help="Serve read-only tools over stdio for one account")
    p.add_argument("--account", required=True)
    return result


def main():
    os.umask(0o077)
    p = parser()
    args = p.parse_args()
    try:
        config = Config(args.source_dir, args.data_dir)
        if args.command == "mcp":
            from .mcp_server import serve
            serve(config, args.account)
            return
        if args.command == "inspect":
            result = {"accounts": accounts(config)}
        elif args.command == "demo":
            result = demo(config)
        elif args.command == "sync":
            result = sync(config, args.account, keys=args.keys, self_id=args.self_id)
        elif args.command == "chats":
            result = query(config, args.account, chats=True, text=args.query,
                           limit=args.limit, offset=args.offset, snapshot=args.snapshot)
        else:
            result = query(config, args.account, chat=args.chat,
                           text=getattr(args, "query", None), sender=args.sender,
                           since=timestamp(args.since, args.timezone), until=timestamp(args.until, args.timezone),
                           limit=args.limit, offset=args.offset, snapshot=args.snapshot)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, sqlite3.Error, KeyError) as exc:
        # Never include key material or full raw XML in diagnostics.
        p.exit(1, f"{type(exc).__name__}: {exc}\n")


if __name__ == "__main__":
    main()
