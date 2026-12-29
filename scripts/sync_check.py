"""Measure decoded speech offset against the reviewed edit and export a visual checklist."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from repair import RATE, clock, probe, run, reviewed, speech
from stage import check, resolve


def align(audio, reference, start, radius):
    """Return signed sample lag and normalized match within the search radius."""
    left=max(0,start-radius)
    segment=audio[left:start+len(reference)+radius]
    count=len(reference)
    check(len(segment)>=count and count>0,'音轨被截断')
    size=1 << (len(segment)+count-2).bit_length()
    reference=reference.astype(np.float64)
    segment=segment.astype(np.float64)
    corr=np.fft.irfft(np.fft.rfft(segment,size)*np.conj(np.fft.rfft(reference,size)),size)
    energy=np.r_[0.,np.cumsum(segment**2)]
    denom=np.sqrt((energy[count:]-energy[:-count])*np.sum(reference**2))
    # Silent windows must not win through FFT roundoff divided by near-zero energy.
    scores=np.divide(corr[:len(denom)],denom,out=np.zeros_like(denom),
                     where=denom>max(1e-10,denom.max()*1e-6))
    pos=int(np.argmax(scores))
    return left+pos-start, float(scores[pos])


def inspect(root, plan, video, dest):
    fps=plan['fps']
    unit=RATE//fps
    starts,total,cues=reviewed(root,plan)
    v,a=probe(video)
    check(int(v['nb_frames'])==total and v['avg_frame_rate']==f'{fps}/1','帧数或帧率偏差')
    audio=np.frombuffer(run('-i',video,'-vn','-ac',1,'-ar',RATE,'-f','f32le','-'),dtype='<f4')
    check(abs(len(audio)-total*unit)<unit and abs(float(v['start_time'])-float(a['start_time']))<1/fps,
          '音视频起止偏差')
    report=['# 导出音轨检查','', '偏移相对剪辑表，正值表示滞后。嘴形、发音和语义另看片核对。','',
            '|句|起声窗口|角色|对白|依据|偏移毫秒|相关系数|','|---|---|---|---|---|---:|---:|']
    marks=[]
    good=True
    for start,end,line,cue in cues:
        ref=speech(resolve(root,cue['audio']),cue,(end-start)*unit)
        lag,score=align(audio,ref,start*unit,RATE//4)
        good &= abs(lag)<unit and score>.86
        marks.append(np.linspace(start,end-1,5).round().astype(int).tolist())
        report.append(f"|{cue['line']}|{clock(start,fps)}–{clock(end,fps)}|{line['actor']}|{line['en']}|{cue['sync']}|{lag*1000/RATE:.2f}|{score:.3f}|")
    check(not dest.exists(),'请改用新的检查目录')
    dest.mkdir(parents=True)
    (dest/'偏移.md').write_text('\n'.join(report)+'\n')
    nums=sorted(set(sum(marks,[])+[i for t in starts[1:] for i in [t-1,t]]))
    expr='+'.join(f'eq(n,{n})' for n in nums)
    raw=run('-i',video,'-vf',f"select='{expr}',scale=256:144",'-fps_mode','passthrough',
            '-pix_fmt','rgb24','-f','rawvideo','-')
    stride=256*144*3
    check(len(raw)==len(nums)*stride,'抽帧异常')
    thumbs={n:Image.frombytes('RGB',(256,144),raw[i*stride:(i+1)*stride]) for i,n in enumerate(nums)}
    for name,rows in [('对白',marks),('切点',[[n-1,n] for n in starts[1:]])]:
        if not rows:
            continue
        sheet=Image.new('RGB',(len(rows[0])*256,len(rows)*160))
        draw=ImageDraw.Draw(sheet)
        for r,row in enumerate(rows):
            for col,n in enumerate(row):
                sheet.paste(thumbs[n],(col*256,r*160))
                draw.text((col*256,r*160+144),str(n))
        sheet.save(dest/(name+'.jpg'),quality=93)
    check(good,'发现对白偏移或波形不匹配，检查报告')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('episode','plan','video','dest'):
        p.add_argument(key)
    args=p.parse_args()
    root=Path(args.episode).resolve()
    dest=(root/args.dest).resolve()
    check(dest.is_relative_to(root/'临时素材'),'请使用临时素材目录')
    inspect(root,json.loads(resolve(root,args.plan).read_text()),resolve(root,args.video),dest)
