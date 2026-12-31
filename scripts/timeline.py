"""Build review copy and segment plans from agent-authored story beats."""
import argparse
import json
import math
import os
import re
from pathlib import Path

import craft
from album import verify, story_context
from direction import direction, validate_direction
from dialogue import validate
from preflight import check_plan
from stage import check, digest, resolve


def write(path, text):
    with path.open('x', encoding='utf-8') as f:
        f.write(text)


def performance(beat):
    keys = ('emotion', 'reaction', 'change')
    if not any(k in beat for k in keys):
        return ''
    parts = []
    for k, label in zip(keys, ('情绪', '反应', '新情况')):
        value = beat.get(k)
        check(isinstance(value, str) and value.strip() and not re.search('[“”"|\n]', value),
              '表演须含无对白的 emotion、reaction、change')
        parts.append(label + ' ' + value.strip())
    return '。' + '，'.join(parts)


def story(context, data):
    notes = validate_direction(data)
    actors = data['actors']
    check(1 <= len(actors) <= 3 and len(set(actors)) == len(actors)
          and set(actors) <= context['cast'].keys(), '核对本集演员')
    check(data['scene'] in context['scenes'] and data['type'] in context['types'], '场景或类型不属于专辑')
    names = {a:context['cast'][a]['名字'] for a in actors}
    focus = '、'.join(context['words'])+' · '+context['sentence']
    if context.get('language_mode') == 'story':
        focus = context['frame'] + ' · ' + focus
    lines = [f"# {context['episode']} · {data['title']}", '',
             f"{context['age']} · {context['level']} · {data['type']} · {Path(data['scene']).stem}",
             '', focus, '',
             ' / '.join(f'{name}（{a}）' for a,name in names.items()), '', data['idea'], '',
             '| 秒 | 动作与声音 | 角色 | 英文 | 中文 |','|---|---|---|---|---|']
    if 'format_report' in context:
        lines[2:2] = [*context['format_report']['review'], '']
    start = 0
    spoken = []
    for beat in data['beats']:
        end = beat['end']
        check(type(end) in (int,float) and start<end<=15*(start//15+1) and beat['action'].strip(),
              '每段按十五秒切分，动作须有时长')
        actor, en, zh = (beat.get(k,'').strip() for k in ('actor','en','zh'))
        check((actor in names and en and zh) or not (actor or en or zh), '对白须含演员及双语')
        check(not re.search('[“”\n]',en), '每条只填一句原文')
        if en:
            spoken.append(en)
        lines.append(f"| {start}–{end} | {beat['action']}{performance(beat)}{direction(beat)} | {names.get(actor,'—')} | {en} | {zh} |")
        start = end
    check(start and context['sentence'] in spoken, '核对分段总长与原句')
    for word in context['words']:
        check(re.search(r'(?<![a-z])'+re.escape(word)+r'(?![a-z])',' '.join(spoken),re.I),
              '对白缺少 '+word)
    return '\n'.join(lines+['',data['notes'],*notes,''])


def padding(end, duration):
    return f'{end}–{duration}秒，剪辑余量，保持末姿和自然呼吸，不增加动作、对白或新声源。'


def shot_line(shot):
    return '视线 '+shot['sightline']+'。接触 '+shot['contact']+'。衔接 '+shot['continuity']+'。声音线索 '+shot['soundCue']


def build(root, source, dest, design=None):
    root = Path(root).resolve()
    state = json.loads((root/'项目进度.json').read_text())
    check(state.get('version')==4 and state['phase']==(2 if design else 1), '请核对 V4 阶段')
    verify(root,state)
    src = resolve(root,source)
    data = json.loads(src.read_text())
    context = story_context(root, state, data)
    if state.get('creative'):
        from creative import develop, design_check
        if not design:
            develop(root,data,state["creative"])
    if state.get('creative')!=2:
        check(data['beats'][-1]['end']%15==0,'旧版按整段拍摄')
    copy = story(context,data)
    out = (root/dest).resolve()
    check(out.is_relative_to(root) and not out.exists(), '请使用剧集内新版本目录')
    if not design:
        out.mkdir(parents=True)
        write(out/'创作方案.md',copy)
        validate([out/'创作方案.md'])
        return
    files = state['history']
    previous = next(e['files'] for e in reversed(files) if e.get('phase')==1)
    check(previous.get(src.relative_to(root).as_posix())==digest(src) and
          any(k.endswith('.md') and resolve(root,k).read_text()==copy and digest(resolve(root,k))==v
              for k,v in previous.items()), '须使用同批审核的故事数据和创作方案')
    shots = json.loads(resolve(root,design).read_text())
    if state.get('creative')==2:
        craft.performance(data,shots)
    check(len(shots)==math.ceil(data['beats'][-1]['end']/15), '分段数量错误')
    out.mkdir(parents=True)
    actors = data['actors']
    cast = context['cast']
    def rel(p):
        return os.path.relpath(p,root)
    def asset(p):
        return rel(root.parent.parent/p)
    start = 0
    index = 0
    for part, shot in enumerate(shots,1):
        offset = 15*(part-1)
        frames = [rel(resolve(root,f)) for f in shot['frames']]
        check(frames and all(Path(f).suffix.lower() in ('.png','.jpeg','.jpg') for f in frames),
              '请提供独立彩色关键帧')
        images = frames+[asset(data['scene'])]+[asset(cast[a]['四视图']) for a in actors]
        audio = [asset(cast[a]['标准音频']) for a in actors]
        local = dict(part=part,sha256={p:digest(root/p) for p in images+audio})
        labels = [f'图{i+1}为动作参考' for i in range(len(frames))]
        labels.append(f'图{len(frames)+1}为场景')
        for i,a in enumerate(actors,1):
            labels.append(f"图{len(frames)+1+i}为{cast[a]['名字']}，音频{i}仅供该角色")
        if part>1:
            tail = rel(out/f'{part:02}-尾帧.png')
            images.append(tail)
            local['previous_tail'] = tail
            labels.append(f'图{len(images)}为上段末帧，承接状态')
        lines = ['。'.join(labels)+'。','单画面，无文字，无字幕。参考录音只用于辨认音色，禁止播放参考录音或复读样音台词。仅念下列中文双引号内的英文，每处一次。无对白时闭嘴，仅保留环境声。仅说话者动嘴，逐词完整读出，保持道具和站位连续。']
        if state.get('creative')==2:
            lines[1]=lines[1].replace('仅保留环境声','保留环境、动作和自然呼吸声，不加旁白或配乐')
        if state.get('creative'):
            design_check(shot)
            local['story_sha256']=digest(src)
            lines.append(shot_line(shot))
        first = index
        while start<offset+15 and index<len(data['beats']):
            beat = data['beats'][index]
            check(index-first < len(shot['camera']), '缺少机位')
            camera = shot['camera'][index-first]
            voice = '无对白'
            if beat.get('actor'):
                voice = cast[beat['actor']]['名字']+'说“'+beat['en']+'”'
            acting = craft.acting_text(shot,index-first) if state.get('creative')==2 else ''
            lines.append(f"{start-offset}–{beat['end']-offset}秒，{camera}。{beat['action']}{performance(beat)}{direction(beat)}{acting}。{voice}")
            start = beat['end']
            index += 1
        check(len(shot['camera'])==index-first,'请逐条安排机位')
        duration=craft.segment_length(start-offset) if state.get('creative')==2 else 15
        if start<offset+duration:
            local['usable_seconds']=start-offset
            lines.append(padding(start-offset,duration))
        prompt = out/f'{part:02}.txt'
        write(prompt,'\n'.join(lines)+'\n')
        plan = dict(module='video',task_type='reference_to_video',duration=duration,aspect_ratio='16:9',
                    generation_mode=shot.get('mode','fast'),reference_images=images,reference_audios=audio,
                    prompt_file=rel(prompt),local_only=local)
        config = out/f'{part:02}.json'
        write(config,json.dumps(plan,ensure_ascii=False,indent=2))
        check_plan(root,config)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('episode','story','dest','--design'):
        parser.add_argument(arg)
    args=parser.parse_args()
    build(args.episode,args.story,args.dest,args.design)
