"""Optional V4 adapters. Only installed, trusted sibling packages are executable."""
import json
import re
import subprocess
import sys
from pathlib import Path

from stage import check

ROOT = Path(__file__).resolve().parents[2]


def route(name):
    check(isinstance(name, str) and re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*', name),
          '创作类型标识无效')
    folder = ROOT / ('english-animation-' + name)
    check(folder.is_dir() and folder.resolve() == folder and (folder/'SKILL.md').is_file(),
          f'请在工具库同级安装可信类型 {name}')
    path = folder/'v4.json'
    check(path.is_file() and path.resolve() == path, '缺少 V4 类型声明')
    info = json.loads(path.read_text())
    spec = info['format']
    check(spec == dict(id=name, version=spec.get('version')) and
          type(spec['version']) is int and spec['version'] > 0, '类型声明错误')
    return spec, folder


def adapter(spec):
    check(isinstance(spec, dict), '缺少创作类型')
    expected, folder = route(spec.get('id'))
    check(type(spec.get('version')) is int and spec == expected, '创作类型或版本与工程不符')
    return folder, json.loads((folder/'v4.json').read_text())


def invoke(folder, script, body, *args):
    tool = folder/'scripts'/(script+'.py')
    check(tool.is_file() and tool.resolve() == tool, f'缺少可信工具 {script}')
    result = subprocess.run([sys.executable, '-B', str(tool), *map(str,args)],
                            input=json.dumps(body), text=True, capture_output=True)
    check(result.returncode == 0, result.stderr.strip() or '专项检查失败')
    return json.loads(result.stdout)


def evaluate(spec, story, roles=None):
    check(spec == story.get('format') and spec, '创作类型或版本与工程不符')
    folder, _ = adapter(spec)
    if roles:
        invoke(folder, 'roles', dict(roles=roles, story=story))
    return invoke(folder, 'validate', story)


def fixed_roles(folder, spec, cast):
    if not spec:
        return
    skill, config = adapter(spec)
    if config.get('roles'):
        return invoke(skill, 'roles', dict(album=str(folder.expanduser().resolve()), cast=list(cast)))


def review_files(spec, phase, paths):
    if not spec:
        return []
    folder, config = adapter(spec)
    if phase not in config.get('review_phases', []):
        return []
    result = invoke(folder, 'review', dict(phase=phase, paths=list(map(str, paths))))
    names = result.get('preview', [])
    check(set(names) <= set(map(str,paths)), '预演必须在本次送审文件内')
    return names


def limits(spec):
    if not spec:
        return {}
    return adapter(spec)[1].get('production', {})
