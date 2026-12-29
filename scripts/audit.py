"""Offline V4 raw-take triage and pre-delivery regression checks. No task submission."""
import argparse
import json
import wave
from pathlib import Path

import numpy as np

from repair import captions, reviewed
from speech_check import (HZ, Transcriber, Voices, decode, discrepancies, matches, samples,
                          subtract, voice_warning)
from stage import check, digest, resolve
from sync_check import inspect
from visual_check import compare, frames, caption_masks


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


def references(root, state, story):
    album=root.parent.parent
    check(digest(album/'角色库/角色.json')==state['album']['cast_sha256'],'演员版本已变')
    refs={}
    for actor in story['actors']:
        path=resolve(album,state['album']['cast'][actor]['标准音频'])
        check(path.is_relative_to(album/'角色库'),'样音路径异常')
        refs[actor]=decode(path)
    return refs


def raw_audit(root, paths, story, refs, model, dest, start_part=1, voices=None):
    results=[]
    clips={}
    lines=[b for b in story['beats'] if b.get('en')]
    for part,path in enumerate(paths,start_part):
        audio=decode(path)
        clips[part]=audio
        heard=model(audio)
        spoken=' '.join(w['text'] for w in heard)
        target=' '.join(b['en'] for b in lines if 15*(part-1)<b['end']<=15*part)
        hits={actor:spans for actor,x in refs.items() if (spans:=samples(audio,x))}
        if hits:
            y=subtract(audio,refs,hits)
            with wave.open(str(dest/f'{part:02}-抑制试听.wav'),'wb') as f:
                f.setparams((1,2,HZ,0,'NONE',''))
                f.writeframes((y*32767).astype('<i2').tobytes())
        results.append(dict(part=part,file=str(path.relative_to(root)),sha256=digest(path),expected=target,
                            heard=spoken,differences=discrepancies(target,spoken),reference_hits=hits,words=heard))
    proposals=[]
    for n,line in enumerate(lines,1):
        options=[]
        for r in results:
            for item in matches(line['en'],r['words'],standalone=True):
                copied=any(item['start']<end and item['end']>start
                           for spans in r['reference_hits'].values() for start,end,_,_ in spans)
                x=clips[r['part']][round(item['start']*HZ):round(item['end']*HZ)]
                scores=voices.scores(x) if voices and len(x)>=HZ*.25 else {}
                doubtful=not scores or voice_warning(scores,line['actor'])
                options.append(dict(part=r['part'],sample_overlap=copied,scores=scores,
                                    voice_review=doubtful,**item))
        options.sort(key=lambda o:(o['sample_overlap'],o['voice_review'],-o['confidence']))
        policy='核对样音或补录'
        if options and not options[0]['sample_overlap']:
            policy='先复核声线' if options[0]['voice_review'] else '检查原声'
        proposals.append(dict(line=n,actor=line['actor'],text=line['en'],policy=policy,candidates=options))
    save(dest/'原片检查.json',dict(takes=results,choices=proposals))
    return results


def verify_srt(actual, cues, fps, total):
    expected='\n'.join(block for _,_,block in captions(cues,fps,total))
    return actual.replace('\r\n','\n').strip()==expected.strip()


def final_audit(root,plan,video,clean,srt,boxes,model,voices,dest):
    _,total,cues=reviewed(root,plan)
    fps=plan['fps']
    report=dict(video_sha256=digest(video),clean_sha256=digest(clean),srt_sha256=digest(srt),
                frames=total,lines=[],flags=[])
    flags=report['flags']
    if not verify_srt(srt.read_text(encoding='utf-8-sig'),cues,fps,total):
        flags.append('字幕文本或时码不符')
    for path,name in ((video,'双语'),(clean,'无字幕')):
        try:
            inspect(root,plan,path,dest/name)
        except SystemExit as error:
            flags.append(f'{name} {error}')
    visual=compare(frames(clean),frames(video),fps,total,cues,boxes,caption_masks(plan,cues,total))
    report['visual']=visual
    flags.extend(k for k,v in visual.items() if k!='mouth_range' and v)
    audio=decode(video)
    clean_audio=decode(clean)
    if len(audio)!=len(clean_audio) or np.max(np.abs(audio-clean_audio))>.001:
        flags.append('两版音轨不一致')
    transcript=model(audio)
    expected=' '.join(line['en'] for _,_,line,_ in cues)
    heard=' '.join(w['text'] for w in transcript)
    diff=discrepancies(expected,heard)
    report.update(transcript=transcript,differences=diff)
    if diff:
        flags.append('转写差异需试听')
    for a,b,line,cue in cues:
        scores=voices.scores(audio[round(a*HZ/fps):round(b*HZ/fps)])
        risks=[]
        if voice_warning(scores,line['actor']):
            risks.append('音色相似度需复听')
        alternatives=matches(line['en'],transcript)
        matched=[o for o in alternatives if o['end']>=a/fps and o['start']<=b/fps and
                 abs(o['end']-b/fps)<.65 and o['confidence']>=.5]
        if not matched:
            risks.append('词句缺失、置信度不足或落点异常')
        flags.extend(f"第{cue['line']}句 {note}" for note in risks)
        report['lines'].append(dict(line=cue['line'],actor=line['actor'],text=line['en'],
                                    sync=cue['sync'],scores=scores,review=risks))
    save(dest/'成片检查.json',report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('episode',type=Path)
    parser.add_argument('dest')
    parser.add_argument('--asr',type=Path,required=True)
    parser.add_argument('--raw',nargs='+')
    parser.add_argument('--part',type=int,default=1)
    parser.add_argument('--plan')
    parser.add_argument('--video')
    parser.add_argument('--clean')
    parser.add_argument('--srt')
    parser.add_argument('--boxes')
    parser.add_argument('--voices',type=Path)
    args=parser.parse_args()
    root=args.episode.resolve()
    state=read(root/'项目进度.json')
    check(state.get('version')==4 and state['phase']>=3,'需 V4 已审核的故事')
    approved=next(e['files'] for e in reversed(state['history']) if e.get('phase')==1)
    stories=[k for k in approved if k.endswith('.json') and 'beats' in read(resolve(root,k))]
    check(len(stories)==1 and approved[stories[0]]==digest(resolve(root,stories[0])),'核对已批准故事')
    story=read(resolve(root,stories[0]))
    refs=references(root,state,story)
    check(args.raw or args.video,'指定原片或双语版')
    if args.video:
        check(all((args.clean,args.srt,args.plan,args.voices)),'成片需无字幕版、字幕、剪辑表及音色模型')
    if args.raw:
        check(1<=args.part and args.part+len(args.raw)-1<=state['total'],'原片分段范围错误')
    dest=(root/args.dest).resolve()
    check(dest.is_relative_to(root/'临时素材') and not dest.exists(),'需临时区新目录')
    dest.mkdir(parents=True)
    model=Transcriber(args.asr)
    voices=Voices(args.voices,refs) if args.voices else None
    warnings=[]
    if args.raw:
        results=raw_audit(root,[resolve(root,n) for n in args.raw],story,refs,model,dest,args.part,voices)
        for r in results:
            print('原片',r['part'],'转写差异',len(r['differences']),'样音匹配',list(r['reference_hits']))
            if r['differences'] or r['reference_hits']:
                warnings.append(r['part'])
    if args.video:
        plan=read(resolve(root,args.plan))
        boxes=read(resolve(root,args.boxes)) if args.boxes else {}
        report=final_audit(root,plan,resolve(root,args.video),resolve(root,args.clean),
                           resolve(root,args.srt),boxes,model,voices,dest)
        print('成片',report['frames'],'帧',len(report['lines']),'句，待复核',report['flags'])
        check(not report['flags'],'成片存在待复核项，禁止静默通过')
    if warnings:
        print('以下原片不可直接使用，检查原片报告',warnings)
        check(args.video,'原片需修复')


if __name__=='__main__':
    main()
