"""Local review evidence. Never renders or submits a video."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def run(*args):
    p = subprocess.run(args, capture_output=True, text=True, timeout=600)
    if p.returncode:
        raise RuntimeError(f'{args[0]}: {(p.stderr or p.stdout)[-600:]}')
    return p.stdout + '\n' + p.stderr


def loudness(log):
    summary = log.split('Summary:')[-1]
    def value(key):
        match = re.search(r'\b' + key + r':\s*(-?\d+(?:\.\d+)?)\s+LU', summary)
        return float(match[1]) if match else None
    return dict(lufs=value('I'), lra=value('LRA'))


def subtitle_windows(text, duration):
    """Locate actual subtitle intervals. These do not measure speech."""
    def seconds(time):
        h, m, s = time.replace(',', '.').split(':')
        return int(h)*3600 + int(m)*60 + float(s)
    cues = []
    for block in re.split(r'\n\s*\n', text.strip()):
        rows = block.strip().splitlines()
        if rows and rows[0].strip().isdigit():
            rows.pop(0)
        if len(rows) < 2:
            raise ValueError('检查 SRT 段落')
        start, end = map(seconds, rows[0].split('-->'))
        if not 0 <= start < end <= duration + 0.1:
            raise ValueError('检查字幕与成片版本')
        cues.append(dict(start=start, end=end, text=rows[1:],
                         sample=[round(t, 3) for t in (start, (start+end)/2, max(start,end-0.08))]))
    return cues


def inspect(video, out, hypit, srt=None):
    video = video.resolve(strict=True)
    out.mkdir(parents=True, exist_ok=False)
    source = json.loads(run('ffprobe', '-v', 'error', '-show_format', '-show_streams',
                            '-of', 'json', video))
    duration = float(source['format']['duration'])
    with video.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    data = dict(sha256=digest, duration=duration, lufs=None, lra=None)
    if srt:
        data['subtitles'] = subtitle_windows(srt.read_text(encoding='utf-8-sig'), duration)
    if any(s['codec_type'] == 'audio' for s in source['streams']):
        data.update(loudness(run('ffmpeg', '-nostdin', '-hide_banner', '-nostats',
                                  '-i', video, '-map', '0:a:0', '-af', 'ebur128',
                                  '-f', 'null', '-')))
    local_node = Path(hypit).parent / 'node'
    command = [local_node, hypit] if Path(hypit).is_absolute() and local_node.is_file() else [hypit]
    changes = run(*command, 'media', 'boundaries', video, '--rate', '6', '--threshold', '0.20')
    if 'visual-change candidates' not in changes:
        raise ValueError('请核对 Hypit 版本和 boundaries 输出')
    data['change_candidates'] = [float(x) for x in re.findall(r'([\d.]+) s\s+score', changes)]
    run('rea-video', 'survey', video, '-o', out/'rea', '--no-vlm', '--no-detail')
    overview = out/'rea/survey/overview.jpg'
    survey = json.loads((overview.parent/'survey.json').read_text(encoding='utf8'))
    if survey['source']['sha256'] != digest:
        raise ValueError('总览与输入文件不一致')
    if not overview.stat().st_size:
        raise ValueError('缺少总览')
    data['overview'] = str(overview.relative_to(out))
    (out/'metrics.json').write_text(json.dumps(data, indent=2), encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('out', type=Path, help='新的临时目录，Python 3.11+')
    parser.add_argument('--hypit', default='hypit')
    parser.add_argument('--srt', type=Path, help='匹配成片的双语字幕')
    args = parser.parse_args()
    inspect(args.video, args.out, args.hypit, args.srt)
