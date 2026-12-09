"""Extract shared web links, preserving outer/forward author and source evidence."""
import argparse
import html
import json
import os
from pathlib import Path
import re
from urllib.parse import urlsplit

if __package__:
    from .editorial_workspace import output_path, read_inputs
else:
    from editorial_workspace import output_path, read_inputs

LINK = re.compile(r'https?://[^\s<>"\x27]+', re.I)


def extract(records):
    found = {}
    for row in records:
        for unit in [row, *row["children"]]:
            for match in LINK.finditer(unit["body"]):
                url = html.unescape(match.group()).rstrip("。，；！？、）】.,;!?)]")
                try:
                    parsed = urlsplit(url)
                    if parsed.username or parsed.password or not parsed.hostname:continue
                except ValueError:continue
                if url not in found:
                    found[url] = {"url": url, "host": parsed.hostname, "is_wechat_article": parsed.hostname == "mp.weixin.qq.com",
                                  "occurrences": []}
                ref = {"evidence_id": unit["id"], "chat_id": row["chat_id"], "time": row["time"],
                       "speaker": unit["speaker"], "kind": unit.get("kind", "outer"), "source_ref": row["source_ref"]}
                if ref not in found[url]["occurrences"]:found[url]["occurrences"].append(ref)
    return list(found.values())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="+");p.add_argument("--output", required=True);p.add_argument("--default-chat")
    args = p.parse_args()
    records, sources = read_inputs(args.inputs, args.default_chat)
    dest = output_path(args.output, [Path(s["path"]).parent for s in sources])
    os.umask(0o077);dest.mkdir(parents=True, mode=0o700)
    rows = extract(records)
    (dest/"links.json").write_text(json.dumps({"links": rows, "sources": sources,
        "note": "Exact URL deduplication only. No network requests; tokens and query strings remain private."}, ensure_ascii=False, indent=2))
    print(f"Extracted {len(rows)} exact URLs; no links were opened")


if __name__ == "__main__":main()
