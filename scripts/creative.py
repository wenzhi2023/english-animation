"""Versioned production checks. Observations are made by a reviewer, not inferred here."""
import json
import math
import subprocess
from pathlib import Path

import craft

from narrative import inspect, screen, words
from stage import check, digest, resolve


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def one(items, label):
    found = list(items)
    check(len(found)==1, '须唯一提供 '+label)
    return found[0]


def require_clear(result, holds):
    check(not result['issues'], json.dumps(result['issues'],ensure_ascii=False))
    for a,b in result['watch']:
        check(any(h['from']<=a and h['to']>=b and h.get('evidence','').strip()
                  for h in holds), f'{a:g}–{b:g}s 缺少持续期待、动作或听辨证据')


def recent(root):
    """Return last three distinct earlier episodes, without a second progress database."""
    current = int(load(root/'项目进度.json')['album']['episode'][2:])
    items = {}
    for file in root.parent.glob('*/项目进度.json'):
        if file.parent == root or file.parent.is_symlink():
            continue
        state = load(file)
        ep = state.get('album',{}).get('episode','')
        if ep.startswith('EP') and ep[2:].isdigit() and int(ep[2:])<current:
            items[int(ep[2:])] = ep
    return [items[k] for k in sorted(items,reverse=True)[:3]]


def actors_supported(story):
    participants=set()
    for b in story['beats']:
        e=b.get('flow',{})
        participants.update(e.get('notice',{}))
        participants.add(e.get('who'))
    return set(story['actors']) <= participants


def develop(root, story, version=1):
    d = story.get('development')
    check(isinstance(d,dict) and story.get('direction'), '缺少创作比选或导演设计')
    words(d,'author silent swap language choice')
    ideas=d['ideas']
    for idea in ideas:
        words(idea,'mechanism want obstacle mistake reversal payoff tradeoff')
    check(len({i['mechanism'].strip().casefold() for i in ideas})>=5 and
          len({i['reversal'] for i in ideas})>=5, '至少五种不同机制和转折')
    one((i for i in ideas if i['mechanism']==d['choice']), '选用机制')
    for a in story['actors']:
        words(d['cast'][a], 'want habit blindspot prepare surprise repair')
    check(len({d['cast'][a]['repair'] for a in story['actors']})==len(story['actors']),
          '角色补救方式雷同')
    words(d,'structure ending')
    check(actors_supported(story), '每位演员都要有自己的表演或行动依据')
    for ep in recent(root):
        prev=d['recent'][ep]
        words(prev,'structure ending difference')
        check((prev['structure'],prev['ending'])!=(d['structure'],d['ending']),
              '相邻故事机制和结尾同时重复')
    for ref in d['references']:
        words(ref,'name mechanism difference')
        check(0<=ref['at']<ref['end'],'参考区间错误')
    check(len({r['name'] for r in d['references']})>=2,'比较两条不同参考片')
    events=[]
    actors=set(story['actors'])
    for b in story['beats']:
        e=dict(b['flow'],action=b['action'],end=b['end'])
        check(set(e.get('notice',{})) <= actors|{'viewer'}, '认知主体不在本集')
        if e['kind'] in ('choice','attempt'):
            check(e.get('who') in actors, '决策主体不在本集')
        if b.get('en'):
            words(e,'speechNeed')
            if version==2 and e.get('question')=='discover':
                e['speaker']=b['actor']
        if b['direct'].get('wait'):
            check(e['kind']=='wait' and events and events[-1].get('challenge'), '互动缺少判断依据')
        if b['direct'].get('resolve'):
            check(e.get('answer') and e['kind'] in ('reveal','effect','payoff','choice'),
                  '互动必须改变可见结果')
        events.append(e)
    check(any(e['kind'] in ('attempt','choice') for e in events),'缺少角色决策')
    if story['direction'].get('comedy'):
        check(any(e['kind']=='payoff' for e in events),'缺少喜剧回报')
    if story['type']=='互动游戏型':
        check(story['direction'].get('interactive'), '互动游戏须有真实互动')
    check(any('viewer' in e.get('notice',{}) for e in events), '缺少观众视角')
    check(any(e.get('expect') for e in events), '缺少有回报的期待')
    if version==2:
        craft.develop(story)
    result=inspect(events,events[-1]['end'])
    require_clear(result,d.get('holds',[]))
    for i,e in enumerate(events,1):
        if e.get('kind')=='payoff' or story['beats'][i-1]['direct'].get('resolve'):
            check(i in result['changes'],'回报或互动没有改变任何状态')


def previous(root,state,phase,part=1):
    event=next((e for e in reversed(state['history'])
                if e.get('phase')==phase and e['part']==part),None)
    check(event and event.get('creative')==state['creative'],'缺少已审创作版本')
    files=[]
    for name,h in event['files'].items():
        p=resolve(root,name)
        check(digest(p)==h,'审核源文件变化，请恢复原件或回退对应阶段 '+name)
        files.append(p)
    return files


def source(paths):
    return one((p for p in paths if p.suffix=='.json' and isinstance(load(p),dict)
                and 'beats' in load(p) and 'actors' in load(p)), '故事 JSON')


def ready(root,state):
    previous(root,state,1)
    previous(root,state,2)
    for n in range(1,state['part']):
        previous(root,state,3,n)


def design_check(shot):
    words(shot,'sightline contact continuity risk fallback soundCue')
    check(shot.get('frames') and shot.get('camera'),'缺少动作参考或机位')


def review(root,state,paths):
    from timeline import story
    phase=state['phase']
    if phase==5:
        prior=next(e for e in reversed(state['history']) if e.get('phase')==4)
        check(prior.get('creative')==state['creative'] and prior.get('audited') and
              sorted(digest(p) for p in paths if p.suffix in ('.mp4','.srt'))==
              sorted(prior['audited']), '交付版本未经创作复核')
        return
    src=source(paths if phase==1 else previous(root,state,1))
    data=load(src)
    if phase==1:
        if state['creative']==1:
            check(data['beats'][-1]['end']%15==0,'旧版按整段拍摄')
        develop(root,data,state["creative"])
        from album import story_context
        text=story(story_context(root,state,data),data)
        check(any(p.suffix=='.md' and p.read_text()==text for p in paths),'须送审相同故事生成的方案')
        if state['album'].get('language_mode') == 'story':
            return data['language']
        return
    if phase==2:
        plans=[load(p) for p in paths if p.suffix=='.json']
        shots=one((d for d in plans if isinstance(d,list) and d and 'camera' in d[0]),'机位表')
        configs=[d for d in plans if isinstance(d,dict) and d.get('module')=='video']
        check(len(shots)==len(configs)==math.ceil(data['beats'][-1]['end']/15),'机位或分段数量不符')
        from timeline import shot_line, padding
        if state['creative']==2:
            craft.performance(data,shots)
        for plan in configs:
            info=plan['local_only']
            n=info['part']
            shot=shots[n-1]
            design_check(shot)
            check(info.get('story_sha256')==digest(src) and
                  plan['reference_images'][:len(shot['frames'])]==shot['frames'],'拍摄与剧本或关键帧不符')
            text=resolve(root,plan['prompt_file']).read_text().splitlines()
            start=(n-1)*15
            beats=[b for b in data['beats'] if start<b['end']<=start+15]
            usable=beats[-1]['end']-start
            if state['creative']==2:
                duration=craft.segment_length(usable)
                check(plan['duration']==duration and info.get('usable_seconds',duration)==usable,'拍摄段时长不符')
                if usable<duration:
                    check(text.pop()==padding(usable,duration),'末段余量必须与故事分开')
            check(len(beats)==len(shot['camera']) and len(text)==len(beats)+3 and
                  text[2]==shot_line(shot),'导演正文缺少拍摄约束')
            for i,(b,c,line) in enumerate(zip(beats,shot['camera'],text[3:])):
                if state['creative']==2:
                    check(craft.acting_text(shot,i) in line,'导演正文缺实拍表演要求')
                check(f'秒，{c}。'+b['action'] in line and b.get('en','') in line,'正文漏拍或改变动作')
        return
    if phase==3:
        ready(root,state)
    else:
        previous(root,state,2)
        for n in range(1,state['total']+1):
            previous(root,state,3,n)
    blind=one((p for p in paths if p.name=='初看.json'),'初看.json')
    record=load(blind)
    words(record,'reviewer retell prediction drop sound contrast')
    check(record['reviewer'].strip().casefold()!=data['development']['author'].strip().casefold(),
          '需要未读剧本的独立复核身份')
    movie=one((p for p in paths if p.suffix=='.mp4' and digest(p)==record['sha256']),'初看对应视频')
    check(isinstance(record.get('findings'),list),'列出未解决问题')
    if phase==4:
        check(any('viewer' in e.get('notice',{}) for e in record['events']),'缺少观众视角')
        check(any(e['kind'] in ('choice','attempt') for e in record['events']), '缺少实拍决策依据')
        if data['direction'].get('interactive'):
            check(any(e.get('challenge') for e in record['events']) and
                  any(e['kind']=='wait' for e in record['events']), '漏审实际互动')
        if data['direction'].get('comedy'):
            check(any(e['kind']=='payoff' for e in record['events']), '漏审实际笑点')
    check(any(e.get('notice') for e in record['events']), '未记录任何角色或观众观察')
    require_clear(screen(movie,record,phase==3),record.get('holds',[]))
    comparison=load(one((p for p in paths if p.name=='对照.json'),'对照.json'))
    check(comparison['blind']==digest(blind) and comparison['story']==digest(src),'对照版本不一致')
    words(comparison,'sightline motive payoff interaction sound discrepancy')
    check(comparison.get('unresolved')==[], '仍有创作问题')
    if phase==3:
        if state['creative']==2:
            craft.visible(record,fragment=True)
        jobs=[j for j in state.get('jobs',[]) if j['part']==state['part'] and j.get('status')!='failed']
        check(len(jobs)==1 and jobs[0].get('file'),'缺少本段任务原片')
        raw=resolve(root,jobs[0]['file'])
        movies=[p for p in paths if p.suffix=='.mp4']
        check(len(movies)==len({movie,raw}) and set(movies)=={movie,raw},'请同时提供当前任务原片与实际复核版')
        if movie!=raw:
            check(comparison.get('raw')==digest(raw),'修音对照须注明原片摘要')
            def frames(path):
                return subprocess.check_output(['ffmpeg','-v','error','-xerror','-i',str(path),
                    '-map','0:v:0','-f','framehash','-'])
            check(frames(movie)==frames(raw),'分段修音不能改动画面或时轴')
        return
    from direction import audit
    report=load(one((p for p in paths if p.name=='成片检查.json'),'成片检查.json'))
    check(report['video_sha256']==digest(movie),'须独立复看最终双语版本')
    srt=one((p for p in paths if p.suffix=='.srt'),'字幕')
    obs=load(one((p for p in paths if p.name=='观察.json'),'观察.json'))
    check(obs['sha256']==digest(movie),'观察记录过期')
    obs.update(events=record['events'],findings=record['findings'])
    result=audit(data,obs,movie,srt)
    if state['creative']==2:
        silent=one((p for p in paths if p.name=='无声初看.json'),'无声初看.json')
        check(comparison.get('silent')==digest(silent),'无声初看记录变化')
        craft.check_track(movie,srt,data,record,result['seconds'])
        craft.final(data,record,comparison,load(silent),report['clean_sha256'],result['seconds'])
    check(not result['creative_issues'],'创意复核未通过')
    for note in result['review']:
        check(obs.get('responses',{}).get(note,'').strip(),'逐条处置 '+note)
