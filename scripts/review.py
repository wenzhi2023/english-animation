"""Compare editorial observations on the same evidence coverage."""
import argparse
import json
from pathlib import Path

WEIGHTS = dict(zip('开场 因果 喜剧 节奏 表演 镜头 美术 物理 英语 参与 声音 结尾'.split(),
                   (8, 10, 12, 10, 10, 6, 6, 6, 12, 6, 7, 7)))


def assess(data, metrics):
    if data['sha256'] != metrics['sha256']:
        raise ValueError('片源变化，重新看片')
    scores = data['scores']
    if scores.keys() != WEIGHTS.keys():
        raise ValueError('逐项填写，未验证用 null')
    verified = set()
    for at, items, evidence in data['evidence']:
        if not 0 <= at < metrics['duration'] or not evidence.strip() or not items:
            raise ValueError('核对时间和证据')
        verified.update(items)
    for key, score in scores.items():
        if score is not None and (type(score) not in (int, float) or not 0 <= score <= 10):
            raise ValueError(key)
    if verified != {k for k, v in scores.items() if v is not None}:
        raise ValueError('证据与打分项目不符')
    if not isinstance(data['issues'], list) or not data['next'].strip():
        raise ValueError('缺问题清单或下一步')
    return verified


def report(pairs):
    common = set.intersection(*(assess(d, m) for d, m in pairs))
    keys = [k for k in WEIGHTS if k in common]
    weight = sum(WEIGHTS[k] for k in keys)
    if not weight:
        raise ValueError('无共同可评项目')
    missing = '、'.join(k for k in WEIGHTS if k not in common) or '无'
    lines = ['# 看片对照', '', f'共同覆盖 {weight}/100，按共同权重折算百分制。未计入：{missing}。编辑判断，仅供比较，不代表审批。', '',
             '|片名|'+'|'.join(keys)+'|折算|LUFS|LRA|',
             '|---'+'|---:'*(len(keys)+3)+'|']
    details = []
    for data, metrics in pairs:
        scores = data['scores']
        score = sum(scores[k]*WEIGHTS[k] for k in keys)*10/weight
        row = [data['name'], *(scores[k] for k in keys), f'{score:.1f}', metrics['lufs'], metrics['lra']]
        lines.append('|'+'|'.join('—' if x is None else str(x) for x in row)+'|')
        details.extend(['', '## '+data['name'], ''])
        for at, items, note in data['evidence']:
            details.append(f'- {at:g}s · {"、".join(items)}　{note}')
        details.extend(['- 待解决　'+issue for issue in data['issues']])
        details.append('- 建议　'+data['next'])
    return '\n'.join(lines+details)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', type=Path, nargs='+')
    args = parser.parse_args()
    print(report([tuple(json.loads((p/f).read_text(encoding='utf8'))
                        for f in ('review.json','metrics.json')) for p in args.folders]))
