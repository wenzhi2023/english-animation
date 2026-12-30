"""Mix reviewed local effects without changing the length of the source."""
import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path
from urllib.parse import urlparse


def filters(cues, duration, speech):
    if not cues:
        raise ValueError('缺少音效')
    parts = []
    for i, cue in enumerate(cues, 1):
        url = urlparse(cue['page'])
        if url.scheme != 'https' or url.hostname not in {'mixkit.co','pixabay.com','www.pixabay.com'}:
            raise ValueError('请记录 Mixkit 或 Pixabay 的音效来源页面')
        start, length, gain = (cue[k] for k in ('at','length','db'))
        if not (0 <= start and .05 <= length and start+length <= duration
                and math.isfinite(gain) and gain <= 0):
            raise ValueError('核对落点、长度及增益')
        if any(start < b and start+length > a for a,b in speech):
            raise ValueError('音效覆盖对白，调整落点')
        parts.append(f'[{i}:a]atrim=duration={length},asetpts=PTS-STARTPTS,'
                     f'afade=t=out:st={length-.05}:d=0.05,volume={gain}dB,'
                     f'adelay={round(start*1000)}:all=1[s{i}]')
    inputs = ''.join(f'[s{i}]' for i in range(1,len(cues)+1))
    parts.append(f'[0:a]{inputs}amix=inputs={len(cues)+1}:normalize=0:duration=first[mix]')
    return ';'.join(parts)


def main():
    from pace import stamp
    parser = argparse.ArgumentParser()
    for name in ('film','srt','plan','out'):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    cues = json.loads(args.plan.read_text())
    duration = float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'format=duration','-of','csv=p=0',args.film]))
    windows = [tuple(map(stamp,t.split(' --> '))) for t in args.srt.read_text().splitlines()
               if ' --> ' in t]
    if not windows:
        raise ValueError('缺少字幕窗口')
    graph = filters(cues,duration,windows)
    cmd = ['ffmpeg','-v','error','-n','-i',args.film]
    for cue in cues:
        path = args.plan.parent/cue['file']
        if hashlib.sha256(path.read_bytes()).hexdigest() != cue['sha256']:
            raise ValueError('音效摘要不匹配')
        cmd.extend(['-i',path])
    subprocess.run(cmd+['-filter_complex',graph,'-map','0:v:0','-map','[mix]',
        '-c:v','copy','-c:a','aac','-b:a','224k','-movflags','+faststart',args.out],check=True)


if __name__ == '__main__':
    main()
