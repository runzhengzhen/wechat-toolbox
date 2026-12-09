"""Extract article candidates from explicit saved JSON/HTML lists without networking."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit
if __package__:
    from .editorial_workspace import output_path
else:
    from editorial_workspace import output_path

MAX_BYTES=24*1024*1024
LINK_FIELDS=('link','url','content_url','articleUrl','contentUrl','doc_url','docUrl')
ENCODED_FIELDS={'general_msg_list','publish_info','publish_page'}


def identity(value):
    """Keep the exact URL separately; canonical IDs are only grouping hints."""
    if not isinstance(value,str):return None
    value=html.unescape(value.replace('\\/','/')).strip()
    try:
        parsed=urlsplit(value)
        if (parsed.scheme not in {'http','https'} or parsed.hostname!='mp.weixin.qq.com'
                or parsed.username or parsed.password or parsed.port not in (None,80,443)):
            return None
        if parsed.path.rstrip('/')!='/s' and not parsed.path.startswith('/s/'):return None
        query=parse_qs(parsed.query)
        if all(len(query.get(k,[]))==1 and query[k][0] for k in ('__biz','mid','idx')):
            key=json.dumps(['message',*[query[k][0] for k in ('__biz','mid','idx')]],ensure_ascii=False)
        elif parsed.path.startswith('/s/') and parsed.path[3:].strip('/'):
            key=json.dumps(['short',parsed.path[3:].rstrip('/')])
        else:
            key=json.dumps(['url',urlunsplit((parsed.scheme,parsed.netloc,parsed.path,parsed.query,''))])
        return value,key
    except ValueError:return None


def extract(raw, kind, book_id=None):
    candidates=[]
    def add(value,title='',date=None,locator='$'):
        checked=identity(value)
        if checked:
            candidates.append({'url':checked[0],'identity_key':checked[1],
                'title':str(title or ''),'publish_time':date,'locator':locator})
    def visit(node,locator='$',depth=0,inherited_date=None):
        if depth>64:raise ValueError('Saved listing nesting exceeds 64 levels')
        if isinstance(node,dict):
            title=node.get('title') or node.get('articleTitle') or ''
            meta=node.get('comm_msg_info')
            inherited_date=meta.get('datetime',inherited_date) if isinstance(meta,dict) else inherited_date
            date=next((node[k] for k in ('publishTime','createTime','publish_time','create_time','time')
                       if isinstance(node.get(k),(str,int,float))),inherited_date)
            for key in LINK_FIELDS:add(node.get(key),title,date,locator+'.'+key)
            review=node.get('reviewId') or node.get('review_id')
            if book_id and isinstance(review,str) and review.startswith(book_id+'_'):
                token=review[len(book_id)+1:]
                if token and all(c.isalnum() or c in '-_' for c in token):
                    add('https://mp.weixin.qq.com/s/'+token,title,date,locator+'.reviewId')
            for key,value in node.items():
                if key in ENCODED_FIELDS and isinstance(value,str):
                    try:value=json.loads(value)
                    except ValueError:raise ValueError('Invalid encoded listing JSON') from None
                if isinstance(value,(dict,list)):visit(value,locator+'.'+str(key),depth+1,date)
        elif isinstance(node,list):
            for i,value in enumerate(node):visit(value,f'{locator}[{i}]',depth+1,inherited_date)
    if kind=='json':
        visit(json.loads(raw))
    else:
        from bs4 import BeautifulSoup
        soup=BeautifulSoup(raw,'html.parser')
        for i,tag in enumerate(soup.find_all('a',href=True)):
            add(urljoin('https://mp.weixin.qq.com/',tag['href']),tag.get_text(' ',strip=True),locator=f'a[{i}]')
    return candidates


def collect(paths,book_id=None):
    if book_id and (not book_id.startswith('MP_WXS_') or not book_id[7:].isdigit()):
        raise ValueError('Expected explicit MP_WXS_<digits> book identifier')
    groups={};sources=[];failures=[]
    for number,path in enumerate(paths,1):
        path=Path(path).expanduser().resolve(strict=True);sid=f'S{number:03d}'
        with path.open('rb') as handle:raw=handle.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError('Listing exceeds 24 MiB')
        source={'id':sid,'path':str(path),'sha256':hashlib.sha256(raw).hexdigest()}
        sources.append(source)
        try:rows=extract(raw,'json' if path.suffix.lower()=='.json' else 'html',book_id)
        except (ValueError,RecursionError) as exc:
            failures.append({'source_id':sid,'error':type(exc).__name__});continue
        source['candidate_occurrences']=len(rows)
        for row in rows:
            key=row.pop('identity_key');group=groups.setdefault(key,{'identity_key':key,'occurrences':[]})
            group['occurrences'].append({'source_id':sid,**row})
    return {'sources':sources,'articles':list(groups.values()),'failures':failures,
        'scope':'Only supplied saved listings. No network requests, no login, no claim that account history is complete. Group keys are hints; original URL variants and source locations are retained.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',nargs='+');parser.add_argument('--book-id')
    parser.add_argument('--output',required=True);args=parser.parse_args()
    paths=[Path(p).expanduser().resolve(strict=True) for p in args.inputs]
    dest=output_path(args.output,[p.parent for p in paths]);result=collect(paths,args.book_id)
    os.umask(0o077);dest.mkdir(parents=True,mode=0o700)
    (dest/'article-index.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f"Grouped {len(result['articles'])} article candidates from saved listings")
    return int(bool(result['failures']))


if __name__=='__main__':raise SystemExit(main())
