"""Frame checks for edits, caption burn-in and annotated cartoon mouths."""
import subprocess
import tempfile
from pathlib import Path
from PIL import Image
from itertools import zip_longest

import numpy as np

from repair import captions, card
from stage import check

W,H=384,216


def frames(path):
    cmd=['ffmpeg','-v','error','-xerror','-nostdin','-i',str(path),'-an','-vf',f'scale={W}:{H}',
         '-pix_fmt','gray','-f','rawvideo','-']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        try:
            while True:
                data=proc.stdout.read(W*H)
                if not data:
                    break
                check(len(data)==W*H, '帧数据截断')
                yield np.frombuffer(data,np.uint8).astype(np.int16).reshape(H,W)
            check(proc.wait()==0,'解码未完成')
        finally:
            if proc.poll() is None:
                proc.terminate()


def mouth_area(frame, box, fraction):
    # Keypoints mark the lip centre at the start, midpoint and end.
    x0,y0,x1,y1,x2,y2,w,h=box
    x,y=(round(np.interp(fraction,[0,.5,1],points))
         for points in ([x0,x1,x2],[y0,y1,y2]))
    check(w>0 and h>0 and w<=x<=W-w and h<=y<=H-h,'嘴部区域越界')
    roi=frame[y-h:y+h,x-w:x+w]
    return float(np.mean(roi<55))


def caption_masks(plan,cues,total):
    """Interior strokes expected in the lower quarter, in downsampled coordinates."""
    masks={}
    with tempfile.TemporaryDirectory() as temp:
        file=Path(temp)/'card.png'
        for i,(a,b,_) in enumerate(captions(cues,plan['fps'],total)):
            _,_,line,cue=cues[i]
            card(line,plan,file,cue.get('center',.5))
            with Image.open(file) as img:
                small=img.resize((W,H//4),Image.Resampling.LANCZOS)
                gray=np.asarray(small.convert('L'))
                alpha=np.asarray(small.getchannel('A'))
                ink=(alpha>235) & (gray<60)
                fill=(alpha>235) & (gray>190)
            for n in range(a,b):
                masks[n]=(ink,fill)
    return masks


def compare(clean, sub, fps, total, cues, boxes, masks=None):
    mask=np.zeros(total,bool)
    for a,b,_ in captions(cues,fps,total):
        mask[a:b]=True
    attention=[]
    dark=[]
    missing=[]
    stray=[]
    incorrect=[]
    frozen=[]
    still=0
    previous=None
    movement={str(c['line']):[] for _,_,_,c in cues if c['sync']=='mouth'}
    count=0
    for n,(x,y) in enumerate(zip_longest(clean,sub)):
        check(x is not None and y is not None and n<total,'两版帧数不同或超长')
        count+=1
        diff=np.abs(y-x)
        if diff[:H*3//4].mean()>2.5:
            attention.append(n)
        changed=np.count_nonzero(diff[H*3//4:]>32)
        if mask[n] and changed<26:
            missing.append(n)
        elif not mask[n] and changed>25:
            stray.append(n)
        if masks and n in masks:
            ink,fill=masks[n]
            area=y[-H//4:]
            if (not ink.any() or not fill.any() or np.mean(area[ink]>110)>.12
                    or np.mean(area[fill]<135)>.12):
                incorrect.append(n)
        if np.mean(x<18)>.98:
            dark.append(n)
        if previous is not None:
            still=still+1 if np.mean(np.abs(x-previous))<.18 else 0
            if still==fps:
                frozen.append(n-still)
        previous=x
        for start,end,_,cue in cues:
            key=str(cue['line'])
            if start<=n<end and key in movement and key in boxes:
                movement[key].append(mouth_area(x,boxes[key],(n-start)/max(1,end-start-1)))
    check(count==total,'帧数不符')
    spans={k:round(float(np.ptp(v)),4) if v else None for k,v in movement.items()}
    return dict(black=dark,freeze_candidates=frozen,picture_mismatch=attention,
                missing_caption=missing,unexpected_caption=stray,caption_mismatch=incorrect,mouth_range=spans,
                mouth_review=[k for k,v in spans.items() if v is None or v<.025])
