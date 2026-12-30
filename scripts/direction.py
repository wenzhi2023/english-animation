"""Validate screenplay state and check observed payoff against a final cut."""
import json
import argparse
import subprocess
from pathlib import Path
from stage import check
from pace import review, stamp


def clean(value):
    return isinstance(value,str) and value.strip() and not any(c in value for c in '\n|“”"')


def direction(beat):
    d=beat.get('direct')
    if d is None:
        return ''
    fields={'goal':'动机','prepare':'预备','camera':'镜头','focus':'关注点','sound':'声音'}
    check(isinstance(d,dict) and all(clean(d.get(k)) for k in fields),'补齐动机、预备、镜头、关注点与声音')
    return '。'+'，'.join(v+' '+d[k] for k,v in fields.items())


def validate_direction(data):
    if 'direction' not in data and not any('direct' in b for b in data['beats']):
        return []
    cfg=data.get('direction',{})
    state=dict(cfg.get('initial',{}))
    check(state and all(clean(v) for v in state.values()),'声明初始道具、角色认知或目标')
    notes=[]
    attempts={}
    pause=None
    start=0
    answered=0
    last=None
    for i,b in enumerate(data['beats'],1):
        check(direction(b) and all(clean(b.get(k)) for k in ('reaction','emotion','change','action')),
              f'第{i}拍缺少表演或导演设计')
        d=b['direct']
        check(d.get('requires') and d.get('sets'),f'第{i}拍缺少因果条件或结果')
        for key,v in d['requires'].items():
            check(key in state and state[key]==v,f'第{i}拍状态冲突 {key}，重看上拍结果')
        for key,v in d['sets'].items():
            check(key in state and clean(v),f'第{i}拍未声明状态 {key}')
            state[key]=v
        pair=(d['camera'],d['focus'])
        if pair==last:
            notes.append(f'{start:g}s 检查连续相同构图有无新表演')
        last=pair
        if 'gag' in d:
            key=d['gag']
            check(clean(key) and clean(d.get('escalation')),f'第{i}拍需标明喜剧变化')
            variants=attempts.setdefault(key,[])
            check(d['escalation'] not in variants and b['reaction'] not in variants,
                  f'第{i}拍重复相同笑点或反应')
            variants.extend([d['escalation'],b['reaction']])
        if pause:
            check(d.get('resolve')==pause and clean(d.get('consequence')),f'第{i}拍缺少互动后果')
            answered+=1
            pause=None
        if 'wait' in d:
            pause=d['wait']
            check(clean(pause) and i>1 and data['beats'][i-2].get('en','').endswith('?')
                  and not b.get('en') and b['end']-start>=cfg.get('min_wait',2)
                  and d.get('neutral') is True,'互动需先问、独立留白、避免泄题')
        start=b['end']
    check(not pause and (answered or not cfg.get('interactive')),'互动未完成')
    check(not cfg.get('comedy') or any(len(x)>=4 for x in attempts.values()),'需有两次不同的喜剧动作')
    return notes


def audit(data,observed,movie,srt):
    validate_direction(data)
    duration=float(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=duration','-of','csv=p=0',movie]))
    lines=[]
    for block in srt.read_text(encoding='utf-8-sig').strip().split('\n\n'):
        _,span,en,zh=block.splitlines()
        lines.append((*map(stamp,span.split(' --> ')),en))
    check([x[2] for x in lines]==[b['en'] for b in data['beats'] if b.get('en')],'对白与剧本有出入')
    report=review(observed['beats'],lines,duration)
    issues=[]
    for key in ('hook','acting','comedy','cause','camera','interaction','sound','ending'):
        row=observed.get(key,{})
        check(0<=row.get('at',-1)<duration and clean(row.get('evidence')),key+' 缺实际时间和证据')
        if row.get('ok') is not True:
            issues.append([key,row['at'],row['evidence']])
    report['scope']='annotation-only'
    if 'events' in observed:
        from narrative import screen
        evidence=screen(movie, observed)
        report['narrative']=evidence
        issues.extend(evidence['issues'])
        report['scope']='observed-events'
    elif 'development' in data:
        issues.append('缺少初看事件')
    report['creative_issues']=issues
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for k in ('story','observed','movie','srt'):
        parser.add_argument(k,type=Path)
    a=parser.parse_args()
    r=audit(json.loads(a.story.read_text()),json.loads(a.observed.read_text()),a.movie,a.srt)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    check(not r['creative_issues'],'先处理创意复核项')
