"""Offline shot planning and review. No generation, network or stage writes."""
import argparse
import hashlib
import json
import math
from pathlib import Path

WEIGHTS = dict(zip('叙事 镜头 调度 表演 喜剧 物理 英语 声音 剪辑 关键帧 可拍性'.split(),
                   [12,10,10,12,10,12,10,6,6,6,6]))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(p):
    return json.loads(p.read_text(encoding='utf8'))


def validate(story, board):
    beats = story['beats']
    state = board['initial'].copy()
    require(board['brief'].strip() and board['space'].strip() and board['strategy'].strip(), '缺少导演构思')
    for test in board.get('limits',[]):
        require(test['min']<=test['value']<=test['max'],test['name']+' 超出调度范围')
    start = prev = 0
    spoken, notes, rows = [], [], []
    for i, shot in enumerate(board['shots'], 1):
        end = shot['end']
        tag = f'镜{i} '
        require(math.isfinite(end) and start < end <= 15*(start//15+1), tag+'需在段界拆开')
        ids = shot['beats']
        require(ids and ids == list(range(ids[0], ids[-1]+1)) and
                1 <= ids[0] <= ids[-1] <= len(beats) and ids[0] in (prev,prev+1),tag+'节拍不连续')
        prev = ids[-1]
        for k in 'camera focus action sound risk fallback'.split():
            require(shot[k].strip(),tag+k)
        require(shot['risk'] in 'ABCD' and len(shot['risk'])==1,tag+'风险等级')
        require(shot['keys'] and all(k.strip() for k in shot['keys']),tag+'缺关键姿态')
        if shot['risk'] in ('C','D'):
            require(len(shot['keys'])>=2 and shot['fallback']!='—',tag+'缺关键姿态或备用剪法')
        before = state.copy()
        for item, (old,new) in shot['moves'].items():
            require(item in state and state[item]==old and new.strip(),tag+item+'起始归属冲突')
            state[item]=new
        if 'lane' in shot:
            for item, coords in shot['lane'].items():
                require(len(coords)==4 and all(0<=n<=100 for n in coords),tag+item+'坐标')
        for label, points in shot.get('tracks',{}).items():
            t0=start-1
            require(points and points[0][0]==start,tag+label+'缺起点')
            for t,x,y in points:
                require(t0<t<=end and 0<=x<=100 and 0<=y<=100,tag+label+'轨迹冲突')
                t0=t
        lines=[]
        last=start
        for b,t,u in shot['speech']:
            require(type(b) is int and b in ids and last<=t<u<=end,tag+'对白时窗冲突')
            beat=beats[b-1]
            require(beat.get('en') and beat['actor'] in story['actors'],tag+'说话者或台词无效')
            lines.append(f"{t:g}–{u:g}s {beat['actor']} · {beat['en']} / {beat['zh']}")
            spoken.append(b)
            last=u
            if len(beat['en'].split())/(u-t)>3:
                notes.append(tag+'试读后核实语速')
        rows.append(dict(shot,start=start,lines=lines,before=before,after=state.copy()))
        start=end
    require(start and start%15==0 and start==board['duration'] and prev==len(beats),'全片覆盖不完整')
    require(spoken==[i for i,b in enumerate(beats,1) if b.get('en')],'漏句、重句或顺序改变')
    return rows,notes


def render(board, rows):
    plan = ['# 分镜台本',board['brief'],board['space'],board['strategy']]
    for test in board.get('limits',[]):
        plan.append(f"估算 · {test['name']}　{test['min']} ≤ {test['value']} ≤ {test['max']}（设计假设，需实图验证）")
    for i,s in enumerate(rows,1):
        plan.extend([f"## {i:02} · {s['start']:g}–{s['end']:g} 秒 · {s['camera']}",
                     '看点　'+s['focus'], s['action'], *s['lines'], '声音　'+s['sound'],
                     '关键姿态　'+' → '.join(s['keys']),
                     '落点　'+' / '.join(k+'='+v for k,v in s['after'].items()),
                     '风险 '+s['risk']+'　'+s['fallback']])
    return '\n\n'.join(plan)+'\n'


def build(source, design, folder):
    data = read(design)
    require(hashlib.sha256(source.read_bytes()).hexdigest()==data['source'],'剧本版本已改变')
    rows,notes = validate(read(source),data)
    template=Path(__file__).with_name('board.html').read_text(encoding='utf8')
    folder.mkdir(parents=True,exist_ok=False)
    (folder/'board.md').write_text(render(data,rows),encoding='utf8')
    payload=json.dumps(dict(rows=rows,brief=data['brief'],space=data['space'],map=data.get('map',{}),colors=data.get('colors',{}))).replace('<',r'\u003c')
    parts=[]
    timings=[]
    for beat_id,beat in enumerate(read(source)['beats'],1):
        shots=[i for i,r in enumerate(rows,1) if beat_id in r['beats']]
        timings.append(dict(beat=beat_id,original_end=beat['end'],shots=shots,
                            windows=[w[1:] for r in rows for w in r['speech'] if w[0]==beat_id]))
    (folder/'timing.json').write_text(json.dumps(timings,indent=2),encoding='utf8')
    if data['duration'] != timings[-1]['original_end']:
        notes.append('导演时长与剧本不同，仅供预演，送拍前须用新时轴重新审核。')
    for offset in range(0,int(data['duration']),15):
        group=[s for s in rows if offset<=s['start']<offset+15]
        parts.append(dict(start=offset, before=group[0]['before'], after=group[-1]['after'],
                          cues=[dict(start=s['start']-offset,end=s['end']-offset,
                                     camera=s['camera'],action=s['action'],speech=s['lines'],
                                     sound=s['sound'],keys=s['keys'],fallback=s['fallback']) for s in group],
                          cameras=[s['camera'] for s in group],
                          risks=[s['focus'] for s in group if s['risk'] in ('C','D')],
                          beats=[s['beats'] for s in group]))
    (folder/'units.json').write_text(json.dumps(parts,ensure_ascii=False,indent=2),encoding='utf8')
    (folder/'index.html').write_text(template.replace('/*DATA*/',payload),encoding='utf8')
    print(len(rows),'镜',data['duration']//15,'段',notes)


def score(ballot):
    require(ballot.keys()==WEIGHTS.keys() and all(type(ballot[k]) is int and
            0<=ballot[k]<=v for k,v in WEIGHTS.items()),'评分项目或分值错误')
    return sum(ballot.values())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('story',type=Path)
    p.add_argument('design',type=Path)
    p.add_argument('folder',type=Path)
    a=p.parse_args()
    build(a.story,a.design,a.folder)
