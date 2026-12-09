"""Build an offline reader and a complete, credential-free export bundle."""
import argparse
import html
import json
import os
import re
import zipfile
from collections import Counter,defaultdict
from datetime import datetime
from pathlib import Path
import reader


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--account',required=True)
    args=ap.parse_args();os.umask(0o077)
    out=reader.DATA/args.account/'找实习内容_全部本地历史'
    main_data=json.loads((out/'实习内容.json').read_text());summary=main_data['summary']
    other=json.loads((out/'其他求职内容.json').read_text())['records']
    context=json.loads((out/'实习交流前后文.json').read_text())['records']
    images=json.loads((out/'图片解码状态.json').read_text())
    ocr={json.loads(line)['path']:json.loads(line) for line in (out/'图片文字.jsonl').read_text().splitlines()}
    by_image=defaultdict(list)
    for asset in images['local_assets']:
        if asset.get('path'):by_image[asset['path']].append(asset)
    pictures=[]
    for path,assets in by_image.items():
        rec=ocr.get(path,{})
        pictures.append({'path':str(Path(path).relative_to(out)), 'chats':list(dict.fromkeys(a['chat'] for a in assets)),
                         'text':rec.get('text',''),'ocr_error':rec.get('error',''),
                         'width':assets[0]['width'],'height':assets[0]['height'],
                         'thumbnail_only':all(a.get('thumbnail_only',False) for a in assets),
                         'sources':[a['source_file'] for a in assets]})
    summary.update(decoded_images=len(pictures),images_with_text=sum(bool(p['text']) for p in pictures),
                   ocr_errors=sum(bool(p['ocr_error']) for p in pictures),
                   image_decode_failures=images['failures'],context_messages=len(context))
    reader.dump(out/'图片及识别文字.json',{'pictures':pictures})
    reader.dump(out/'提取状态.json',summary)
    main_data['summary']=summary;reader.dump(out/'实习内容.json',main_data)
    with (out/'实习交流前后文.txt').open('w') as f:
        f.write('实习相关私人交流与非招聘群交流的前后文\n\n')
        for r in context:
            f.write(f'[{r["received_time"]}] {r["chat"]}｜{r["sender"]}\n{r["text"]}\n\n')
    with (out/'图片文字_机器识别.txt').open('w') as f:
        f.write('招聘相关图片的本地机器识别文字。请对照原图核对错字、数字和联系方式。\n\n')
        for p in pictures:
            f.write(f'来源会话：{" / ".join(p["chats"])}\n原图：{p["path"]}\n{p["text"] or "[未识别出文字，请查看原图]"}\n\n')
    body={'summary':summary,'records':main_data['records'],'other':other,'pictures':pictures,'context':context}
    encoded=json.dumps(body,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    first=datetime.fromtimestamp(summary['first_local_message']).strftime('%Y-%m-%d')
    last=datetime.fromtimestamp(summary['last_local_message']).strftime('%Y-%m-%d')
    note=f'''微信找实习资料｜全部本地历史
生成时间：{summary['generated_at']}
已扫描当前微信账号本机存在的 {summary['scanned_messages']} 条消息，{summary['scanned_chats']} 个会话（含公众号）；本地消息时间跨度：{first} 至 {last}。
合并转发已展开；未按近30天、岗位有效期或毕业年份删除内容。

实习相关消息：{summary['internship_unique']} 条去重原文，{summary['internship_occurrences']} 个来源位置。
其他求职内容：{summary['other_job_search_unique']} 条去重原文，含校招、内推、简历、投递及面试线索。
相关会话中本机可恢复图片：{summary['decoded_images']} 张（其中 {summary['images_with_text']} 张识别出文字，另有表情、二维码和无文字图片）。
本地相关附件：{len(summary['attachments'])} 个。

先打开“实习资料_打开这里.html”搜索公司、岗位或城市；“实习内容_全文.txt”保留全部原文。
“全部命中原文.jsonl”保留去重前的每次命中及其来源；“实习交流前后文.txt”补充私人求职交流的前后文。
图片识别文字标记为机器识别，请对照原图核对。分享链接仅保留聊天中已有地址，未验证当前是否仍有效。

范围说明：这是当前账号在这台电脑上已有的数据；手机未同步的历史、未下载到本机的附件或原图不在可恢复内容内。本机另一个账号没有通过本次密钥校验，不混入本账号结果。
本文件夹及压缩包只包含整理结果，不包含数据库密钥或采集器日志。
'''
    (out/'阅读说明.txt').write_text(note)
    page=r'''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>微信找实习资料</title>
<style>body{max-width:1060px;margin:0 auto;padding:32px 24px 80px;background:#f7f6f2;color:#202621;font:15px/1.65 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif}h1{font-size:26px;margin:0}h2{font-size:17px}p{margin:9px 0}.sub,.meta{color:#667069;font-size:13px}.stats{display:flex;gap:28px;flex-wrap:wrap;margin:22px 0}.stats b{display:block;font-size:24px}.tools{position:sticky;top:0;background:#f7f6f2;padding:14px 0;border-bottom:1px solid #d8ddd7;display:flex;gap:10px;flex-wrap:wrap}input,select,button{font:inherit;border:1px solid #bfc8bf;background:white;padding:8px 12px;border-radius:5px}input{flex:1;min-width:200px}button{cursor:pointer}details{padding:16px 0;border-bottom:1px solid #d8ddd7}summary{cursor:pointer;font-weight:600;list-style-position:outside;margin-left:18px}.text{white-space:pre-wrap;overflow-wrap:anywhere;margin-top:18px;font-size:14px}a{color:#246144}nav{display:flex;gap:18px;flex-wrap:wrap}img{max-width:min(100%,700px);height:auto;display:block;margin:14px 0}.pic{padding:18px 0;border-bottom:1px solid #d8ddd7}.tag{font-size:12px;color:#667069}#count{font-size:13px;color:#667069;margin:14px 0}footer{margin-top:36px;font-size:13px;color:#667069}</style>
<h1>微信找实习资料</h1><p class="sub" id="scope"></p><div class="stats" id="stats"></div>
<nav><a href="实习内容_全文.txt">实习原文全文</a><a href="其他求职内容_全文.txt">其他求职原文</a><a href="实习交流前后文.txt">交流前后文</a><a href="图片文字_机器识别.txt">图片识别文字</a><a href="阅读说明.txt">内容范围</a></nav>
<div class="tools"><input id="q" type="search" placeholder="搜索公司、岗位、城市、群名、投递邮箱…"><select id="section"><option value="records">实习相关原文</option><option value="other">其他求职内容</option><option value="pictures">招聘相关图片</option><option value="context">实习交流前后文</option></select><select id="group"><option value="">全部来源</option></select></div>
<p id="count"></p><main id="list"></main><button id="more">再显示 100 条</button><h2>已保存的本地附件</h2><div id="files"></div><footer>图片文字为机器识别，联系方式和数字请对照原图；聊天中的岗位及链接保留原文，未核验当前有效期。仅包含本机当前账号已有内容，未下载的原图和手机未同步的历史不在可恢复范围内。</footer>
<script>const D=__DATA__;let cap=100;const q=document.getElementById('q'),section=document.getElementById('section'),group=document.getElementById('group'),list=document.getElementById('list');
const node=(tag,text,cls)=>{let el=document.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el};
document.getElementById('scope').textContent='全部本地历史 · '+new Date(D.summary.first_local_message*1000).toLocaleDateString('zh-CN')+' 至 '+new Date(D.summary.last_local_message*1000).toLocaleDateString('zh-CN')+' · 含合并转发的完整条目';
for(const [n,t] of [[D.summary.internship_unique,'条实习相关原文'],[D.summary.other_job_search_unique,'条其他求职原文'],[D.summary.decoded_images,'张可恢复图片'],[D.summary.attachments.length,'个本地附件']]){let el=node('div');el.append(node('b',n),node('span',t,'sub'));document.getElementById('stats').append(el)}
const allGroups=[...new Set([...D.records,...D.other].flatMap(r=>r.sources.map(s=>s.chat)))].sort();for(const g of allGroups){let o=node('option',g);o.value=g;group.append(o)}
function render(){list.replaceChildren();let data=D[section.value],kw=q.value.trim().toLowerCase(),g=group.value;data=data.filter(r=>{let chats=r.sources?r.sources.map(s=>s.chat):r.chats||[r.chat];return (!g||chats.includes(g))&&(!kw||JSON.stringify(r).toLowerCase().includes(kw))});document.getElementById('count').textContent='匹配 '+data.length+' 条，当前显示 '+Math.min(cap,data.length)+' 条';document.getElementById('more').hidden=cap>=data.length;
for(const r of data.slice(0,cap)){if(section.value==='pictures'){let el=node('article',undefined,'pic');el.append(node('h2',r.chats.join(' / ')),node('p',(r.thumbnail_only?'本地缩略图':'本地图片')+' · '+r.width+' × '+r.height,'meta'));let a=node('a','打开原图');a.href=r.path;a.target='_blank';let im=node('img');im.src=r.path;im.loading='lazy';im.alt='招聘相关图片';el.append(a,im,node('div',r.text||'请直接查看原图。','text'));list.append(el);continue}
if(section.value==='context'){let el=node('article',undefined,'pic');el.append(node('p',r.received_time+' · '+r.chat+' · '+r.sender,'meta'),node('div',r.text,'text'));list.append(el);continue}
let el=node('details');el.append(node('summary',r.title));let src=r.sources[0];el.append(node('p',src.original_time+' · '+src.chat+(r.sources.length>1?' · '+r.sources.length+' 个来源':''),'meta'));el.append(node('div',r.text,'text'));if(r.links.length){let nav=node('nav');for(const u of r.links){if(!/^https?:\/\//i.test(u))continue;let a=node('a',u.length>80?u.slice(0,80)+'…':u);a.href=u;a.target='_blank';a.rel='noreferrer';nav.append(a)}el.append(nav)}for(const s of r.sources)el.append(node('p','来源：'+s.chat+'｜'+s.sender+'｜原消息 '+s.original_time+'｜收到 '+s.received_time+'｜定位 '+s.parent+(s.forward_path||''),'meta'));list.append(el)}}
q.oninput=()=>{cap=100;render()};section.onchange=()=>{cap=100;render()};group.onchange=()=>{cap=100;render()};document.getElementById('more').onclick=()=>{cap+=100;render()};for(const f of D.summary.attachments){let p=node('p'),a=node('a',f.replace('附件/',''));a.href=f;p.append(a);document.getElementById('files').append(p)}render();</script></html>'''
    (out/'实习资料_打开这里.html').write_text(page.replace('__DATA__',encoded))
    # Explicit allowlist prevents credentials, DBs, logs, or tooling from entering the archive.
    export_names={'实习资料_打开这里.html','阅读说明.txt','实习内容_全文.txt','其他求职内容_全文.txt',
                  '实习交流前后文.txt','图片文字_机器识别.txt','实习内容.json','其他求职内容.json',
                  '实习交流前后文.json','图片及识别文字.json','全部命中原文.jsonl','图片线索.json','提取状态.json'}
    archive=out.parent/'微信找实习资料_全部本地历史.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(out.rglob('*')):
            if p.is_file() and (p.name in export_names or p.relative_to(out).parts[0] in ('招聘图片','附件')):
                z.write(p,p.relative_to(out))
    archive.chmod(0o600)
    print(json.dumps({'internship_records':len(main_data['records']),'other_records':len(other),
                      'images':len(pictures),'ocr_nonempty':summary['images_with_text'],'ocr_errors':summary['ocr_errors'],
                      'attachments':len(summary['attachments']),'context_messages':len(context),
                      'parse_errors':summary['parse_errors'],'archive_bytes':archive.stat().st_size,
                      'output':str(out)},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
