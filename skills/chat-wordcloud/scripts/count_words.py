import argparse,collections,csv,json,re
from pathlib import Path
from xml.etree import ElementTree as ET
import bootstrap
import jieba
jieba.setLogLevel(40)
ASSETS=Path(__file__).resolve().parents[1]/'assets'

def text_of(r):
 kind=int(r.get('type',r.get('local_type',1)))&0xffffffff
 raw=str(r.get('message_content',r.get('raw',r.get('text',r.get('body','')))) or '')
 if kind==1:return raw
 if kind!=49:return ''
 if raw.lstrip().startswith('<'):
  try:
   x=ET.fromstring(raw);app=x.find('.//appmsg')
   return (app.findtext('title') or '') if app is not None and app.findtext('type')=='57' else ''
  except ET.ParseError:return ''
 if str(r.get('attrs',{}).get('app_type',''))=='57':return re.split(r'\n引用[：:]',re.sub(r'^\[引用回复\]\s*','',raw),maxsplit=1)[0]
 return ''

def count(input_path,output,extra_words=None,stopwords=None,min_count=3):
 input_path=Path(input_path);output=Path(output);output.mkdir(parents=True,exist_ok=True)
 if input_path.suffix.lower()=='.json':
  data=json.loads(input_path.read_text());rows=data if isinstance(data,list) else data.get('messages',data.get('records',[]))
 elif input_path.suffix.lower()=='.csv':
  with input_path.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
 else:rows=[{'text':input_path.read_text(),'speaker':'文本'}]
 stop=set((ASSETS/'stopwords.txt').read_text().splitlines())
 if stopwords:stop.update(Path(stopwords).read_text().splitlines())
 dictionary=(ASSETS/'dictionary.txt').read_text().splitlines()
 if extra_words:dictionary+=Path(extra_words).read_text().splitlines()
 for w in dictionary:
  if w.strip():jieba.add_word(w.strip(),freq=100000)
 counts=collections.Counter();speakers=collections.defaultdict(collections.Counter);included=characters=0
 for r in rows:
  text=text_of(r)
  if not text.strip():continue
  included+=1
  text=re.sub(r'https?://\S+|www\.\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}',' ',text)
  text=re.sub(r'@[^\n\u2005]{1,100}\u2005|<[^>]+>|\[[^\[\]\n]{0,25}\]',' ',text)
  text=text.replace('ＡＩ','AI').replace('e出版','E出版');characters+=len(re.sub(r'\s','',text))
  for w in jieba.lcut(text,HMM=False):
   w=w.strip()
   if re.fullmatch('[A-Za-z]+',w):w='AI' if w.upper()=='AI' else w.lower()
   if len(w)<2 or w.lower() in stop or not re.search('[\u4e00-\u9fffA-Za-z]',w) or re.search(r'\d|[_@<>/\\=]',w):continue
   if re.fullmatch('[A-Za-z]+',w) and len(w)<3 and w!='AI':continue
   counts[w]+=1;speakers[str(r.get('speaker',r.get('sender','未知'))) or '未知'][w]+=1
 words=[{'word':w,'count':n,'speakers':sum(bool(c[w]) for c in speakers.values())} for w,n in counts.most_common() if n>=min_count]
 if not words:raise ValueError('过滤后没有足够词语；请降低 min_count 或检查输入，不生成空白词云。')
 times=sorted(str(r.get('time',r.get('timestamp','')))[:10] for r in rows if r.get('time',r.get('timestamp','')))
 result={'source_kind':'text' if input_path.suffix.lower() not in ('.json','.csv') else 'chat','message_count':len(rows),'included_messages':included,'characters':characters,'first':times[0] if times else '', 'last':times[-1] if times else '', 'words':words,'method':'直接文字和引用回复中新写的文字参与统计；被引用原文、媒体、系统通知、分享卡片和合并转发不计。jieba 分词，过滤常用虚词和口头填充词，字号按词频平方根缩放。'}
 (output/'词频.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));return result
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--input',required=True);p.add_argument('--output',required=True);p.add_argument('--extra-words');p.add_argument('--stopwords');p.add_argument('--min-count',type=int,default=3);a=p.parse_args();d=count(a.input,a.output,a.extra_words,a.stopwords,a.min_count);print(json.dumps({'included':d['included_messages'],'top20':d['words'][:20]},ensure_ascii=False))
