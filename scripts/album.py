"""Read one album without changing the installed skill's project settings."""
import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

from stage import check, digest
import formats

MODES = ('manual', 'semi', 'auto')
PHASES = ('单集创作', '拍摄设计', '视频生成', '智能剪辑与修复', '成片验收与交付', '已定稿')
# Preserve stage 8 for segment tools and 9/10 for existing delivery readers.
STAGES = (1, 7, 8, 8, 9, 10)


def read_album(folder, episode):
    root = Path(folder).expanduser().resolve()
    match = re.fullmatch(r'EP(0*[1-9][0-9]*)', episode.upper())
    check(match, '集号示例 EP001')
    number = int(match[1])
    ep = f'EP{number:03d}'

    def asset(name):
        p = root / name
        check(p.resolve() == p and p.is_file() and p.stat().st_size and
              p.is_relative_to(root) and '临时素材' not in p.parts, f'专辑原件异常 {name}')
        return p.relative_to(root).as_posix()

    settings = asset('专辑设定.md')
    header = next((s for s in (root / settings).read_text().splitlines()
                   if '岁' in s and re.search(r'L[0-5]', s)), '')
    age = re.search(r'(\d+)\s*[–—~至-]\s*(\d+)\s*岁', header)
    level = re.search(r'L[0-5]', header)
    types = list(dict.fromkeys(re.findall(r'([\u4e00-\u9fff]+型)', re.sub(r'\([^)]*\)', '', header))))
    check(age and level and types and int(age[1]) == int(level[0][1])+2
          and int(age[2]) == int(age[1])+1, '核对专辑首行年龄、等级与类型')
    guides = [f'课程大纲/{level[0]}.md'] + [f'专辑类型/{t}.md' for t in types]
    for name in guides:
        check((root.parent / name).is_file(), f'缺少 {name}')

    cast = {}
    for c in json.loads((root / asset('角色库/角色.json')).read_text()):
        if c.get('形象状态') != '已确认' or c.get('声音状态') != '已确认':
            continue
        key = c['id']
        check(key and key not in cast, '角色 ID 缺失或重复')
        cast[key] = {'名字': c['名字'], **{k: asset('角色库/'+c[k]) for k in ('四视图','标准音频')}}
    scenes = [asset(p.relative_to(root)) for p in sorted((root/'世界观/场景库').iterdir())
              if p.suffix.lower() in ('.png','.jpg','.jpeg')]
    check(cast and scenes, '缺少正式角色或场景')
    world = [asset('世界观/'+n) for n in ('世界观.md','地点.tsv')]
    base = root/'原创动画'
    matches = [p for p in base.glob('EP*') if re.fullmatch(f'EP0*{number}(-.+)?', p.name)]
    check(len(matches)<=1, '同一集存在多个工程，先核对')
    project = matches[0] if matches else base/ep
    check(project.resolve()==project and (not project.exists() or project.is_dir()), '工程路径异常')
    progress = project/'项目进度.json'
    existing = json.loads(progress.read_text()) if progress.is_file() else {}
    language = dict(language_mode='story')
    if existing.get('version') == 4 and 'language_mode' not in existing['album']:
        # Preserve the old stage verification contract only for pre-existing projects.
        with (root / asset('剧集规划.tsv')).open(encoding='utf-8-sig', newline='') as f:
            table = csv.reader(f, delimiter='\t')
            check(next(table, []) == ['集数','核心词汇','核心句型'], '规划表头错误')
            rows = list(table)
        check(len(rows) >= number and all(len(row)==3 and row[0]==f'EP{i:03d}'
              for i,row in enumerate(rows,1)), '集号缺失、重复或不连续')
        _, words, sentence = rows[number-1]
        targets = [w.strip() for w in words.split(',')]
        check(all(targets) and len(set(w.casefold() for w in targets)) >= 3 and
              re.search(r'[a-zA-Z]', sentence) and sentence.strip().endswith(('.', '?', '!')),
              '请核对三个不同核心词和完整句型')
        language = dict(words=targets, sentence=sentence)
    return dict(album=root.name, episode=ep, project=project.relative_to(root).as_posix(),
                age=age[0], level=level[0], types=types, guides=guides, **language,
                cast=cast, scenes=scenes, world=world,
                settings_sha256=digest(root/settings), cast_sha256=digest(root/'角色库/角色.json'))


def resources(folder, context):
    tool = Path(__file__).resolve().parents[2]/'english-album/scripts/album.py'
    check(tool.is_file(), '请在技能同级安装 english-album')
    cmd = [sys.executable, '-B', str(tool), 'source', str(int(context['level'][1])+2),
           '--root', str(Path(folder).resolve().parent), '--album', context['album'], '--bank']
    result = subprocess.run(cmd, capture_output=True, text=True)
    check(result.returncode == 0, result.stderr.strip() or '请核对 english-album 版本')
    return json.loads(result.stdout)


def fixed_roles(folder, spec, cast):
    path = Path(folder).expanduser() / '固定搭档.json'
    if not spec or not path.exists():
        return None
    config = json.loads(path.read_text(encoding='utf-8-sig'))
    check(isinstance(config, dict), '固定搭档须按模式配置')
    if spec['id'] not in config:
        return None
    pair = config[spec['id']]
    check(isinstance(pair, dict) and set(pair) == {'guide','learner'} and
          all(isinstance(a, str) and a in cast for a in pair.values()) and
          len(set(pair.values())) == 2, '固定搭档须为两位不同的已确认演员')
    return pair


def story_context(root, state, data):
    context = state['album']
    if context.get('language_mode') != 'story':
        return context
    pair = state.get('fixed_roles')
    if pair:
        teaching = data.get('situation', {}).get('teaching', {})
        check(sorted(data.get('actors', [])) == sorted(pair.values()) and
              all(teaching.get(key) == value for key, value in pair.items()),
              f"固定搭档不符：引导者 {pair['guide']}，探索者 {pair['learner']}")
    choice = data.get('language')
    check(isinstance(choice, dict) and set(choice) == {'words','frame','sentence'},
          '先选故事，再填写 language 的 words、frame、sentence')
    words = choice['words']
    check(isinstance(words, list) and words and
          all(isinstance(w, str) and w.strip() == w and w for w in words) and
          len(set(w.casefold() for w in words)) == len(words), '请选至少一个不重复的词条')
    line = choice['sentence']
    check(isinstance(line, str) and re.search('[a-zA-Z]', line) and len(line.splitlines()) == 1
          and line.strip() == line, '请填写角色实际说出的英语')
    if state['phase'] == 1:
        bank = resources(root.parent.parent, context)
        check(isinstance(choice['frame'], str) and choice['frame'] in bank['frames'], '请选本级句型编号')
        check(all(w.casefold() in bank['words'] for w in words), '核心词须来自本级或前级，辅助对白可用库外词')
    else:
        event = next(e for e in reversed(state['history']) if e.get('phase') == 1)
        check(choice == event.get('language'), '词句与已审故事不一致')
    if 'format' in state or 'format' in data:
        report = formats.evaluate(state.get('format'), data)
        return {**context, **choice, 'format_report': report}
    return {**context, **choice}


def gate(state):
    phase = state['phase']
    if phase == 6:
        return 'done'
    if phase == 3 and not state.get('authorization'):
        return 'authorize'
    if phase == 5 or state['mode']=='manual' or (phase==1 and state['mode']=='semi'):
        return 'approve'
    return 'qc'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('album', type=Path)
    parser.add_argument('episode')
    parser.add_argument('--mode', choices=MODES, default='semi')
    parser.add_argument('--format', choices=formats.SKILLS)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--draft', type=Path, help='只读校验类型草稿，不创建剧集')
    mode.add_argument('--init', action='store_true')
    mode.add_argument('--bank', action='store_true')
    args = parser.parse_args()
    context = read_album(args.album, args.episode)
    project = args.album.expanduser().resolve()/context['project']
    progress = project/'项目进度.json'
    existing = json.loads(progress.read_text()) if progress.is_file() else {}
    spec = existing.get('format')
    if args.format:
        selected, _ = formats.route(args.format)
        check(not progress.exists() or selected == spec, '旧工程不可切换创作类型')
        spec = selected
    pair = (existing.get('fixed_roles') if progress.exists()
            else fixed_roles(args.album, spec, context['cast']))
    if args.draft:
        check(spec and context.get('language_mode') == 'story', '草稿需要明确创作模式')
        try:
            data = json.loads(args.draft.read_text(encoding='utf-8-sig'))
            check(set(data['actors']) <= context['cast'].keys() and data['scene'] in context['scenes']
                  and data['type'] in context['types'], '角色、场景或专辑类型不符')
            preview = story_context(project, dict(album=context, phase=1, format=spec, fixed_roles=pair), data)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            parser.error(f'请核对草稿路径、JSON 和必填字段：{exc}')
        print(json.dumps(preview['format_report'], ensure_ascii=False, indent=2))
        return
    if args.bank:
        print(json.dumps(resources(args.album, context), ensure_ascii=False, indent=2))
        return
    if args.init:
        check(not project.exists(), '已有工程请续作，禁止覆盖')
        project.mkdir(parents=True)
        state = dict(version=4, creative=2, mode=args.mode, phase=1, stage=1, part=1, total=0,
                     pending={}, history=[], album=context)
        if spec:
            state['format'] = spec
            if pair:
                state['fixed_roles'] = pair
        with progress.open('x') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    existing = json.loads(progress.read_text()) if progress.is_file() else {}
    if spec:
        selected, folder = formats.route(spec['id'])
        check(spec == selected, '请核对已选创作模式版本')
        context = dict(context, format=spec, skill=folder.name+'/SKILL.md')
        if pair:
            context['fixed_roles'] = pair
    print(json.dumps(dict(context=context, version=existing.get('version',3) if existing else None,
                          mode=existing.get('mode'), phase=existing.get('phase'), stage=existing.get('stage')),
                     ensure_ascii=False, indent=2))


def verify(root, state):
    context = state['album']
    check(root.parent.name == '原创动画' and state['mode'] in MODES and
          state['stage'] == STAGES[state['phase']-1], '核对 V4 工程与阶段')
    check(context == read_album(root.parent.parent, context['episode']),
          '专辑、词句或演员资料已变，请先核对版本')


def audit_files(paths, state):
    """Keep the checked render and the reviewed render bound across phases."""
    state.pop('audit_pending',None)
    reports=[p for p in paths if p.name=='成片检查.json']
    check(len(reports)<=1,'一次只审一个导出版本')
    if reports:
        report=json.loads(reports[0].read_text())
        check(report.get('flags')==[] and report.get('lines'), '检查报告有异常或不完整')
        checksums=[report.get(k) for k in ('video_sha256','clean_sha256','srt_sha256')]
        check(len(set(checksums))==3 and None not in checksums,'缺少已核对的成片摘要')
    if state['phase']==5:
        prior=next((e.get('audited') for e in reversed(state['history']) if e.get('phase')==4),None)
        if prior:
            check(not reports or set(prior)==set(checksums),'成片已变，请回到剪辑复核')
            checksums=prior
        elif not reports:
            return
    elif not reports:
        return
    actual=[digest(p) for p in paths if p.suffix.lower() in ('.mp4','.srt')]
    check(sorted(actual)==sorted(checksums),'请同时送审报告对应的双语版、无字幕版和字幕')
    state['audit_pending']=checksums


def review_v4(root, state, paths):
    phase = state['phase']
    check(all(p.stat().st_size for p in paths), '成果为空')
    if phase == 1 and state.get('format', {}).get('id') == 'situational':
        from creative import source
        formats.check_preview(state['format'], source(paths), paths)
    if phase == 1 and state['album'].get('language_mode') == 'story':
        check(state.get('creative') == 2, '新作须通过故事与对白检查')
    elif phase == 1:
        text = '\n'.join(p.read_text() for p in paths if p.suffix in ('.md','.txt'))
        context = state['album']
        check(context['sentence'] in text and all(
            re.search(r'(?<![a-z])'+re.escape(w)+r'(?![a-z])', text, re.I)
            for w in context['words']), '创作方案须保留本集核心词句')
    if phase == 2:
        parts = []
        for p in paths:
            if p.suffix.lower()=='.json':
                plan = json.loads(p.read_text(encoding='utf-8-sig'))
                if isinstance(plan, dict) and plan.get('module')=='video':
                    part = plan.get('local_only', {}).get('part')
                    check(type(part) is int, '请填写分段编号')
                    parts.append(part)
        check(parts and sorted(parts)==list(range(1,len(parts)+1)), '分段须从 1 开始且连续唯一')
        state['total'] = len(parts)
        if state['mode']=='manual':
            check(any('九宫格' in p.name and p.suffix.lower() in ('.png','.jpg','.jpeg')
                      for p in paths), '精创模式须附九宫格阅读图')
    if phase >= 3:
        check(any(p.suffix.lower()=='.mp4' for p in paths), '请附实际视频')
    if phase in (4,5):
        audit_files(paths,state)
    if phase == 5:
        check(any(p.suffix.lower()=='.srt' for p in paths), '请附双语字幕')


def advance(state):
    if state['phase']==3 and state['part']<state['total']:
        state['part'] += 1
    else:
        state['phase'] += 1
        state['stage'] = STAGES[state['phase']-1]
        state['part'] = 1


if __name__ == '__main__':
    main()
