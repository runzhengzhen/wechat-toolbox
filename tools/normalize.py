import json,collections,os,sys
from pathlib import Path
from xml.etree import ElementTree as E
os.umask(0o077)
if len(sys.argv) != 2: raise SystemExit("Usage: normalize.py PRIVATE_WORK_DIR")
R=Path(sys.argv[1]).expanduser().resolve()
if Path(__file__).resolve().parents[1] in (R, *R.parents): raise SystemExit("Output must be outside this repository")
rows=json.loads((R/'messages_raw.json').read_text());out=[]
for d in rows:
 kind=d['local_type']&0xffffffff;raw=d.get('message_content') or '';children=[];attrs={};root=None
 if raw.lstrip().startswith('<'):
  try:root=E.fromstring(raw)
  except E.ParseError:pass
 if kind==1:body=raw
 elif kind==49 and root is not None:
  app=root.find('.//appmsg')
  if app is None: app=E.Element('appmsg')
  attrs={'app_type':app.findtext('type'),'title':app.findtext('title'),'url':app.findtext('url')}
  body='[分享/文件] '+(app.findtext('title') or '')
  for tag,label in [('des','说明'),('url','链接'),('refermsg/content','引用'),('refermsg/displayname','引用者')]:
   v=app.findtext(tag)
   if v:body+='\n'+label+'：'+v
  for rec in root.findall('.//recorditem'):
   try: rr=E.fromstring(rec.text or '')
   except E.ParseError:continue
   for i,x in enumerate(rr.findall('./datalist/dataitem'),1):
    child={'ref':d['ref']+'.'+str(i),'speaker':x.findtext('sourcename') or '转发作者未知','time':x.findtext('sourcetime'),'body':x.findtext('datadesc') or x.findtext('datatitle') or '[非文字转发项]','origin':'合并转发内嵌内容，不归为发送者本人陈述','type':x.get('datatype')}
    children.append(child)
 elif kind==3:
  img=root.find('.//img') if root is not None else None
  attrs={'md5':img.get('md5')} if img is not None else {}
  body='[图片，内容待本地恢复与核对]'
 elif kind==34:
  voice=root.find('.//voicemsg') if root is not None else None
  attrs={k:voice.get(k) for k in ['voicelength','voiceformat','clientmsgid']} if voice is not None else {}
  tr=root.findtext('.//voicetrans/text') if root is not None else None
  body='[语音'+('，'+str(round(int(attrs['voicelength'])/1000,1))+'秒' if attrs.get('voicelength') else '')+'；未转写]'+(('\n微信转写：'+tr) if tr else '')
 elif kind==47:body='[表情]'+((root.find('.//emoji').get('desc') or '') if root is not None and root.find('.//emoji') is not None else '')
 elif kind==50:body='[通话记录] '+raw
 elif kind==10000:
  body=raw if root is None else ''.join(root.itertext())
 else:body='[消息类型 '+str(kind)+'] '+(''.join(root.itertext()) if root is not None else raw)
 n={'ref':d['ref'],'time':d['time'],'speaker':d['speaker'] or '系统/未知','type':kind,'body':body,'source':d['source'],'table':d['table'],'rowid':d['_rid'],'local_id':d['local_id'],'server_id':d['server_id'],'attrs':attrs,'children':children}
 out.append(n)
(R/'messages.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
(R/'clean_reading.txt').write_text('\n\n'.join(d['ref']+' '+d['time'][:19]+' '+d['speaker']+'\n'+d['body']+''.join('\n  '+c['ref']+' '+str(c['time'])+' '+c['speaker']+' '+c['body'] for c in d['children']) for d in out))
print('rows',len(out),'chars',sum(len(x['body']) for x in out),'embedded',sum(len(x['children']) for x in out))
print('days',dict(collections.Counter(d['time'][:10] for d in out)))
print('types',dict(collections.Counter(d['type'] for d in out)))
