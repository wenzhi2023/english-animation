"""Prepare offline anonymous screenplay comparisons without touching episode state."""
import argparse
import hashlib
import json
import math
import random
import re
from pathlib import Path

WEIGHTS = dict(zip('创意 吸引 因果 角色 趣味 情绪 英语 参与 视觉 开头 结尾'.split(),
                   [12,12,10,10,12,10,12,6,6,5,5]))
RUBRIC = '、'.join(f'{k}{v}' for k,v in WEIGHTS.items())


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def render(story, words, sentence):
    start = 0
    lines = []
    spoken = []
    for beat in story['beats']:
        end = beat['end']
        if not math.isfinite(end) or not start < end:
            raise ValueError('核对累计秒')
        en = beat.get('en','')
        actor = beat.get('actor','')
        if en and actor not in story['actors']:
            raise ValueError('核对说话者')
        spoken.append(en)
        line = f"{actor} · {en} / {beat['zh']}" if en else '—'
        lines.append(f"|{start:g}–{end:g}|{beat['action']}|{line}|")
        start = end
    if not start or (sentence is not None and sentence not in spoken):
        raise ValueError('检查时长与指定句型')
    for word in words:
        if not re.search(r'(?<![a-z])'+re.escape(word)+r'(?![a-z])',' '.join(spoken),re.I):
            raise ValueError('缺核心词 '+word)
    return '|秒|动作与声音|对白|\n|---|---|---|\n'+'\n'.join(lines)+'\n'


def pack(paths, out, brief):
    texts = []
    for p in paths:
        draft = read(p)
        language = draft.get('language', brief)
        texts.append(render(draft, language.get('words', []), language.get('sentence')))
    if len(set(texts)) != len(paths) or len(paths)<2:
        raise ValueError('需至少两份不同的剧本')
    order = list(range(len(paths)))
    random.SystemRandom().shuffle(order)
    out.mkdir(parents=True, exist_ok=False)
    public = out/'blind'
    public.mkdir()
    key = {}
    for n,i in enumerate(order,1):
        name = f'S{n}'
        (public/(name+'.md')).write_text(texts[i],encoding='utf8')
        key[name] = dict(input=i+1, sha256=hashlib.sha256(paths[i].read_bytes()).hexdigest())
    (out/'key.json').write_text(json.dumps(key,indent=2),encoding='utf8')
    prompt = f"""{brief['audience']}。{brief['cast']}。逐稿判断对白是否自然、适龄，能否从动作理解。
逐稿独立读完再比较。只按纸面可见动作评估，忽略篇幅、排版与版本猜测。各项按满分直接给整数分。
{RUBRIC}。达到基本可懂给六成，明确有效给八成，出色且有具体依据才给九成以上。
每稿列两处带时间的证据、最弱五秒及删去的代价、制作难度 A 至 D。难度单列。最后选优或平票，说明多用时间换来了什么。
"""
    (public/'brief.md').write_text(prompt,encoding='utf8')


def total(scores):
    if scores.keys()!=WEIGHTS.keys() or any(type(scores[k]) is not int or
            not 0<=scores[k]<=w for k,w in WEIGHTS.items()):
        raise ValueError('评分项或分值越界')
    return sum(scores.values())


def tally(ballots, names):
    if not ballots or any(set(b)!=set(names) for b in ballots):
        raise ValueError('各评审需覆盖同组所有稿件')
    return {name:[total(b[name]) for b in ballots] for name in sorted(names)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='cmd',required=True)
    for cmd in ('pack','score'):
        p = sub.add_parser(cmd)
        p.add_argument('folder',type=Path)
        if cmd=='pack':
            p.add_argument('brief',type=Path)
        p.add_argument('files',type=Path,nargs='+')
    args = parser.parse_args()
    if args.cmd=='pack':
        pack(args.files,args.folder,read(args.brief))
    else:
        print(json.dumps(tally([read(f) for f in args.files],read(args.folder/'key.json'))))
