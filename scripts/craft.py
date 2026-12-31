"""Evidence checks for new V4 episodes. Human observations are inputs, never inferred."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

from inspect_video import run, subtitle_windows
from narrative import words
from review import assess
from stage import check, digest


def silent_text(story):
    return ''.join(f"{i}. {b['action'].strip()}\n" for i,b in enumerate(story['beats'],1))


def action_hash(story):
    return hashlib.sha256(silent_text(story).encode()).hexdigest()


def independent(record, story, expected):
    words(record,'reviewer goal obstacle result')
    check(record['reviewer'].strip().casefold()!=story['development']['author'].strip().casefold(),
          '无声复述须由未读剧本的独立评审完成')
    check(record.get('sha256')==expected,'无声复述版本不符')
    check(record.get('unclear')==[], '无声复述仍有歧义，先改动作再盲看')


def develop(story):
    d=story['development']
    beats=story['beats']
    words(d.get('mix',{}),'space movement emotion music restraint')
    independent(d.get('silentRead',{}),story,action_hash(story))
    for actor in story['actors']:
        profile=d['cast'][actor]
        words(profile,'resistance swapLoss')
        i=profile.get('turn')
        check(type(i) is int and 1<=i<=len(beats),'角色缺关键行动拍 '+actor)
        e=beats[i-1]['flow']
        check(e.get('who')==actor and e['kind'] in ('choice','attempt','reaction','effect','payoff'),
              '角色关键行动与事件不符 '+actor)
    for ref in d['references']:
        words(ref,'function keep cost')
    seen=set()
    for b in beats:
        if not b.get('en'):
            continue
        e=b['flow']
        words(e,'visualCue')
        pair=(re.sub(r'\W+','',b['en'].casefold()),e['visualCue'].strip())
        check(pair not in seen,'复练须有新的画面证据')
        seen.add(pair)
        if b['en'].strip().endswith('?'):
            check(e.get('question') in ('discover','invite','confirm','play'),'问句缺少交流目的')
            if e['question']=='discover':
                words(e,'unknown')
            else:
                words(e,'listenerTask')
    check(any(b['flow']['kind'] in ('payoff','reveal','effect') for b in beats),'缺少可见结果')


def segment_length(usable):
    check(0<usable<=15,'有效拍摄时长越界')
    return next(size for size in (5,10,15) if size>=usable)


def performance(data, shots):
    for part,shot in enumerate(shots):
        beats=[b for b in data['beats'] if 15*part<b['end']<=15*(part+1)]
        check(len(shot['camera'])==len(beats),'逐拍安排机位')
        acting=shot.get('acting',[])
        check(len(acting)==len(beats),'逐拍补齐视线、动作落点和反应')
        for row in acting:
            words(row,'eyes landing response')
        for i in range(1,len(beats)):
            if shot['camera'][i]==shot['camera'][i-1]:
                check(acting[i]!=acting[i-1],'同机位没有新表演')


def acting_text(shot, i):
    row=shot['acting'][i]
    return f"。看向{row['eyes']}，落点{row['landing']}，反应{row['response']}"


def moment(value, length):
    return type(value) in (int,float) and 0<=value<length


def visible(record, fragment=False):
    events=record['events']
    duration=events[-1]['end']
    for i,e in enumerate(events):
        if e['kind']!='payoff':
            continue
        proof=e.get('visible',{})
        words(proof,'cause contact consequence reaction')
        times=[proof.get(k) for k in ('before','hit','after')]
        check(all(moment(t,duration) for t in times) and times[0]<times[1]<times[2]
              and (events[i-1]['end'] if i else 0)<=times[1]<e['end'],'回报缺少先后可见的动作与反应')
        check(proof.get('clear') is True and proof['consequence'].strip()!=proof['contact'].strip(),
              '动作落点或后果不清楚')
    if not fragment:
        check(any(e['kind'] in ('effect','reveal','payoff') for e in events),'无可见结果')


def editorial(story, record, seconds):
    ballot=record.get('editorial',{})
    check(isinstance(ballot,dict) and ballot.get('issues')==[], '终剪缺少编辑评审或尚有未解决问题')
    try:
        covered=assess(ballot,dict(sha256=record['sha256'], duration=seconds))
    except (ValueError,KeyError,TypeError,AttributeError) as error:
        raise SystemExit(f'核对终剪评分和时间证据 {error}') from error
    core=set('因果 表演 物理 英语 声音 结尾'.split())
    if story['direction'].get('comedy'):
        core.add('喜剧')
    if story['direction'].get('interactive'):
        core.add('参与')
    check(core<=covered,'缺少关键评审 '+str(sorted(core-covered)))
    for key in core:
        check(ballot['scores'][key]>5, key+' 仍有主要障碍，重剪或改稿')


def compare(story, comparison, length):
    refs={r['name']:r for r in story['development']['references']}
    rows=comparison.get('benchmarks',[])
    check(len(rows)>=2 and len({r['name'] for r in rows})==len(rows),'须比较两条不同原片')
    for r in rows:
        ref=refs.get(r['name'])
        check(ref and ref['at']<=r['refAt']<ref['end'] and moment(r['at'],length),'对照时间或片源不符')
        words(r,'observed gap decision cost')
        check(r.get('status') in ('fixed','intentional'),'参考差距尚未处理')
        if r['status']=='fixed':
            words(r,'recheck')
        else:
            words(r,'benefit')


def final(story, record, comparison, silent, clean_hash, seconds):
    independent(silent,story,clean_hash)
    check(silent['reviewer'].strip().casefold()!=record['reviewer'].strip().casefold(),
          '无声初看与有声复核须独立')
    check(abs(record['events'][-1]['end']-seconds)<=.08,'终剪时轴不符')
    visible(record)
    editorial(story,record,seconds)
    planned=[i for i,b in enumerate(story['beats'],1) if b['flow']['kind']=='payoff']
    actual=[i for i,e in enumerate(record['events'],1) if e['kind']=='payoff']
    links=comparison.get('payoffs',[])
    check([p['beat'] for p in links]==planned and [p['event'] for p in links]==actual,
          '逐一对齐计划和实拍回报')
    observations=silent.get('moments',[])
    check(observations and all(moment(m.get('at'),seconds) for m in observations),'缺无声观察时间')
    for m in observations:
        words(m,'action result')
    used=set()
    for p in links:
        i=p.get('moment')
        check(type(i) is int and 1<=i<=len(observations) and i not in used,'回报缺对应无声观察')
        used.add(i)
        proof=record['events'][p['event']-1]['visible']
        check(proof['hit']<=observations[i-1]['at']<=proof['after']+.25 and p.get('matches') is True,
              '无声初看未认出回报或时间不符')
    mix=record.get('mix',{})
    layers=('space','movement','emotion','music','speech')
    for layer in layers:
        cue=mix.get(layer,{})
        words(cue,'heard purpose')
        check(moment(cue.get('at'),seconds) and cue.get('clear') is True,'声音未听验或遮挡 '+layer)
    check(len({(mix[k]['at'],mix[k]['heard']) for k in layers})>1,'请逐层实际听辨声音')
    words(comparison,'cutReason lastAction')
    check(moment(comparison.get('lastAt'),seconds),'末次有效动作时间错误')
    if seconds-comparison['lastAt']>2:
        words(comparison,'tailReason')
    compare(story,comparison,seconds)


def quiet_intervals(movie):
    log=run('ffmpeg','-nostdin','-hide_banner','-nostats','-i',movie,'-map','0:a:0',
            '-af','silencedetect=noise=-45dB:d=1.5','-f','null','-')
    starts=re.findall(r'silence_start: ([-.0-9e+]+)',log)
    ends=re.findall(r'silence_end: ([-.0-9e+]+)',log)
    check(len(starts)==len(ends),'静音分析不完整')
    return [(float(a),float(b)) for a,b in zip(starts,ends)]


def check_track(movie,srt,story,record,seconds):
    for start,end in quiet_intervals(movie):
        check(any(start<=q['at']<end and q.get('purpose','').strip()
                  for q in record.get('quiet',[])),f'{start:g}–{end:g}s 低电平，请复听并说明留白')
    cues=subtitle_windows(srt.read_text(encoding='utf-8-sig'),seconds)
    lines=[b for b in story['beats'] if b.get('en')]
    check(len(lines)==len(cues),'字幕条数与对白不同')
    for line,cue in zip(lines,cues):
        if line['flow'].get('question')!='discover':
            continue
        key=line['flow']['unknown']
        who=line['actor']
        facts,mind={},{}
        for event in record['events']:
            if event['end']>cue['start']:
                break
            facts.update(event.get('world',{}))
            mind.update(event.get('notice',{}).get(who,{}).get('learn',{}))
        check(key in facts,f"{cue['start']:g}s 未观察到提问所需事实 {key}")
        check(mind.get(key)!=facts[key],f"{cue['start']:g}s 实拍提问者已知答案 {key}")


def prepare(source, folder):
    folder.mkdir(parents=True,exist_ok=False)
    if source.suffix.lower()=='.json':
        text=silent_text(json.loads(source.read_text(encoding='utf-8-sig')))
        (folder/'actions.txt').write_bytes(text.encode())
        return digest(folder/'actions.txt')
    check(source.suffix.lower()=='.mp4','需故事 JSON 或无字幕 MP4')
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-i',source,'-map','0:v:0',
                    '-c:v','copy','-map_metadata','-1','-map_chapters','-1','-an',folder/'silent.mp4'],check=True)
    return digest(source)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    print(prepare(args.source,args.folder))
    if args.source.suffix.lower()=='.mp4':
        print('低电平区间（秒）', quiet_intervals(args.source))
