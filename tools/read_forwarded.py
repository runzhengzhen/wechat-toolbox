import json,datetime,xml.etree.ElementTree as E,sys
from pathlib import Path
if len(sys.argv)!=2: raise SystemExit("Usage: read_forwarded.py PRIVATE_EXPORT_DIR")
root=Path(sys.argv[1])
rows=[]
for p in root.glob('message_*/target.json'): rows.extend(json.loads(p.read_text()))
rows.sort(key=lambda r:int(r['create_time']))
def walk(raw,depth=0):
 try:e=E.fromstring(raw)
 except E.ParseError:return
 app=e.find('.//appmsg')
 if app is not None:
  print('  '*depth,'APP',app.findtext('type'),app.findtext('title'),app.findtext('des') or '')
 for rec in e.findall('.//recorditem'):
  if rec.text:walk(rec.text,depth+1)
 for item in e.findall('./datalist/dataitem'):
  print('  '*depth, 'ITEM',item.get('datatype'),item.get('dataid'),item.findtext('sourcetime'),item.findtext('sourcename'))
  for tag in ['datadesc','datatitle','filetype','datasize','thumbfullmd5','fullmd5']:
   value=item.findtext(tag)
   if value:
    if '<recordinfo' in value or '<msg' in value:walk(value,depth+1)
    else:print('  '*(depth+1),tag,value)
  for rec in item.findall('.//recordinfo'):walk(E.tostring(rec,encoding='unicode'),depth+1)
for i,r in enumerate(rows):
 raw=r['message_content'];dt=datetime.datetime.fromtimestamp(int(r['create_time']))
 if r['local_type']=='1':print(i,dt,r['real_sender_id'],raw)
 elif '<appmsg' in raw:
  print('\nMESSAGE',i,dt,r['real_sender_id']);walk(raw)
 elif r['local_type']=='3':
  import re
  ids=re.findall('[0-9a-f]{32}',r.get('packed_info_data',''))
  print(i,dt,'IMAGE',','.join(ids))
