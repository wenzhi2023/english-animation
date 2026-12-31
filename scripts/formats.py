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
