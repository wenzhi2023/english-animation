"""Render reviewed, frame-addressed cuts and replacement speech on one clock."""
import argparse
import json
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from dialogue import validate
from opening import validate as opening
from stage import check, digest, resolve

RATE = 48000


def run(*args):
    return subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror',*map(str,args)])


def clock(frame, fps):
    secs, ms = divmod(round(frame*1000/fps),1000)
    return f'{secs//3600:02}:{secs//60%60:02}:{secs%60:02},{ms:03}'


def schedule(plan, story):
    fps = plan['fps']
    check(type(fps) is int and fps in (24,25,30), '需要整数帧率')
    lines = [b for b in story['beats'] if b.get('en')]
    cues, starts = [], []
    cursor = 0
    for cut in plan['cuts']:
        starts.append(cursor)
        lo, hi = cut['source']
        length = cut.get('frames',hi-lo)
        check(0<=lo<hi and 0<length and all(type(i)==int for i in (length,lo,hi)), '镜头帧号错误')
        for cue in cut.get('speech',[]):
            start, end = cue['window']
            check(type(start) is int and type(end) is int and 0<=start<end<=length and (not cues or cursor+start>=cues[-1][1]), '对白重叠或越界')
            check(len(cues)<len(lines) and cue['line']==len(cues)+1,'对白顺序不符')
            line = lines[len(cues)]
            check(line['actor']==cue['actor'] and cue['sync'] in ('mouth','insert'), '核对说话人和口型策略')
            cues.append((cursor+start,cursor+end,line,cue))
        cursor += length
    check(len(cues)==len(lines)>0,'对白缺失')
    return starts,cursor,cues


def speech(path, cue, count):
    a,b=cue['trim']
    check(0<=a<b, '录音入出点错误')
    tempo=(b-a)*RATE/count
    check(.78<=tempo<=1.25,'需要重新选口型区间或重配第 '+str(cue['line'])+' 句')
    raw=run('-i',path,'-vn','-af',f'atrim=start={a}:end={b},asetpts=PTS-STARTPTS,highpass=f=85,atempo={tempo}',
            '-ac',1,'-ar',RATE,'-f','f32le','-')
    x=np.frombuffer(raw,dtype='<f4').copy()
    check(abs(len(x)-count)<RATE*.06, '录音长度异常')
    x=np.pad(x[:count],(0,max(0,count-len(x))))
    active=x[np.abs(x)>.006]
    check(len(active)>RATE*.025,'对白无有效声音')
    x*=min(.83/max(abs(x)),.15/np.sqrt(np.mean(active**2)))
    ramp=np.linspace(0,1,min(len(x)//3,480))
    x[:len(ramp)]*=ramp
    x[-len(ramp):]*=ramp[::-1]
    return x


def mix(root,plan,starts,frames,cues,out):
    unit=RATE//plan['fps']
    track=np.zeros(frames*unit)
    if plan.get('bubbles'):
        # Underwater ambience and short contact effects, no music.
        rng=np.random.default_rng(9)
        water=np.convolve(rng.normal(size=len(track)),np.ones(32)/32,mode='same')
        track+=.009*water
        for cut,frame,hz,gain in plan['bubbles']:
            check(0<=cut<len(starts) and 0<=frame<(starts+[frames])[cut+1]-starts[cut]
                  and 0<hz<RATE/2 and 0<=gain<=1, '音效位置或参数越界')
            pos=(starts[cut]+frame)*unit
            t=np.arange(min(int(.21*RATE),len(track)-pos))/RATE
            track[pos:pos+len(t)]+=gain*np.sin(2*math.pi*hz*(t+3*t*t))*np.exp(-25*t)*np.minimum(1,600*t)
    for start,end,line,cue in cues:
        track[start*unit:end*unit]+=speech(resolve(root,cue['audio']),cue,(end-start)*unit)
    check(np.max(np.abs(track))<.99,'音轨削波')
    with wave.open(str(out),'wb') as w:
        w.setparams((1,2,RATE,0,'NONE',''))
        w.writeframes((track*32767).astype('<i2').tobytes())


def card(line,plan,path,center):
    width,height=plan['size']
    img=Image.new('RGBA',(width,height//4))
    pen=ImageDraw.Draw(img)
    for key,frac,y,color in [('en',.061,.142,'#fff5b8'),('zh',.044,.079,'white')]:
        font=ImageFont.truetype(plan['fonts'][key],round(height*frac))
        text=line[key]
        check(font.getlength(text)<width*.94,'字幕超宽，请调整字体')
        check(font.getlength(text)/2+8 < width*min(center,1-center), "字幕越界")
        pen.text((round(width*center),img.height-round(y*height)),text,font=font,anchor='mm',
                 fill=color,stroke_width=round(height*.005),stroke_fill='#102f47')
    img.save(path)


def captions(cues, fps, total):
    for i,(a,b,line,cue) in enumerate(cues):
        next_start=cues[i+1][0] if i+1<len(cues) else total
        stop=b if cue.get('hard_end') else min(max(b+2,a+fps),next_start)
        check(a<stop<=next_start,'字幕越界')
        yield a,stop,f"{i+1}\n{clock(a,fps)} --> {clock(stop,fps)}\n{line['en']}\n{line['zh']}\n"


def reviewed(root,plan):
    state=json.loads((root/'项目进度.json').read_text())
    check(state.get('version')==4 and state['phase'] in (4,5,6),'仅用于 V4 剪辑和验收')
    src=resolve(root,plan['story'])
    approved=next(e['files'] for e in reversed(state['history']) if e.get('phase')==1)
    check(approved.get(plan['story'])==digest(src),'故事与审核版本不符')
    result=schedule(plan,json.loads(src.read_text()))
    for name,sha in plan['hashes'].items():
        check(digest(resolve(root,name))==sha,'素材变化 '+name)
    check(all(c['audio'] in plan['hashes'] for _,_,_,c in result[2]),'音频缺少摘要')
    check(all(s in plan['hashes'] for s in plan['sources']), '视频缺少摘要')
    return result


def render(root,plan,destination):
    root=Path(root).resolve()
    state=json.loads((root/'项目进度.json').read_text())
    check(state.get('version')==4 and state['phase'] in (4,5),'仅用于 V4 剪辑和验收')
    starts,total,cues=reviewed(root,plan)
    dest=(root/destination).resolve()
    check(dest.is_relative_to(root/'临时素材') and not dest.exists(),'请使用临时素材下的新版本')
    dest.mkdir(parents=True)
    fps=plan['fps']
    width,height=plan['size']
    sources=plan['sources']
    args=[]
    for name in sources:
        check(name in plan['hashes'],'视频缺少摘要')
        path=resolve(root,name)
        meta=probe(path)[0]
        for cut in plan['cuts']:
            if cut['video']==sources.index(name):
                x,y,w,h=cut['crop']
                check(cut['source'][1]<=int(meta['nb_frames']) and x+w<=meta['width'] and y+h<=meta['height'], '素材取段或裁切越界')
        check(meta['avg_frame_rate']==f'{fps}/1','源帧率不符')
        args+=['-i',path]
    filters=[]
    for i,c in enumerate(plan['cuts']):
        lo,hi=c['source']
        length=c.get('frames',hi-lo)
        x,y,w,h=c['crop']
        check(0<=c['video']<len(sources) and min(x,y)>=0 and min(w,h)>0,'源或裁切范围异常')
        filters.append(f"[{c['video']}:v]trim=start_frame={lo}:end_frame={hi},crop={w}:{h}:{x}:{y},"
                       f"scale={width}:{height}:flags=lanczos,setsar=1,setpts=(PTS-STARTPTS)*{length}/{hi-lo},"
                       f"fps={fps},tpad=stop=2:stop_mode=clone,trim=end_frame={length},setpts=N/{fps}/TB[v{i}]")
    filters.append(''.join(f'[v{i}]' for i in range(len(plan['cuts'])))+f"concat=n={len(plan['cuts'])}:v=1:a=0[v]")
    clean=dest/'无字幕.mp4'
    final=dest/'双语.mp4'
    subs=dest/'双语.srt'
    enc=['-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart']
    with tempfile.TemporaryDirectory() as tmp:
        wav=Path(tmp)/'mix.wav'
        mix(root,plan,starts,total,cues,wav)
        args2=['-i',clean]
        overlays=[]
        blocks=[]
        blocks_iter=iter(captions(cues,fps,total))
        for i,(a,b,line,cue) in enumerate(cues,1):
            png=Path(tmp)/f'{i}.png'
            card(line,plan,png,cue.get("center",.5))
            args2+=['-i',png]
            _,stop,block=next(blocks_iter)
            blocks.append(block)
            inp='0:v' if i==1 else f's{i-1}'
            overlays.append(f"[{inp}][{i}:v]overlay=0:H-h:enable='between(n,{a},{stop-1})'[s{i}]")
        subs.write_text('\n'.join(blocks))
        validate([subs])
        run(*args,'-i',wav,'-filter_complex',';'.join(filters),'-map','[v]','-map',f'{len(sources)}:a',
            *enc,'-c:a','aac','-b:a','160k',clean)
        run(*args2,'-filter_complex',';'.join(overlays),'-map',f'[s{len(cues)}]','-map','0:a',*enc,'-c:a','copy',final)
    opening([clean,final])
    for path in (clean,final):
        v,a=probe(path)
        check(int(v['nb_frames'])==total and abs(float(a['duration'])-total/fps)<1/fps,'时间轴偏差')
        run('-i',path,'-f','null','-')
    print('frames',total,'cuts',starts,'dialogue',[(a,b) for a,b,_,_ in cues])


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(path)]))['streams']


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('episode','plan','output'):
        parser.add_argument(arg)
    args=parser.parse_args()
    render(args.episode,json.loads(resolve(args.episode,args.plan).read_text()),args.output)
