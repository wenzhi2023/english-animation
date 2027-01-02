"""Small, opt-in approval journal for type-owned workflows outside V4."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from stage import check, digest, review_path, resolve


def step(folder, spec, stages, action, *args, validate):
    """The calling skill supplies a fixed definition and its own review validator."""
    root = Path(folder).resolve()
    path = root/'项目进度.json'
    names = list(stages)
    check(names and len(set(names)) == len(names) and all(isinstance(n,str) and n.strip()
          for n in names), '阶段须有唯一名称')
    check(isinstance(spec.get('id'),str) and spec['id'] and
          type(spec.get('version')) is int and spec['version'] > 0, '缺少类型与流程版本')
    definition = dict(version='workflow-1', format=spec, steps=names)
    if action == 'init':
        check(not path.exists() and not path.is_symlink(), '已有工程请续作')
        root.mkdir(parents=True,exist_ok=True)
        state = dict(**definition, cursor=0, stage=names[0], part=1, pending={}, history=[])
        with path.open('x') as f:
            json.dump(state,f,ensure_ascii=False,indent=2)
        return state
    check(path.is_file() and not path.is_symlink(), '进度文件异常')
    original = path.read_bytes()
    state = json.loads(original)
    check(all(state.get(k)==v for k,v in definition.items()), '项目流程或版本不符')
    if action == 'status':
        return state
    i = state['cursor']
    check(0 <= i < len(names) and state['stage']==names[i], '已完成或进度异常')
    final = i == len(names)-1
    if action == 'authorize':
        from takes import authorization
        check(i > 0 and not state['pending'] and len(args) in (3,4),
              '先批准含分段配置和提示词的阶段，再提供段数、预算、授权依据及可选次数限制')
        auth = authorization(*args)
        check(not state.get('jobs') or state['total']==args[0], '已拍摄后不可重编分段')
        state.update(total=args[0], authorization=auth)
        state['history'].append(dict(authorization=auth, step=names[i]))
    elif action == 'review':
        paths = [review_path(root,a,final) for a in args]
        check(paths and len(set(paths))==len(paths) and all(p.stat().st_size for p in paths),
              '请提供不重复的非空成果')
        hashes = {os.path.relpath(p,root):digest(p) for p in paths}
        validate(names[i], paths)
        state['pending'] = hashes
    elif action == 'approve':
        check(state['pending'] and len(args)==1 and args[0].strip(),'需要待审成果和用户确认原话')
        paths = [resolve(root,k,final) for k in state['pending']]
        validate(names[i], paths)
        check(all(digest(p)==h for p,h in zip(paths,state['pending'].values())), '文件已改变，请重新审核')
        state['history'].append(dict(stage=9 if final else names[i], step=names[i],
            time=datetime.now(timezone.utc).isoformat(), files=state['pending'],reply=args[0]))
        state.pop('authorization',None)
        state.update(cursor=i+1, pending={}, stage=10 if final else names[i+1])
    else:
        raise SystemExit('未知进度操作')
    with tempfile.NamedTemporaryFile('w', dir=root,delete=False) as tmp:
        json.dump(state,tmp,ensure_ascii=False,indent=2)
    try:
        check(path.read_bytes()==original, '进度已变更，请重新读取')
        os.replace(tmp.name,path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return state
