"""Build a local article evidence catalog from explicitly supplied HTML files."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path

MAX_BYTES = 24 * 1024 * 1024


def inspect_article(path, name, selector=None):
    from bs4 import BeautifulSoup
    if not name.strip():
        raise ValueError("An explicit nonempty name is required")
    path = Path(path).expanduser().resolve(strict=True)
    with path.open("rb") as handle:
        raw = handle.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("HTML exceeds 24 MiB")
    soup = BeautifulSoup(raw, "html.parser")
    title = soup.find(id="activity-name") or soup.find("h1") or soup.find("title")
    title = title.get_text(" ", strip=True) if title else path.name
    root = soup.select_one(selector) if selector else soup.find(id="js_content")
    scope = selector or "#js_content"
    if root is None:
        if selector:
            raise ValueError("Requested evidence selector was not found")
        root = soup.body or soup
        scope = "body_fallback; may include navigation and unrelated text"
    # Never execute embedded code or count names hidden in scripts as bylines.
    for tag in root.find_all(["script", "style", "noscript", "template"]):
        tag.decompose()
    text = " ".join(root.get_text(" ", strip=True).split())
    query = " ".join(name.split())
    compact = "".join(text.split())
    needle = "".join(query.split())
    matches = []
    offset = 0
    while (position := compact.find(needle, offset)) >= 0:
        matches.append({"compact_text_offset": position,
                        "excerpt": compact[max(0, position-80):position+len(needle)+100]})
        offset = position + len(needle)
    links = []
    # Links are extracted as evidence only; no network requests are made.
    for tag in soup.find_all("a", href=True):
        url = tag["href"]
        try:
            parsed = urlsplit(url)
            valid = (parsed.scheme == "https" and parsed.hostname == "mp.weixin.qq.com"
                     and not parsed.username and not parsed.password and parsed.port in (None, 443)
                     and (parsed.path.rstrip("/") == "/s" or parsed.path.startswith("/s/")))
        except ValueError:
            valid = False
        if valid and url not in links:
            links.append(url)
    return {"source": str(path), "source_sha256": hashlib.sha256(raw).hexdigest(),
            "title": title, "scope": scope, "query_name": name,
            "text_characters": len(text), "matches": matches,
            "original_link_candidates": links,
            "status": "text_match_needs_review" if matches else "no_text_match",
            "note": "A text match is not proof of authorship, account ownership or an original publication. Reprints remain reprints."}


def catalog_page(rows):
    esc = lambda value: html.escape(str(value), quote=True)
    cards = []
    for row in rows:
        snippets = "".join("<blockquote>"+esc(m["excerpt"])+"</blockquote>" for m in row.get("matches", []))
        links = "".join('<li><a rel="noreferrer noopener" href="'+esc(url)+'">'+esc(url)+'</a></li>'
                        for url in row.get("original_link_candidates", []))
        cards.append('<article><h2>'+esc(row.get("title", row["source"]))+'</h2><p>'+esc(row["status"])
                     +'</p><p>'+esc(row["source"])+'</p><p>'+esc(row.get("scope", ""))+'</p>'
                     +snippets+'<ul>'+links+'</ul><small>SHA-256 '+esc(row.get("source_sha256", ""))+'</small></article>')
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>公众号署名线索目录</title>
<style>body{max-width:900px;margin:40px auto;padding:0 20px;font:16px/1.8 system-ui}article{border-bottom:1px solid #ddd;padding:20px 0}p,small,a{overflow-wrap:anywhere}blockquote{white-space:pre-wrap}</style>
<h1>公众号署名线索目录</h1><p>仅检查显式选择的本地 HTML。姓名命中须人工核对上下文，不能自动认定作者；转载页面不是微信原版。使用浏览器查找可搜索本页。原始文件未修改，本页未嵌入原页面代码。</p>''' + "".join(cards) + "</html>"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+")
    parser.add_argument("--name", required=True)
    parser.add_argument("--selector", help="Optional exact CSS evidence container; missing container is a failure")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    if not args.name.strip():
        parser.error("Name must not be empty")
    paths = list(dict.fromkeys(Path(p).expanduser().resolve(strict=True) for p in args.inputs))
    destination = output_path(args.output, [p.parent for p in paths])
    rows = []
    for path in paths:
        try:
            rows.append(inspect_article(path, args.name, args.selector))
        except Exception as exc:
            rows.append({"source": str(path), "status": "failed", "error": type(exc).__name__})
    os.umask(0o077)
    destination.mkdir(parents=True, mode=0o700)
    (destination/"evidence.json").write_text(json.dumps({"items": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    (destination/"index.html").write_text(catalog_page(rows), encoding="utf-8")
    print(f"Indexed {len(rows)} explicit local HTML files; evidence catalog is private")
    return int(any(row["status"] == "failed" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
