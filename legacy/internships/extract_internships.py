"""Extract internship/job-search material from all locally indexed history.

Merged forwards are expanded recursively. No date filter is applied. Exported
text never includes transport keys, CDN credentials, or unexpanded raw XML.
"""
import argparse
import hashlib
import html
import json
import os
import re
import shutil
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

import reader

INTERNSHIP = re.compile(r'实习|intern(?:ship)?|暑期(?:生|岗|招聘)|寒假(?:工|岗)', re.I)
SEARCH = re.compile(r'招聘|求职|内推|校招|秋招|春招|投递|简历|面试|招人|在招|招聘简章|就业|招聘会|offer|job opening|hiring', re.I)
URL = re.compile(r'https?://[^\s<>"\u3000]+')
EMAIL = re.compile(r'[A-Za-z0-9_.+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')
XML_DECL = re.compile(r'<\?xml[^>]*\?>')


def parse_xml(value):
    return ET.fromstring(XML_DECL.sub('', value).strip())


def clean(value):
    return html.unescape(value or '').replace('\r\n', '\n').replace('\r', '\n').strip()


def xml_text(element, *names):
    return '\n'.join(dict.fromkeys(clean(element.findtext(n)) for n in names if clean(element.findtext(n))))


def expand_forward(value, base, nesting=''):
    root = parse_xml(value)
    items = root.findall('./datalist/dataitem')
    for i, item in enumerate(items, 1):
        loc = f'{nesting}/{i}'
        meta = dict(base, forwarded=True, forward_path=loc,
                    original_time=clean(item.findtext('sourcetime')) or base.get('original_time', ''),
                    sender=clean(item.findtext('sourcename')) or base.get('sender', ''))
        kind = item.get('datatype', '')
        title = clean(item.findtext('datatitle'))
        desc = clean(item.findtext('datadesc'))
        nested = item.findtext('recorditem')
        if not nested:
            nested = item.findtext('.//recordinfo')
        if not nested and kind == '17' and '<recordinfo' in desc:
            nested = desc
        if not nested:
            node = item.find('.//recordinfo')
            if node is not None:
                nested = ET.tostring(node, encoding='unicode')
        if nested:
            yield from expand_forward(nested, meta, loc)
            continue
        link = clean(item.findtext('weburl')) or clean(item.findtext('dataurl')) or clean(item.findtext('link'))
        if not link:
            link = clean(item.findtext('.//weburlitem/link'))
        text = '\n'.join(dict.fromkeys(x for x in (title, desc, link) if x))
        md5 = clean(item.findtext('fullmd5')) or clean(item.findtext('md5'))
        if kind == '2':
            yield dict(meta, kind='image', text=title or '[转发图片]', media_md5=md5,
                       data_id=item.get('dataid', ''))
        elif kind == '8':
            yield dict(meta, kind='file', text=text or '[转发文件]', file_name=title, media_md5=md5)
        elif text:
            # Forwarded quoted replies can embed an app message as XML.
            if '<appmsg' in text and '<msg' in text:
                yield from expand_message(text, 49, meta)
            else:
                yield dict(meta, kind='text', text=text)


def expand_message(raw, kind, base):
    raw = re.sub(r'^([^:\n]{5,100}):\n', '', raw or '')
    if kind == 49:
        root = parse_xml(raw)
        app = root if root.tag == 'appmsg' else root.find('appmsg')
        if app is None:
            return
        typ = app.findtext('type')
        if typ == '19' and app.findtext('recorditem'):
            yield from expand_forward(app.findtext('recorditem'), base)
        else:
            text = xml_text(app, 'title', 'des', 'url')
            # Preserve quotation context without carrying the XML transport data.
            ref = app.find('refermsg')
            if ref is not None:
                quote = clean(ref.findtext('content'))
                if quote and '<msg' not in quote:
                    text += '\n引用：' + quote
            if typ == '6':
                yield dict(base, kind='file', text=text, file_name=clean(app.findtext('title')))
            elif text:
                yield dict(base, kind='link' if app.findtext('url') else 'text', text=text)
    elif kind == 3:
        try:
            root = parse_xml(raw)
            node = root.find('img')
            md5 = node.get('md5', '') if node is not None else ''
        except ET.ParseError:
            md5 = ''
        yield dict(base, kind='image', text='[图片]', media_md5=md5)
    elif kind == 1:
        yield dict(base, kind='text', text=clean(raw))


def infer_title(text):
    for line in text.splitlines():
        line = line.strip()
        if line and not re.fullmatch(r'[\W_]+', line):
            return line[:120]
    return text[:120]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    folder = reader.DATA / args.account
    source_root = reader.SOURCE / args.account
    out = folder / '找实习内容_全部本地历史'
    out.mkdir(mode=0o700, exist_ok=True)
    names = {}
    with reader.connect(folder/'完整导出/_解密库/contact_contact.db') as c:
        for r in c.execute('select username,remark,nick_name from contact'):
            names[reader.text(r[0])] = reader.text(r[1]) or reader.text(r[2]) or reader.text(r[0])
    with sqlite3.connect(folder/'消息索引.sqlite') as c:
        c.row_factory = sqlite3.Row
        rows = [dict(r) for r in c.execute('select * from messages order by ts,row_id')]
    expanded, errors = [], []
    sender_maps = {}
    for p in (folder/'完整导出/_解密库').glob('message_*.db'):
        with reader.connect(p) as c:
            if 'Name2Id' in reader.table_names(c):
                sender_maps[p.name] = {str(r[0]):reader.text(r[1]) for r in c.execute('select rowid,user_name from Name2Id')}
    for r in rows:
        sender_id = sender_maps.get(r['source'],{}).get(r['sender'],r['sender'])
        meta = {'chat_id': r['chat_id'], 'chat': r['chat_name'], 'sender': r['sender'],
                'received_time': datetime.fromtimestamp(r['ts']).isoformat(' '),
                'original_time': datetime.fromtimestamp(r['ts']).isoformat(' '),
                'parent': f"{r['source']}/{r['table_name']}/{r['row_id']}",
                'chat_hash': r['table_name'][4:], 'local_id': r['row_id'], 'forwarded': False}
        meta['sender'] = names.get(sender_id,sender_id)
        try:
            expanded.extend(expand_message(r['raw'], r['type'], meta))
        except Exception as e:
            errors.append({'parent':meta['parent'],'error':type(e).__name__})
            if INTERNSHIP.search(r['content']) or SEARCH.search(r['content']):
                # Retain a visible coverage gap; don't silently report success.
                errors[-1]['relevant'] = True
    groups = defaultdict(list)
    for rec in expanded:
        groups[rec['parent']].append(rec)
    intern, supplement, images, raw_matches = {}, {}, [], []
    for parent, group in groups.items():
        related = any(INTERNSHIP.search(x['text']) or SEARCH.search(x['text']) for x in group)
        for rec in group:
            body = rec['text']
            if rec['kind']=='image':
                if related or reader.GROUP.search(rec['chat']):
                    images.append(rec)
                continue
            is_intern = bool(INTERNSHIP.search(body))
            is_job = bool(SEARCH.search(body))
            if not (is_intern or is_job):
                continue
            category = '实习与相关交流' if is_intern else '其他求职内容'
            fingerprint = hashlib.sha256(re.sub(r'\s+', '', body).encode()).hexdigest()[:20]
            src = {k: rec.get(k, '') for k in ('chat','chat_id','sender','received_time','original_time','parent','forward_path')}
            target = intern if is_intern else supplement
            if fingerprint not in target:
                links = [u.rstrip('。，、；;！!）)]}') for u in URL.findall(body)]
                target[fingerprint] = {'id':fingerprint,'category':category,'title':infer_title(body),
                    'text':body,'links':list(dict.fromkeys(links)),'emails':list(dict.fromkeys(EMAIL.findall(body))),
                    'sources':[], 'kind':rec['kind']}
            if src not in target[fingerprint]['sources']:
                target[fingerprint]['sources'].append(src)
            raw_matches.append(dict(rec, match_id=fingerprint, category=category))
    def sorted_records(d):
        return sorted(d.values(),key=lambda r:max(s['received_time'] for s in r['sources']),reverse=True)
    interns, other = sorted_records(intern), sorted_records(supplement)
    # Copy local files referenced by selected items. Preserve original filenames.
    file_names={r['file_name'] for r in raw_matches if r.get('file_name')}
    for group in groups.values():
        if any(INTERNSHIP.search(r['text']) for r in group):
            file_names.update(r['file_name'] for r in group if r.get('file_name'))
    attachments=[]
    for file in (source_root/'msg').rglob('*'):
        if file.is_file() and (file.name in file_names or INTERNSHIP.search(file.name) or SEARCH.search(file.name) or re.search(r'政务|岗位|余杭简介',file.name)):
            dst=out/'附件'/file.name;dst.parent.mkdir(mode=0o700,exist_ok=True)
            shutil.copy2(file,dst);dst.chmod(0o600);attachments.append(str(dst.relative_to(out)))
    # Enumerate cached image previews for relevant chats, including records no
    # longer present in the current message tables. OCR is a separate local step.
    relevant_hashes={r['chat_hash'] for r in raw_matches}
    previews=[]
    for file in (source_root/'cache').glob('*/Message/*/Thumb/*.jpg'):
        chat_hash=file.parents[1].name
        if chat_hash not in relevant_hashes:continue
        dst=out/'图片预览'/chat_hash/file.name;dst.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        shutil.copy2(file,dst);dst.chmod(0o600)
        previews.append({'path':str(dst),'chat_hash':chat_hash})
    summary={'account':args.account,'generated_at':datetime.now().isoformat(),
             'scanned_messages':len(rows),'scanned_chats':len({r['chat_id'] for r in rows}),
             'first_local_message':min(r['ts'] for r in rows),'last_local_message':max(r['ts'] for r in rows),
             'expanded_items':len(expanded),'internship_unique':len(interns),
             'internship_occurrences':sum(len(r['sources']) for r in interns),
             'other_job_search_unique':len(other),'selected_images':len(images),
             'cached_previews':len(previews),'attachments':attachments,'parse_errors':errors,
             'scope':'当前账号本机已有的全部消息，含合并转发内嵌条目；无日期过滤。仅文字及本地可用附件，图片见单独清单。'}
    reader.dump(out/'实习内容.json',{'summary':summary,'records':interns})
    reader.dump(out/'其他求职内容.json',{'records':other})
    reader.dump(out/'图片线索.json',{'images':images,'previews':previews})
    reader.dump(out/'提取状态.json',summary)
    selected_chats={r['chat_id'] for r in raw_matches if r['category']=='实习与相关交流'}
    contexts=[]
    by_chat=defaultdict(list)
    for r in expanded:
        if not r.get('forwarded') and r['kind']!='image':by_chat[r['chat_id']].append(r)
    for chat, records in by_chat.items():
        if chat not in selected_chats or reader.GROUP.search(records[0]['chat']):continue
        positions={i for i,r in enumerate(records) if INTERNSHIP.search(r['text'])}
        selected={j for i in positions for j in range(max(0,i-4),min(len(records),i+5))}
        contexts.extend(records[j] for j in sorted(selected))
    reader.dump(out/'实习交流前后文.json',{'records':contexts})
    # One occurrence per line preserves every original location before deduplication.
    with (out/'全部命中原文.jsonl').open('w') as f:
        for rec in raw_matches:f.write(json.dumps(rec,ensure_ascii=False)+'\n')
    for filename, records in [('实习内容_全文.txt',interns),('其他求职内容_全文.txt',other)]:
        with (out/filename).open('w') as f:
            f.write(f'微信找实习内容｜全部本地历史\n生成：{summary["generated_at"]}\n范围：{summary["scope"]}\n去重记录：{len(records)}\n\n')
            for i,rec in enumerate(records,1):
                f.write(f'========== {i}. {rec["title"]} ==========\n')
                for s in rec['sources']:
                    f.write(f'来源：{s["chat"]}｜原消息时间：{s["original_time"]}｜转发接收时间：{s["received_time"]}｜{s["sender"]}\n定位：{s["parent"]}{s["forward_path"]}\n')
                f.write('\n'+rec['text']+'\n\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
