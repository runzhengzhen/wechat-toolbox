"""Build an offline, evidence-linked editorial workspace from explicit exports.

Standard library only. No database access, network calls, sending or publishing.
Run from the repository: python tools/editorial_workspace.py --help
"""
import argparse
import csv
import hashlib
import html
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

TZ = timezone(timedelta(hours=8))
KEYWORDS = ["约稿", "改稿", "修改", "截止", "交稿", "配图", "照片", "授权", "字数"]
CATEGORIES = {
    "时间待确认": ["截止", "交稿", "之前", "周五", "明天"],
    "修改待确认": ["修改", "改稿", "删去", "补充", "改成"],
    "素材待核对": ["配图", "照片", "图片", "附件", "授权", "来源"],
    "约稿待确认": ["约稿", "选题", "字数", "稿费", "投稿"],
}


def text(value):
    return "" if value is None else str(value)


def instant(value):
    """Naive ISO dates use +08:00; end bounds remain exclusive."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, TZ)
    parsed = datetime.fromisoformat(text(value).replace("Z", "+00:00"))
    return parsed.replace(tzinfo=TZ) if parsed.tzinfo is None else parsed.astimezone(TZ)


def xml_root(raw):
    if len(raw) > 1024 * 1024 or "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
        raise ValueError("XML too large or contains a forbidden declaration")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("Malformed XML") from exc


def embedded(raw, gaps):
    """Keep quoted/forwarded authors separate from the outer sender."""
    root = xml_root(raw)
    app = root.find(".//appmsg")
    if app is None:
        gaps.append("XML has no appmsg; no rich-message content recovered")
        return "[未恢复的富文本消息]", []
    body = "\n".join(filter(None, (app.findtext("title"), app.findtext("des"), app.findtext("url"))))
    children = []
    quote = app.find("refermsg")
    if quote is not None:
        children.append({"kind": "quote", "speaker": quote.findtext("displayname") or "未知作者",
                         "time": quote.findtext("createtime"),
                         "body": quote.findtext("content") or "[引用内容缺失]"})
    for record in app.findall(".//recorditem"):
        try:
            inner = xml_root(record.text or "")
        except ValueError as exc:
            gaps.append(f"Forwarded content unavailable: {exc}")
            continue
        items = inner.findall(".//dataitem")
        if not items:
            gaps.append("Forwarded record contains no supported dataitem")
        for item in items:
            children.append({"kind": "forward", "speaker": item.findtext("sourcename") or "未知作者",
                             "time": item.findtext("sourcetime"),
                             "body": item.findtext("datadesc") or item.findtext("datatitle") or "[非文字转发项]"})
    if app.findtext("type") == "19" and not children:
        gaps.append("Forwarded message has no recoverable embedded items")
    return body or "[富文本消息]", children


def normalize(row, evidence_id, file_id, index, default_chat):
    if not isinstance(row, dict):
        raise ValueError(f"{file_id} record {index}: expected an object")
    chat = text(row.get("chat_id") or default_chat)
    if not chat:
        raise ValueError(f"{file_id} record {index}: missing chat_id; supply --default-chat for a single-chat export")
    kind = row.get("type", row.get("local_type", 1))
    try:
        kind = int(kind) & 0xffffffff
    except (TypeError, ValueError):
        kind = 0
    gaps = []
    original_time = row.get("ts", row.get("time"))
    try:
        stamp = instant(original_time)
    except (ValueError, TypeError, OverflowError, OSError):
        stamp = None
    if stamp is None:
        gaps.append("Unknown timestamp; cannot establish chronology")
    raw = text(row.get("raw", row.get("message_content", row.get("content", row.get("text", "")))))
    children = []
    if "body" in row:
        body = text(row["body"])
        for child in row.get("children") or []:
            children.append({"kind": "forward", "speaker": text(child.get("speaker")) or "未知作者",
                             "time": child.get("time"), "body": text(child.get("body"))})
        gaps.append("Previously normalized input; rich-message recovery limited to supplied fields")
    elif kind == 49 and raw.lstrip().startswith("<"):
        try:
            body, children = embedded(raw, gaps)
        except ValueError as exc:
            body = "[无法解析的富文本消息]"
            gaps.append(str(exc))
    else:
        body = raw
        if kind == 49:
            gaps.append("Flattened type-49 message: original XML, quotes and forwards may be missing")
    if kind in (3, 34, 43, 47, 62):
        gaps.append("Media content not read or transcribed by this tool")
        body = f"[媒体消息 type={kind}；内容待人工核对]"
    source_ref = {
        "file_id": file_id, "record_index": index,
        "source": row.get("source", row.get("file")),
        "table": row.get("table_name", row.get("table")),
        "row_id": row.get("row_id", row.get("rowid", row.get("_rid", row.get("id")))),
        "local_id": row.get("local_id"), "server_id": row.get("server_id"), "ref": row.get("ref"),
    }
    for number, child in enumerate(children, 1):
        child.update(id=f"{evidence_id}.{number}", parent_id=evidence_id,
                     attribution="引用/转发作者，不代表外层发送者本人陈述")
    return {"id": evidence_id, "chat_id": chat, "chat_name": text(row.get("chat_name")),
            "time": stamp.isoformat() if stamp else None, "original_time": original_time,
            "speaker": text(row.get("sender_name") or row.get("speaker") or row.get("sender")) or "未知发送者",
            "sender_id": row.get("sender_id"), "type": kind, "body": body,
            "source_ref": source_ref, "children": children, "gaps": gaps}


def read_inputs(paths, default_chat):
    records, sources = [], []
    for number, value in enumerate(paths, 1):
        path = Path(value).expanduser().resolve(strict=True)
        if path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError("Input exceeds 64 MiB; split the export")
        payload = path.read_bytes()
        data = json.loads(payload)
        file_id = f"F{number:03d}"
        rows = data.get("items", data.get("messages")) if isinstance(data, dict) else data
        if not isinstance(rows, list):
            raise ValueError(f"{file_id}: expected an array, items array or messages array")
        sources.append({"id": file_id, "path": str(path), "sha256": hashlib.sha256(payload).hexdigest(),
                        "records": len(rows), "snapshot": data.get("snapshot") if isinstance(data, dict) else None})
        for index, row in enumerate(rows):
            records.append(normalize(row, f"{file_id}-M{index + 1:06d}", file_id, index, default_chat))
    return records, sources


def select(records, keywords, chats=(), start=None, end=None, context=2):
    scoped, excluded_unknown = [], 0
    for record in records:
        if chats and record["chat_id"] not in chats:
            continue
        stamp = instant(record["time"])
        if (start or end) and stamp is None:
            excluded_unknown += 1
            continue
        if stamp is not None and ((start and stamp < start) or (end and stamp >= end)):
            continue
        scoped.append(record)
    # Unknown times come last, retaining input order. Context never crosses chats.
    scoped.sort(key=lambda r: (r["time"] is None, r["time"] or ""))
    groups = {}
    for record in scoped:
        groups.setdefault(record["chat_id"], []).append(record)
    selected_ids, hit_ids, candidates = set(), set(), []
    for group in groups.values():
        for position, record in enumerate(group):
            units = [record, *record["children"]]
            hits = [unit for unit in units if any(k.casefold() in unit["body"].casefold() for k in keywords)]
            if not hits:
                continue
            hit_ids.add(record["id"])
            selected_ids.update(r["id"] for r in group[max(0, position-context):position+context+1])
            for unit in hits:
                categories = [label for label, terms in CATEGORIES.items() if any(k in unit["body"] for k in terms)]
                candidates.append({"evidence_id": unit["id"], "categories": categories or ["相关记录待确认"],
                                   "status": "candidate", "speaker": unit["speaker"], "text": unit["body"]})
    selected = [dict(r, match=r["id"] in hit_ids) for r in scoped if r["id"] in selected_ids]
    return selected, candidates, {"input_records": len(records), "scoped_records": len(scoped),
                                  "selected_records": len(selected), "matched_records": len(hit_ids),
                                  "unknown_time_excluded": excluded_unknown}


def evidence_digest(selected):
    return hashlib.sha256(json.dumps(selected, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def read_review(path, selected):
    if path is None:
        return []
    review = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(review, dict) or review.get("evidence_digest") != evidence_digest(selected):
        raise ValueError("Review evidence digest differs; use the template from this exact evidence selection")
    decisions = review.get("decisions")
    if not isinstance(decisions, list):
        raise ValueError("Review must contain a decisions array")
    valid = {unit["id"] for r in selected for unit in [r, *r["children"]]}
    for decision in decisions:
        if not isinstance(decision, dict):
            raise ValueError("Each review decision must be an object")
        refs = decision.get("evidence_ids")
        if not isinstance(refs, list) or not refs or any(not isinstance(ref, str) or ref not in valid for ref in refs):
            raise ValueError("Review decision references missing or unselected evidence")
        if decision.get("status") not in ("confirmed", "conflict", "rejected", "pending"):
            raise ValueError("Review decision status must be confirmed/conflict/rejected/pending")
        if not isinstance(decision.get("description"), str) or not decision["description"].strip():
            raise ValueError("Review decision requires a description")
    return decisions


def assets(paths):
    result = []
    for value in paths:
        path = Path(value).expanduser().resolve(strict=True)
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        result.append({"path": str(path), "bytes": path.stat().st_size, "sha256": digest.hexdigest(),
                       "status": "provided_unverified", "note": "仅确认文件存在；人物、版本、授权和用途待人工核对"})
    return result


def output_path(value, source_roots=()):
    path = Path(value).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    roots = [repo, Path.home()/"Library/Containers/com.tencent.xinWeChat",
             Path.home()/"Library/Containers/com.tencent.WeChat", *map(Path, source_roots)]
    if os.environ.get("WLR_SOURCE_DIR"):
        roots.append(Path(os.environ["WLR_SOURCE_DIR"]))
    for root in roots:
        root = root.expanduser().resolve()
        if path == root or root in path.parents or path in root.parents:
            raise ValueError("Output must be separate from the repository and original WeChat data")
    if any((parent/".git").exists() for parent in (path, *path.parents)):
        raise ValueError("Output must be outside all Git working trees")
    if path.exists():
        raise ValueError("Output directory must not exist; choose a new run directory")
    return path


def reading_page(bundle):
    esc = lambda value: html.escape(text(value), quote=True)
    candidate_rows = "".join(
        f'<tr><td><a href="#{esc(c["evidence_id"])}">{esc(c["evidence_id"])}</a></td>'
        f'<td>{esc(" / ".join(c["categories"]))}</td><td>{esc(c["speaker"])}</td>'
        f'<td><pre>{esc(c["text"])}</pre></td></tr>' for c in bundle.get("candidates", []))
    decision_rows = "".join(
        f'<li><b>{esc(d["status"])}</b> · {esc(d["description"])} '
        f'（{esc(", ".join(d["evidence_ids"]))}）</li>' for d in bundle.get("decisions", []))
    asset_rows = "".join(
        f'<li>{esc(a["path"])} · {esc(a["status"])}<br>{esc(a["note"])}</li>'
        for a in bundle.get("assets", []))
    overview = (f'<p>本次统计：{esc(json.dumps(bundle.get("counts", {}), ensure_ascii=False))}</p>'
                f'<p>全部输入中有 {len(bundle.get("coverage_gaps", []))} 条记录存在覆盖或解析提示，详见 evidence.json。</p>'
                '<h2>需求候选（均待核对）</h2><table><tr><th>证据</th><th>类别</th><th>作者</th><th>内容</th></tr>'
                f'{candidate_rows}</table><h2>人工决定</h2><ul>{decision_rows or "<li>尚未填写</li>"}</ul>'
                f'<h2>显式选择的素材</h2><ul>{asset_rows or "<li>未提供素材</li>"}</ul><h2>消息与上下文</h2>')
    sections = []
    for record in bundle["evidence"]:
        parts = [f'<article id="{esc(record["id"])}"><h2>{esc(record["id"])} · {esc(record["chat_id"])}</h2>',
                 f'<p>{esc(record["time"] or "时间未知")} · {esc(record["speaker"])} · {"命中" if record["match"] else "上下文"}</p>',
                 f'<pre>{esc(record["body"])}</pre>']
        for child in record["children"]:
            parts.append(f'<blockquote id="{esc(child["id"])}"><b>{esc(child["id"])} · {esc(child["kind"])} · {esc(child["speaker"])}</b>'
                         f'<p>{esc(child.get("time"))} · {esc(child["attribution"])}</p><pre>{esc(child["body"])}</pre></blockquote>')
        parts.append(f'<p class="gap">{esc("；".join(record["gaps"]))}</p></article>')
        parts.insert(-1, '<details><summary>来源定位</summary><pre>'
                     + esc(json.dumps(record["source_ref"], ensure_ascii=False, indent=2)) + '</pre></details>')
        sections.append("\n".join(parts))
    return ('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            '<title>改稿／约稿证据阅读页</title><style>body{max-width:960px;margin:40px auto;padding:0 20px;'
            'font:16px/1.7 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}'
            'article{border-top:1px solid #ccc;padding:16px 0}blockquote{border-left:4px solid #aca;padding-left:16px}'
            '.gap{color:#854}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ddd;padding:8px;text-align:left}'
            '</style><h1>改稿／约稿证据阅读页</h1>'
            '<p>仅覆盖本次输入与筛选范围。关键词结果是候选证据；不自动判断最终要求、截止日期或任务完成。</p>'
            + overview + "\n".join(sections) + '</html>')


def csv_safe(value):
    value = text(value)
    # Spreadsheet programs may execute formulas even in quoted CSV fields.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")) else value


def write_bundle(destination, bundle):
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    destination.mkdir(mode=0o700)
    for name, data in (("evidence.json", bundle), ("review-template.json", {
        "evidence_digest": evidence_digest(bundle["evidence"]), "decisions": []})):
        with (destination/name).open("x", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
    with (destination/"reading.html").open("x", encoding="utf-8") as handle:
        handle.write(reading_page(bundle))
    with (destination/"candidates.csv").open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["evidence_id", "categories", "status", "speaker", "text"])
        for row in bundle["candidates"]:
            writer.writerow([csv_safe(row[k] if k != "categories" else " / ".join(row[k]))
                             for k in ("evidence_id", "categories", "status", "speaker", "text")])
    outputs = [{"file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
               for p in sorted(destination.iterdir())]
    with (destination/"manifest.json").open("x", encoding="utf-8") as handle:
        json.dump({"schema_version": 1, "sources": bundle["sources"], "outputs": outputs}, handle, ensure_ascii=False, indent=2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", help="Explicit JSON exports (never modified)")
    parser.add_argument("--output", required=True, help="New private run directory outside Git")
    parser.add_argument("--keyword", action="append", help="Repeat to replace the default Chinese keywords")
    parser.add_argument("--chat", action="append", default=[], help="Limit to these chat IDs")
    parser.add_argument("--default-chat", help="Chat ID for exports lacking chat_id; only for single-chat inputs")
    parser.add_argument("--start", help="Inclusive ISO timestamp, naive times use +08:00")
    parser.add_argument("--end", help="Exclusive ISO timestamp, naive times use +08:00")
    parser.add_argument("--context", type=int, default=2, help="Messages on each side, within the same chat and time window")
    parser.add_argument("--asset", action="append", default=[], help="Explicit local asset to hash, never copy or upload")
    parser.add_argument("--review", help="Human decisions JSON from a prior run using the same inputs")
    parser.add_argument("--source-root", action="append", default=[], help="Additional original-data roots where output is forbidden")
    args = parser.parse_args(argv)
    try:
        if args.context < 0:
            raise ValueError("Context must be nonnegative")
        keywords = args.keyword if args.keyword is not None else KEYWORDS
        if any(not k.strip() for k in keywords):
            raise ValueError("Keywords must not be blank")
        start, end = instant(args.start), instant(args.end)
        if start and end and start >= end:
            raise ValueError("Start must precede end")
        destination = output_path(args.output, args.source_root)
        records, sources = read_inputs(args.inputs, args.default_chat)
        selected, candidates, counts = select(records, keywords, args.chat, start, end, args.context)
        bundle = {"schema_version": 1, "created_at": datetime.now(TZ).isoformat(),
                  "scope": {"keywords": keywords, "chats": args.chat, "default_chat": args.default_chat,
                            "start": start.isoformat() if start else None, "end_exclusive": end.isoformat() if end else None,
                            "context": args.context}, "counts": counts, "sources": sources,
                  "evidence": selected, "candidates": candidates, "decisions": read_review(args.review, selected),
                  "coverage_gaps": [{"id": r["id"], "source_ref": r["source_ref"], "gaps": r["gaps"]}
                                    for r in records if r["gaps"]],
                  "assets": assets(args.asset),
                  "limitations": ["Only supplied exports are covered; no match is not proof that a conversation never occurred.",
                                  "No deduplication: identical text or overlapping exports may refer to different records.",
                                  "Keywords are hints, not confirmed requirements, deadlines or completion status.",
                                  "Media, missing XML, original thread context and unavailable history require manual review."]}
        old_umask = os.umask(0o077)
        try:
            write_bundle(destination, bundle)
        finally:
            os.umask(old_umask)
    except (ValueError, OSError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
