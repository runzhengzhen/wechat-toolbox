"""Count direct text and new quote-reply text from an explicit local export."""
import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import re
from xml.etree import ElementTree as ET

STOP = set('我们 你们 他们 她们 自己 什么 为什么 怎么 怎么样 怎样 哪个 哪些 哪里 那里 这里 这个 那个 这些 那些 这样 那样 这么 那么 之前 之后 以前 以后 现在 刚刚 最近 其实 感觉 觉得 知道 不知道 可能 应该 可以 没有 不是 还是 就是 但是 而且 所以 因为 然后 如果 只是 真的 确实 反正 好像 已经 一直 一个 一些 一点 一下 一起 一种 一般 时候 时间 今天 昨天 明天 特别 非常 只有 还有 以及 不过 虽然 甚至 为了 不然 结果 于是 当然 直接 不会 不想 不用 不能 不太 不要 好的 嗯嗯 哦哦 好好 哈哈 哈哈哈 哈哈哈哈 谢谢 对不起 不好意思 一定 总是 总之 所有 很多 每次 有时候 另外 反而 各种 任何 其他 有人 别人 个人 东西 事情 方面 需要 希望 告诉 发现 问题 内容 主要 目前 后面 前面 最后 并且 可是 尽管 否则 愿意 越来越 大部分 至少 原来 等等 无所谓 你好 好吧 好啊 the and for are you your this that with from have will not but'.split())

def direct_text(row):
    kind = int(row.get('type', row.get('local_type', 1))) & 0xffffffff
    raw = row.get('raw', row.get('message_content', row.get('content', ''))) or ''
    if kind == 1:
        return re.sub(r'^[^:\n]{5,100}:\n', '', str(raw))
    if kind == 49:
        starts = [raw.find(tag) for tag in ('<?xml', '<msg', '<appmsg') if raw.find(tag) >= 0]
        if not starts:
            return ''
        try:
            root = ET.fromstring(raw[min(starts):])
        except ET.ParseError:
            return ''
        app = root if root.tag == 'appmsg' else root.find('.//appmsg')
        if app is not None and app.findtext('type') == '57':
            return app.findtext('title') or ''
    return ''

def count_rows(rows, tokenize, stopwords=STOP):
    counts = Counter()
    included = characters = 0
    for row in rows:
        text = direct_text(row)
        if not text:
            continue
        included += 1
        text = re.sub(r'https?://\S+|www\.\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', ' ', text)
        text = re.sub(r'<[^>]+>|\[[^\[\]\n]{0,25}\]|@[^\n\u2005]{1,100}\u2005', ' ', text)
        characters += len(re.sub(r'\s', '', text))
        for word in tokenize(text):
            word = word.strip()
            if word != 'AI' and re.fullmatch('[A-Za-z]+', word):
                word = word.lower()
            if len(word) >= 2 and word.lower() not in stopwords and re.search('[\u4e00-\u9fffA-Za-z]', word) and not re.search(r'\d|[_@<>/\\=]', word):
                counts[word] += 1
    return counts, included, characters

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--min-count', type=int, default=3)
    parser.add_argument('--dictionary', type=Path, help='Local jieba user dictionary')
    parser.add_argument('--stopwords', type=Path, help='Additional local stopwords, one per line')
    args = parser.parse_args()
    destination = args.output.expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if repo in (destination, *destination.parents):
        parser.error('Output must be outside this repository')
    if args.min_count < 1:
        parser.error('--min-count must be positive')
    import jieba
    jieba.setLogLevel(40)
    if args.dictionary:
        jieba.load_userdict(str(args.dictionary))
    stops = STOP | (set(args.stopwords.read_text().splitlines()) if args.stopwords else set())
    data = json.loads(args.input.read_text(encoding='utf-8'))
    rows = data if isinstance(data, list) else data['items']
    counts, included, characters = count_rows(rows, lambda text: jieba.lcut(text, HMM=False), stops)
    dates = [str(row.get('time', ''))[:10] for row in rows if row.get('time')]
    result = {'message_count':len(rows), 'included_messages':included, 'characters':characters,
              'period':min(dates)+' — '+max(dates) if dates else '',
              'words':[{'word':w,'count':n} for w,n in counts.most_common() if n >= args.min_count],
              'method':'Only direct text and the newly written title of quote replies. Excludes forwarded text, quoted originals, links, media and system messages. jieba tokenization and stopword filtering; no identity or sentiment inference.'}
    os.umask(0o077)
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with destination.open('x', encoding='utf-8') as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
    print(json.dumps({'messages':len(rows),'included':included,'words':len(result['words'])}))

if __name__ == '__main__':
    main()
