"""Reason over explicitly annotated observations. No inferred vision or audience scores."""
import argparse
import json
import math
import subprocess
from pathlib import Path
from stage import check, digest


def words(obj, keys):
    for key in keys.split():
        check(isinstance(obj.get(key), str) and obj[key].strip(), '缺少 '+key)


def inspect(events, duration, fragment=False):
    """Shared causal rules for planned beats, silent first view and reference coding."""
    facts, minds, open_questions, seen = {}, {}, {}, set()
    changes, issues, watch = [], [], []
    start = 0
    last = 0
    for i, e in enumerate(events, 1):
        end = e['end']
        check(type(end) in (float,int) and start < end <= duration+.08, '事件时间无效')
        words(e, 'action kind')
        kind = e['kind']
        check(kind in ('setup','choice','attempt','effect','reveal','payoff','reaction',
                       'ask','wait','repeat','insert','bridge'), '未知事件类型')
        def flag(code):
            issues.append(dict(at=start, code=code, evidence=e['action']))
        if i==1 and not fragment and kind!='setup':
            flag('缺少开场情境')
        if i == 1 and not fragment and not e.get('want'):
            flag('目标不明')
        if kind=='setup' and i!=1:
            flag('中途重置情境')
        if kind in ('attempt','choice','effect','payoff'):
            if type(e.get('because')) is not int or e['because'] not in seen:
                flag('缺少前因')
        if kind in ('attempt','choice'):
            words(e,'who motive')
            if not e.get('uses'):
                flag('决定缺少依据')
        for key, value in e.get('needs',{}).items():
            if facts.get(key) != value:
                flag('物理条件不成立/'+key)
        for key, value in e.get('uses',{}).items():
            prior = minds.get(e['who'],{}).get(key)
            if prior != value:
                flag(('认知冲突/' if prior is not None else '未经观察/')+key)
        if e.get('question')=='discover':
            words(e,'speaker unknown')
            key=e['unknown']
            if key not in facts:
                flag('问题未关联已建立的事实/'+key)
            elif minds.get(e['speaker'],{}).get(key)==facts[key]:
                flag('提问者已知答案/'+key)
        delta = False
        for key, value in e.get('world',{}).items():
            check(key.strip().casefold() not in ('进展','状态','剧情','progress','state'), '请指明实体和属性')
            check(isinstance(value,str) and value.strip(), '客观状态不能为空')
            if facts.get(key) != value:
                facts[key] = value
                delta = True
        for actor, notice in e.get('notice',{}).items():
            words(notice, 'cue')
            mind = minds.setdefault(actor,{})
            for key, value in notice['learn'].items():
                check(key in facts and isinstance(value,str) and value.strip(), '观察须指向已有事实')
                if value != facts[key] and not notice.get('misread'):
                    flag('误判缺少线索/'+actor)
                if mind.get(key) != value:
                    mind[key] = value
                    delta = True
        for q in e.get('answer',[]):
            if q not in open_questions or not delta:
                flag('揭晓没有新证据/'+q)
            else:
                del open_questions[q]
        for q in e.get('expect',[]):
            check(q and q not in open_questions, '重复悬念')
            open_questions[q] = start
        if kind == 'payoff' and not delta:
            flag('回报没有后果')
        if kind == 'payoff' and (type(e.get('plant')) is not int or e['plant'] not in seen):
            flag('回报没有铺垫')
        if kind == 'wait' and not e.get('play'):
            flag('等待缺少表演或听辨任务')
        if e.get('challenge'):
            c = e['challenge']
            words(c,'mode test')
            check(c['test'] in facts and c['mode'] in ('guess','help','imitate','choose'),'互动对象或方式无效')
            if c['mode']=='help':
                words(c,'who')
            if c['mode']=='guess' and minds.get('viewer',{}).get(c['test']) == facts.get(c['test']):
                flag('判断题答案已知')
            if c['mode']=='help' and minds.get(c.get('who'),{}).get(c['test']) == facts.get(c['test']):
                flag('求助者已经知道答案')
        if delta and kind not in ('ask','wait','repeat','insert','bridge'):
            if start-last > 5:
                watch.append([last,start])
            last = start
            changes.append(i)
        if not open_questions and end < duration-.08 and not fragment and not e.get('anticipation'):
            flag('缺少后续期待')
        if kind in ('setup','choice','attempt','effect','reveal','payoff','reaction') and delta:
            seen.add(i)
        start = end
    check(events and math.isfinite(duration) and abs(start-duration)<=.08, '事件未覆盖全片')
    if duration-last>5:
        watch.append([last,duration])
    if not fragment:
        for q, at in open_questions.items():
            issues.append(dict(at=at,code='悬念未回应',evidence=q))
        if len(changes)<2:
            flag('缺少可见结果')
        if not any(e.get('answer') for e in events):
            flag('没有兑现期待')
    return dict(changes=changes, issues=issues, watch=watch)


def screen(path, record, fragment=False):
    check(record.get('sha256')==digest(path), '观察与视频版本不符')
    seconds=float(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=duration','-of','csv=p=0',str(path)]))
    result=inspect(record['events'],seconds,fragment)
    for item in record.get('findings',[]):
        words(item,'code evidence')
        check(0<=item['at']<seconds,'问题时间越界')
        result['issues'].append(item)
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('movie',type=Path)
    p.add_argument('record',type=Path)
    p.add_argument('--fragment',action='store_true')
    args=p.parse_args()
    report=screen(args.movie,json.loads(args.record.read_text()),args.fragment)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    check(not report['issues'],'存在未解决的创作问题')
