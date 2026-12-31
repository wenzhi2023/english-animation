"""Trusted sibling skills. Never execute paths supplied by a story."""
import json
import subprocess
import sys
from pathlib import Path

from stage import check

SKILLS = {'situational': ('english-animation-situational', 1)}


def route(name):
    check(isinstance(name, str) and name in SKILLS, '未知创作模式')
    skill, version = SKILLS[name]
    folder = Path(__file__).resolve().parents[2] / skill
    check((folder / 'SKILL.md').is_file() and (folder / 'scripts/validate.py').is_file(),
          f'请在主控同级安装 {skill}')
    return dict(id=name, version=version), folder


def evaluate(spec, story):
    check(isinstance(spec, dict), '缺少创作模式')
    expected, folder = route(spec.get('id'))
    check(type(spec.get('version')) is int and expected == spec == story.get('format'),
          '创作类型或版本与工程不符')
    result = subprocess.run([sys.executable, '-B', str(folder/'scripts/validate.py')],
                            input=json.dumps(story), text=True, capture_output=True)
    check(result.returncode == 0, result.stderr.strip() or '专项检查失败')
    return json.loads(result.stdout)


def check_preview(spec, story_path, paths):
    """Only new situational phase-one submissions require a motion preview."""
    if not spec or spec.get('id') != 'situational':
        return
    movies = [p for p in paths if p.suffix.lower() == '.mp4']
    check(len(movies) == 1, '类型1第一阶段须附一条连续动作预演 MP4')
    _, folder = route(spec['id'])
    tool = folder/'scripts/animatic.py'
    check(tool.is_file(), '请更新情境技能以检查动态预演')
    result = subprocess.run([sys.executable,'-B',str(tool),str(story_path),str(movies[0])],
                            capture_output=True, text=True)
    check(result.returncode == 0, result.stderr.strip() or '动态预演检查失败')
