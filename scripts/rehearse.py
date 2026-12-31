"""Offline timing rehearsal of a story. No media generation."""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import quote


def preview(beats, folder, frames):
    rows = []
    start = 0
    for i, beat in enumerate(beats, 1):
        end = float(beat['end'])
        if not start < end < float('inf'):
            raise ValueError('第%d拍时间无效' % i)
        flow = beat.get('flow', {})
        image = ''
        if frames and (frames/f'{i}.jpg').is_file():
            image = quote(os.path.relpath(frames/f'{i}.jpg', folder))
        rows.append([end, image, beat['action'], beat.get('reaction',''),
                     beat.get('actor','')+' '+beat.get('en',''),
                     ' / '.join(flow.get('expect', [])), beat.get('direct',{}).get('sound','')])
        start = end
    if not rows:
        raise ValueError('缺少节拍')
    return """<!doctype html><meta charset=utf-8><title>节奏预演</title>
<style>body{background:#163238;color:white;font:22px/1.6 system-ui;text-align:center}
img{max-height:44vh;max-width:95%}input[type=range]{width:65%}button{font-size:20px}
pre{white-space:pre-wrap}small{color:#fdc980}</style>
<small>静帧与文字预演 · 无声 · 未配帧时显示动作</small><p>
<button>播放 / 暂停</button> <input type=range min=0 step=0.01 value=0>
<label><input type=checkbox checked>导演提示</label></p><div></div><img hidden><pre></pre>
<script>const rows=""" + json.dumps(rows).replace('<',r'\u003c') + """;
const [seek,hints]=document.querySelectorAll('input'),img=document.querySelector('img');
seek.max=rows.at(-1)[0];let timer=0;
function show(){
 const t=+seek.value,i=rows.findIndex(r=>t<r[0]),idx=i<0?rows.length-1:i;
 const [end,url,action,reaction,line,question,sound]=rows[idx];
 document.querySelector('div').textContent=t.toFixed(2)+' s · 第 '+(idx+1)+' 拍';
 img.hidden=!url;if(url&&img.getAttribute('src')!==url)img.src=url;
 document.querySelector('pre').textContent=(hints.checked?[action,reaction,line,question,sound]:[url?'':action]).join('\\n');
}
seek.oninput=hints.onchange=show;show();
document.querySelector('button').onclick=()=>{
 if(timer){clearInterval(timer);timer=0;return}
 if(+seek.value>=+seek.max)seek.value=0;
 let last=performance.now();timer=setInterval(()=>{
 const now=performance.now();seek.value=+seek.value+(now-last)/1000;last=now;show();
 if(+seek.value>=+seek.max){clearInterval(timer);timer=0}
 },40)};
</script>"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('story', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--frames', type=Path)
    a = parser.parse_args()
    content = preview(json.loads(a.story.read_text(encoding='utf8'))['beats'], a.output.parent, a.frames)
    with a.output.open('x', encoding='utf8') as file:
        file.write(content)
