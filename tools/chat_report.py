"""Create descriptive chat statistics and an offline searchable report from explicit exports."""
import argparse
from collections import Counter, defaultdict
from datetime import timedelta
import html
import json
import os
from pathlib import Path

if __package__:
    from .editorial_workspace import instant, output_path, read_inputs
else:
    from editorial_workspace import instant, output_path, read_inputs

SYSTEM_TYPES = {10000, 10002, 11000}


def summarize(records, gap_minutes=30, topics=None):
    if gap_minutes <= 0:
        raise ValueError("Session gap must be positive")
    dated = sorted((r for r in records if r["time"]), key=lambda r: instant(r["time"]))
    types, speakers, months, days, hours = Counter(), Counter(), Counter(), Counter(), Counter()
    members = defaultdict(lambda: {"messages": 0, "text_messages": 0, "active_dates": set()})
    last = {}
    sessions = []
    topic_counts = Counter()
    for row in records:
        types[str(row["type"])] += 1
        if row["type"] not in SYSTEM_TYPES:
            who = row["speaker"]
            speakers[who] += 1
            members[who]["messages"] += 1
            members[who]["text_messages"] += int(row["type"] == 1)
            if row["time"]:
                members[who]["active_dates"].add(instant(row["time"]).date().isoformat())
        # Count each record once per matching topic; do not count forwarded text as original speech.
        for topic, words in (topics or {}).items():
            if any(word.casefold() in row["body"].casefold() for word in words):
                topic_counts[topic] += 1
    for row in dated:
        stamp = instant(row["time"])
        months[stamp.strftime("%Y-%m")] += 1
        days[stamp.date().isoformat()] += 1
        hours[f"{stamp.hour:02d}"] += 1
        key = row["chat_id"]
        previous = last.get(key)
        if previous is None or stamp - previous[0] > timedelta(minutes=gap_minutes):
            segment = {"chat_id": key, "start": row["time"], "end": row["time"], "messages": 0,
                       "first_evidence_id": row["id"], "last_evidence_id": row["id"]}
            sessions.append(segment)
        else:
            segment = previous[1]
        segment.update(end=row["time"], messages=segment["messages"]+1, last_evidence_id=row["id"])
        last[key] = (stamp, segment)
    span = (instant(dated[-1]["time"]).date()-instant(dated[0]["time"]).date()).days+1 if dated else 0
    return {"records": len(records), "non_system_records": sum(speakers.values()),
            "unknown_time_records": len(records)-len(dated), "first": dated[0]["time"] if dated else None,
            "last": dated[-1]["time"] if dated else None, "calendar_span_days": span,
            "active_dates": len(days), "types": dict(sorted(types.items())), "speakers": dict(speakers),
            "members": {k: dict(v, active_dates=len(v["active_dates"])) for k, v in members.items()},
            "monthly": dict(sorted(months.items())), "daily": dict(sorted(days.items())),
            "hours": {f"{h:02d}": hours[f"{h:02d}"] for h in range(24)}, "session_gap_minutes": gap_minutes,
            "sessions": sessions, "topic_hits": dict(topic_counts),
            "method": ["Dates use UTC+08:00. Unknown timestamps are counted but excluded from chronology.",
                       "Totals include system/media records; speaker participation excludes system types 10000/10002/11000.",
                       "Sessions split separately per chat after a gap strictly greater than the configured threshold.",
                       "Topic keyword matches overlap and are retrieval hints, not topic shares or verified facts.",
                       "Counts are not measures of intimacy, personality, response speed or relationship quality."]}


def page(bundle, title):
    payload = json.dumps(bundle, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'none'; img-src 'none'; base-uri 'none'; form-action 'none'">
<title>''' + html.escape(title) + '''</title><style>
body{margin:32px auto;max-width:1100px;padding:0 20px;background:#f8f6fc;color:#302d40;font:16px/1.6 system-ui}
h1{font-size:32px}section{background:white;padding:20px;margin:18px 0;border-radius:16px}label{display:inline-block;margin:6px}
input,select,button{padding:9px;border:1px solid #cfc7dc;border-radius:8px;background:white;color:inherit}article{border-top:1px solid #ddd;padding:12px 0}
pre{font:inherit;white-space:pre-wrap;overflow-wrap:anywhere}small{color:#655a76}table{border-collapse:collapse;width:100%}td,th{padding:7px;text-align:left;border-bottom:1px solid #eee}
.bar{height:10px;background:#ac91ca;border-radius:6px;min-width:1px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:12px}
</style><h1>''' + html.escape(title) + '''</h1>
<p>本地导出记录的描述性统计与可检索原文。仅覆盖输入文件；未读取媒体内容，不推断关系质量。</p>
<section id="overview"></section><div class="grid"><section><h2>每月消息条数</h2><div id="monthly"></div></section><section><h2>非系统记录的发送者</h2><div id="speakers"></div></section><section><h2>北京时间小时分布</h2><div id="hours"></div></section></div>
<section><h2>原文与证据定位</h2><label>搜索 <input id="query" placeholder="正文、转发内容或证据编号"></label><label>会话 <select id="chat"></select></label><label>发送者 <select id="speaker"></select></label><label>类型 <select id="kind"></select></label><label>月份 <input type="month" id="month"></label>
<p><button id="prev">上一页</button> <span id="status"></span> <button id="next">下一页</button></p><div id="messages"></div></section><section><h2>范围与方法</h2><ul id="method"></ul></section>
<script id="data" type="application/json">''' + payload + '''</script><script>
'use strict'; const D=JSON.parse(document.getElementById('data').textContent), S=D.summary, E=id=>document.getElementById(id);
const node=(tag,text)=>{let n=document.createElement(tag);n.textContent=String(text??'');return n};
E('overview').append(node('p',`共 ${S.records} 条记录；${S.non_system_records} 条非系统记录；${S.active_dates} 个活跃日期 / ${S.calendar_span_days} 个覆盖日期；${S.unknown_time_records} 条时间未知。`),node('small',`${S.first||'未知'} — ${S.last||'未知'} · 时间片段 ${S.sessions.length} 个`));
function bars(id,data){let entries=Object.entries(data),max=Math.max(1,...entries.map(x=>x[1]));for(const [k,v] of entries){let p=node('p',`${k} · ${v} 条`),b=node('div','');b.className='bar';b.style.width=(v/max*100)+'%';p.append(b);E(id).append(p)}}
bars('monthly',S.monthly);bars('speakers',S.speakers);bars('hours',S.hours);S.method.forEach(t=>E('method').append(node('li',t)));
function options(id,key){E(id).append(new Option('全部',''));[...new Set(D.records.map(r=>String(r[key])))].sort().forEach(v=>E(id).append(new Option(v,v)))}
options('chat','chat_id');options('speaker','speaker');options('kind','type');let page=0;
function draw(){const q=E('query').value.toLocaleLowerCase(),chat=E('chat').value,who=E('speaker').value,kind=E('kind').value,month=E('month').value;
const rows=D.records.filter(r=>(!chat||r.chat_id===chat)&&(!who||r.speaker===who)&&(!kind||String(r.type)===kind)&&(!month||(r.time||'').startsWith(month))&&(!q||[r.id,r.body,...r.children.map(c=>c.body)].join(' ').toLocaleLowerCase().includes(q)));
let pages=Math.max(1,Math.ceil(rows.length/50));page=Math.min(page,pages-1);E('messages').replaceChildren();
for(const r of rows.slice(page*50,page*50+50)){let a=node('article','');a.id=r.id;a.append(node('strong',`${r.id} · ${r.speaker}`),node('p',`${r.time||'时间未知'} · ${r.chat_id} · type=${r.type}`),node('pre',r.body));
for(const c of r.children)a.append(node('blockquote',`${c.kind} · ${c.speaker}\n${c.body}`));let details=node('details','');details.append(node('summary','原始来源与缺口'),node('pre',JSON.stringify({source:r.source_ref,gaps:r.gaps},null,2)));a.append(details);E('messages').append(a)}
E('status').textContent=`${rows.length} 条匹配 · ${page+1}/${pages} 页`;E('prev').disabled=page===0;E('next').disabled=page===pages-1}
['query','chat','speaker','kind','month'].forEach(id=>E(id).addEventListener('input',()=>{page=0;draw()}));E('prev').onclick=()=>{page--;draw()};E('next').onclick=()=>{page++;draw()};draw();
</script></html>'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", nargs="+")
    p.add_argument("--output", required=True)
    p.add_argument("--default-chat")
    p.add_argument("--title", default="聊天记录统计与检索")
    p.add_argument("--gap-minutes", type=int, default=30)
    p.add_argument("--topics", help='Local JSON mapping each topic to a list of keywords')
    args = p.parse_args()
    records, sources = read_inputs(args.inputs, args.default_chat)
    topics = json.loads(Path(args.topics).read_text()) if args.topics else {}
    if not isinstance(topics, dict) or any(not isinstance(v, list) or not all(isinstance(k, str) and k for k in v) for v in topics.values()):
        p.error("Topics must map names to arrays of nonempty keyword strings")
    bundle = {"summary": summarize(records, args.gap_minutes, topics), "records": records, "sources": sources}
    dest = output_path(args.output, [Path(s["path"]).parent for s in sources])
    os.umask(0o077)
    dest.mkdir(parents=True, mode=0o700)
    (dest/"report.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2))
    (dest/"index.html").write_text(page(bundle, args.title))
    print(f"Created offline report for {len(records)} records")


if __name__ == "__main__":
    main()
