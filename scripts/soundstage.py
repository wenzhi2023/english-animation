"""Mix licensed stems onto dialogue-only footage with sample-aligned cue points."""
import argparse
import hashlib
import json
import math
import subprocess as sp
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from pace import stamp
from stage import check

RATE=48000


def read(file):
    raw=sp.check_output(['ffmpeg','-v','error','-i',file,'-vn','-ar',str(RATE),'-ac','1','-f','f32le','-'])
    return np.frombuffer(raw,dtype='<f4').astype(float)


def file_for(root,cue):
    if cue['layer']=='music':
        check(cue.get('rights') in ('original','user-supplied'),'配乐须核对来源')
    else:
        url=urlsplit(cue['page'])
        check(url.scheme=='https' and url.hostname in ('pixabay.com','www.pixabay.com','mixkit.co')
              and cue.get('license') and cue.get('title'),'须登记授权音效')
    path=root/cue['file']
    check(hashlib.sha256(path.read_bytes()).hexdigest()==cue['sha256'],'素材摘要不符')
    return path


def mix(video,srt,manifest,out):
    data=json.loads(manifest.read_text())
    root=manifest.parent
    voice=read(video)
    size=len(voice)
    time=np.arange(size)/RATE
    windows=[]
    duck=np.ones(size)
    for span in srt.read_text(encoding='utf-8-sig').splitlines():
        if ' --> ' in span:
            a,b=map(stamp,span.split(' --> '))
            check((not windows or windows[-1][1]<=a) and 0<=a<b<=size/RATE+.03,'字幕窗口错误')
            windows.append((a,b))
            # Subtitle hold time can extend beyond speech. Only duck the audible region.
            section=voice[round(a*RATE):round(b*RATE)]
            active=np.flatnonzero(abs(section)>.005)
            check(len(active)>RATE*.01,'字幕区间未检测到干声')
            onset=a+active[0]/RATE
            release=a+active[-1]/RATE
            duck=np.minimum(duck,.28+.72*np.clip(np.maximum((onset-time)/.1,(time-release)/.16),0,1))
    check(windows,'缺少对白区间')
    bed=np.zeros(size)
    layers={'music','ambience','action','reaction'}
    used=set()
    report=[]
    for cue in data['cues']:
        layer=cue['layer']
        check(layer in layers,'未知音轨')
        used.add(layer)
        sound=read(file_for(root,cue))
        offset=round(cue.get('offset',0)*RATE)
        length=round(cue['length']*RATE)
        start=round(cue['at']*RATE)
        peak=cue['peak_db']
        check(0<=offset and length>0 and offset+length<=len(sound) and 0<=start<size
              and start+length<=size and math.isfinite(peak) and peak<=0,'落点、源区间或电平越界')
        x=sound[offset:offset+length].copy()
        fade=max(1,round(RATE*cue.get('fade',.015)))
        idx=np.arange(length)
        x*=np.minimum(1,np.minimum(idx,length-1-idx)/fade)
        check(abs(x).max()>1e-6,'截取区间无声')
        x*=10**(peak/20)/abs(x).max()
        x*=duck[start:start+length]
        bed[start:start+length]+=x
        report.append(dict(layer=layer,at=cue['at'],peak=round((start+abs(x).argmax())/RATE,4)))
    for layer in layers-used:
        check(data.get('omit',{}).get(layer),'缺音轨或省略理由 '+layer)
    check(abs(voice).max()<.995,'干声需先处理削波')
    scale=min(1.,float(np.min((.995-abs(voice))/np.maximum(1e-9,abs(bed)))))
    result=voice+scale*bed
    check(scale>.05,'音轨余量不足，请降低电平')
    with tempfile.TemporaryDirectory() as tmp:
        wav=Path(tmp)/'mix.wav'
        sp.run(['ffmpeg','-v','error','-f','f32le','-ar',str(RATE),'-ac','1','-i','-',
                '-c:a','pcm_s24le',wav],input=result.astype('<f4').tobytes(),check=True)
        sp.run(['ffmpeg','-v','error','-n','-i',video,'-i',wav,'-map','0:v:0','-map','1:a:0',
                '-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',out],check=True)
    final=read(out)
    check(abs(len(final)-size)<=1024 and abs(final).max()<1,'导出时长或峰值异常')
    levels=final[:len(final)//4800*4800].reshape(-1,4800)
    rms=10*np.log10(np.mean(levels**2,axis=1)+1e-12)
    lags=[]
    for a,b in windows:
        x,y=[v[round(a*RATE):round(b*RATE)] for v in (voice,final)]
        check(len(x)==len(y) and x.std()>.001,'对白缺失')
        corr=np.fft.irfft(np.fft.rfft(y)*np.conj(np.fft.rfft(x)),len(x))
        lag=int(corr.argmax())
        if lag>len(x)//2:
            lag-=len(x)
        lags.append(round(1000*lag/RATE,3))
    return dict(peak=float(abs(final).max()),scale=scale,cues=report,offset_ms=lags,
                quiet_seconds=float(sum(rms<np.percentile(rms,90)-35))/10)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for k in ('video','srt','manifest','out'):
        parser.add_argument(k,type=Path)
    a=parser.parse_args()
    r=mix(**vars(a))
    print(json.dumps(r,indent=2))
    check(max(map(abs,r['offset_ms']))<20,'请复核音轨偏移')
