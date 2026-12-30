"""Compare authored beats or observed media events with the dialogue timeline."""
import argparse
import json
import math
import re
import subprocess
from pathlib import Path


def review(beats, lines, duration):
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('无效时长')
    notes = []
    cursor = last = 0
    changes = []
    structured = bool(beats) and all('kind' in e for e in beats)
    for beat in beats:
        end = beat['end']
        if not cursor < end <= duration+.06 or not beat['action'].strip():
            raise ValueError('事件时轴错误')
        # Legacy free text is an annotation, never a measure of plot development.
        change = beat.get('change', '').strip()
        if not structured and change and change not in changes:
            if not changes and cursor > 2:
                notes.append(f'{cursor:g}s 才开始首个变化')
            if cursor-last > 5:
                notes.append(f'{last:g}–{cursor:g}s 核对画面推进')
            last = cursor
            changes.append(change)
        cursor = end
    if abs(cursor-duration) > .06:
        raise ValueError('观察记录未覆盖全片')
    if not structured and (duration-last > 5 or not changes):
        notes.append(f'{last:g}–{duration:g}s 核对结尾或未标注变化')
    prev = 0
    seen = {}
    for start, end, en in lines:
        if not prev <= start < end <= duration+.05:
            raise ValueError('对白重叠或越界')
        if start-prev > 2.5:
            notes.append(f'{prev:g}–{start:g}s 核对动作或互动时间')
        key = re.sub(r'\W+', '', en.casefold())
        if key in seen:
            notes.append(f'{seen[key]:g}s / {start:g}s 复练有何新证据？')
        seen[key] = start
        prev = end
    result = dict(seconds=duration, annotations=len(changes), lines=len(lines), review=notes)
    if structured:
        from narrative import inspect
        result['narrative'] = inspect(beats,duration)
    return result


def stamp(s):
    h,m,t = s.replace(',', '.').split(':')
    return int(h)*3600+int(m)*60+float(t)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('events', type=Path)
    parser.add_argument('--film', nargs=2, type=Path, metavar=('MP4','SRT'))
    args = parser.parse_args()
    beats = json.loads(args.events.read_text())['beats']
    if args.film:
        movie, srt = args.film
        dur = float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
            'format=duration','-of','csv=p=0',movie]))
        lines = []
        for block in re.split(r'\n\s*\n', srt.read_text(encoding='utf-8-sig').strip()):
            _, times, en, zh = block.splitlines()
            lines.append((*map(stamp,times.split(' --> ')), en))
    else:
        dur = beats[-1]['end']
        lines = [(0 if i==0 else beats[i-1]['end'], b['end'], b['en'])
                 for i,b in enumerate(beats) if b.get('en')]
    print(json.dumps(review(beats,lines,dur),ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
