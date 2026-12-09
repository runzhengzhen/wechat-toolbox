"""Archive explicitly supplied public-account HTML with a safe offline reading copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path

ALLOWED_HOSTS = {"mp.weixin.qq.com", "mmbiz.qpic.cn", "mmbiz.qlogo.cn", "res.wx.qq.com"}
MAX_BYTES = 24 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def checked_url(url):
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError("Only explicit HTTPS WeChat article/CDN URLs are supported")
    return url


def fetch(url):
    """No cookies, credentials or third-party download proxy; validate every redirect."""
    opener = build_opener(NoRedirect())
    for _ in range(6):
        checked_url(url)
        try:
            response = opener.open(Request(url, headers={"User-Agent": "wechat-toolbox-local-archive/0.3"}), timeout=30)
        except HTTPError as exc:
            if exc.code in (301, 302, 303, 307, 308) and exc.headers.get("Location"):
                url = urljoin(url, exc.headers["Location"])
                continue
            raise
        with response:
            body = response.read(MAX_BYTES+1)
            if len(body) > MAX_BYTES:
                raise ValueError("Resource exceeds 24 MiB")
            return body, response.headers.get("Content-Type", ""), url
    raise ValueError("Too many redirects")


def offline_html(raw, asset_writer=None, base_url="https://mp.weixin.qq.com/"):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(raw, "html.parser")
    article = soup.find(id="js_content")
    if article is None or len(article.get_text(strip=True)) < 10:
        raise ValueError("No usable js_content article; login/challenge/error pages are not successful archives")
    title = soup.find(id="activity-name") or soup.find("h1") or soup.find("title")
    title_text = title.get_text(" ", strip=True) if title else "公众号文章"
    body = BeautifulSoup(str(article), "html.parser")
    assets = []
    allowed_tags = {"section", "article", "div", "p", "span", "h1", "h2", "h3", "h4", "h5", "h6",
                    "strong", "b", "em", "i", "u", "s", "blockquote", "ul", "ol", "li", "br", "hr",
                    "table", "thead", "tbody", "tr", "th", "td", "pre", "code", "a", "img", "figure", "figcaption"}
    for tag in list(body.find_all(True)):
        if tag.name is None:
            continue
        if tag.name in {"script", "style", "iframe", "object", "embed", "form", "input", "button", "video", "audio", "svg", "math", "link", "meta", "base"}:
            tag.decompose()
            continue
        if tag.name not in allowed_tags:
            tag.unwrap()
            continue
        old = dict(tag.attrs)
        tag.attrs.clear()
        if tag.name == "a":
            href = urljoin(base_url, old.get("href", ""))
            if urlsplit(href).scheme in {"https", "http"}:
                tag["href"] = href
                tag["rel"] = "noreferrer noopener"
        elif tag.name == "img":
            url = urljoin(base_url, old.get("data-src") or old.get("src") or "")
            entry = {"url": url, "status": "not_downloaded"}
            if asset_writer:
                try:
                    name, digest = asset_writer(url)
                    tag["src"] = name
                    entry.update(status="saved", file=name, sha256=digest)
                except Exception as exc:
                    entry.update(status="failed", error=type(exc).__name__)
            tag["alt"] = str(old.get("alt") or "图片未下载或尚未核对")
            assets.append(entry)
    document = BeautifulSoup("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'></head><body></body></html>", "html.parser")
    csp = document.new_tag("meta")
    csp["http-equiv"] = "Content-Security-Policy"
    csp["content"] = "default-src 'none'; img-src 'self' data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    document.head.append(csp)
    t = document.new_tag("title");t.string = title_text;document.head.append(t)
    style = document.new_tag("style");style.string = "body{max-width:800px;margin:40px auto;padding:0 20px;font:18px/1.8 system-ui}img{max-width:100%;height:auto}pre{white-space:pre-wrap}table{border-collapse:collapse}td,th{border:1px solid #ddd;padding:6px}"
    document.head.append(style)
    h = document.new_tag("h1");h.string = title_text;document.body.append(h)
    for node in list(body.contents):document.body.append(node)
    return str(document), {"title": title_text, "text_characters": len(article.get_text()), "assets": assets,
                          "offline_layout": "sanitized_reading_copy; original HTML retained separately"}


def archive(raw, destination, source=None, download_images=False):
    destination.mkdir(parents=True, mode=0o700)
    (destination/"original.html").write_bytes(raw)
    cache = {}
    def save(url):
        if url in cache:return cache[url]
        data, content_type, _ = fetch(url)
        # Decode and re-encode images: do not save executable SVG/HTML as image assets.
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(data));im.load()
        name = "assets/" + hashlib.sha256(url.encode()).hexdigest()[:24] + ".png"
        target = destination/name;target.parent.mkdir(exist_ok=True, mode=0o700)
        im.save(target, format="PNG")
        cache[url] = (name, hashlib.sha256(target.read_bytes()).hexdigest())
        return cache[url]
    page, metadata = offline_html(raw, save if download_images else None, source or "https://mp.weixin.qq.com/")
    (destination/"offline.html").write_text(page)
    metadata.update(source=source, original_sha256=hashlib.sha256(raw).hexdigest(),
                    offline_sha256=hashlib.sha256(page.encode()).hexdigest())
    (destination/"manifest.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
    return metadata


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--html", help="Already saved original HTML")
    source.add_argument("--url", help="Explicit public mp.weixin.qq.com URL; no login support")
    p.add_argument("--output", required=True)
    p.add_argument("--download-images", action="store_true", help="Fetch approved WeChat CDN images explicitly")
    args = p.parse_args()
    if args.html:
        path = Path(args.html).expanduser().resolve(strict=True)
        if path.stat().st_size > MAX_BYTES:p.error("HTML exceeds 24 MiB")
        raw, roots = path.read_bytes(), [path.parent]
    else:
        if urlsplit(args.url).hostname != "mp.weixin.qq.com":p.error("Article URL must be on mp.weixin.qq.com")
        raw, _, _ = fetch(args.url);roots = []
    target = output_path(args.output, roots)
    os.umask(0o077)
    result = archive(raw, target, args.url, args.download_images)
    print(f"Archived article; {len(result['assets'])} image references recorded")
    return int(any(a["status"] == "failed" for a in result["assets"]))


if __name__ == "__main__":
    raise SystemExit(main())
