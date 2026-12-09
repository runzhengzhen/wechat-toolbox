"""Export one explicitly chosen chat from a completed local-reader snapshot."""
import argparse
import json
import os
from pathlib import Path
from wechat_local_reader.config import Config
from wechat_local_reader.store import query

def collect(config, account, chat):
    records, offset, snapshot = [], 0, None
    while True:
        page = query(config, account, chat=chat, limit=500, offset=offset, snapshot=snapshot)
        snapshot = page['snapshot']
        records.extend(page['items'])
        if page['next_offset'] is None:
            return {'items':records, 'snapshot':snapshot, 'count':len(records)}
        offset = page['next_offset']

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--account',required=True)
    parser.add_argument('--chat',required=True)
    parser.add_argument('--data-dir',type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args = parser.parse_args()
    config = Config(data=args.data_dir) if args.data_dir else Config.environment()
    dest = args.output.expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if repo in (dest,*dest.parents) or config.source in (dest,*dest.parents):
        parser.error('Export must be outside this repository and the original WeChat data')
    os.umask(0o077)
    result = collect(config,args.account,args.chat)
    dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    with dest.open('x',encoding='utf-8') as handle:
        json.dump(result,handle,ensure_ascii=False,indent=2)
    print(json.dumps({'count':result['count'],'snapshot':result['snapshot']}))

if __name__=='__main__': main()
