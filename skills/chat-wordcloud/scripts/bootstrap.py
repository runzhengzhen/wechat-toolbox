from pathlib import Path
import sys,re,importlib.util
# Use compatible wheels already installed in uv's local cache if needed.
def prepare():
 if all(importlib.util.find_spec(n) for n in ["wordcloud","jieba","numpy","PIL","matplotlib","fontTools"]):return
 cache=Path.home()/'.cache/uv/archive-v0';tag='cp%d%d'%sys.version_info[:2]
 names={'wordcloud','jieba','numpy','pillow','matplotlib','fonttools','contourpy','cycler','kiwisolver','packaging','pyparsing','python-dateutil','six'}
 candidates={}
 for d in cache.glob('*'):
  for m in d.glob('*.dist-info/METADATA'):
   match=re.search(r'^Name: (.+)$',m.read_text(errors='ignore'),re.M)
   if not match:continue
   name=match.group(1).lower().replace('_','-')
   if name not in names:continue
   wh=m.with_name('WHEEL')
   wheel=wh.read_text() if wh.exists() else ''
   if 'Root-Is-Purelib: true' not in wheel and tag not in wheel:continue
   if name not in candidates or m.stat().st_mtime>candidates[name][0]:candidates[name]=(m.stat().st_mtime,str(d))
 sys.path[:0]=[v[1] for v in candidates.values()]

prepare()
