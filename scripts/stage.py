"""持久化剧集审核进度。"""
import hashlib,json,sys,datetime,os
from pathlib import Path

def check(ok,msg):
    if not ok: raise SystemExit(msg)

def digest(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def resolve(folder, key, final=False):
    root = Path(folder).resolve()
    path = (root / key).resolve()
    delivery = root.parent.parent / '成品' / root.name
    allowed = final and root.parent.name in ('原创动画', '参考创作') and path.parent == delivery
    check((path.is_relative_to(root) or allowed) and path.is_file(), '审核文件须在剧集内或同作品的正式交付目录')
    return path

def review_path(folder, name, final=False):
    path = Path(name)
    if not path.is_absolute() and not path.exists():
        return resolve(folder, name, final)
    return resolve(folder, path.resolve(), final)

def step(folder,action,*args):
    p=Path(folder)/'项目进度.json'
    if action=='init':
        check(not p.exists(),'项目已存在')
        p.parent.mkdir(parents=True,exist_ok=True)
        s=dict(stage=1,part=1,total=0,pending={},history=[])
    else:
        s=json.loads(p.read_text())
    n=s['stage']
    if s.get('version') == 'workflow-1':
        check(action=='status','自定义流程请用对应类型入口')
        print(json.dumps(s,ensure_ascii=False,indent=2))
        return
    v4 = s.get('version') == 4
    if v4:
        import album
        if action=='restart-voices':
            check(len(args)==1 and args[0].strip() and s['phase'] in (2,3,4,5)
                  and s.get('creative')==2, '换声重拍需用户原话及已审故事')
            current = album.read_album(p.parent.resolve().parent.parent, s['album']['episode'])
            previous = s['album']
            check(current != previous and {**previous, 'cast_sha256':current['cast_sha256']}==current,
                  '须单独核对角色资料变化，其他专辑变化请另审')
            check(all(j.get('status') in ('completed','failed','deleted','expired')
                      for j in s.get('jobs',[])), '旧任务未结束，先查原编号')
            s['history'].append(dict(restart_voices=args[0], old_cast=previous['cast_sha256'],
                new_cast=current['cast_sha256'], retired_jobs=s.pop('jobs',[]),
                retired_pending=s['pending'], previous=s['phase'],
                time=datetime.datetime.now().astimezone().isoformat()))
            s.pop('authorization',None)
            s.pop('audit_pending',None)
            s.update(album=current, phase=2, stage=7, part=1, total=0, pending={})
        if action=='status':
            s.update(phase_name=album.PHASES[s['phase']-1], gate=album.gate(s))
        else:
            album.verify(p.parent.resolve(), s)
    if action=='status':
        print(json.dumps(s,ensure_ascii=False,indent=2))
        return
    if v4 and action=='restart-voices':
        pass
    elif v4 and action=='authorize':
        check(s['phase']==3 and len(args)==3 and args[0].isascii() and args[0].isdecimal()
              and int(args[0])>=s['total'] and args[1].isascii() and args[1].isdecimal() and int(args[1])>0 and all(a.strip() for a in args),
              '请提供本集任务次数上限、费用上限及用户授权原话')
        s['authorization']=dict(limit=int(args[0]), budget=int(args[1]), reply=args[2])
        s['history'].append(dict(authorization=s['authorization']))
    elif action=='segments':
        check(n==8 and not s['total'] and len(args)==1 and int(args[0])>0,'仅在进入步骤8时设置段数')
        s['total']=int(args[0])
    elif action=='review':
        check(n<=9 and args and (n!=8 or s['total']),'请提供成果，步骤8先设置段数')
        root = Path(folder).resolve()
        args = [review_path(root, a, n==9) for a in args]
        if n==5:
            check(any(a.suffix.lower() in {'.png','.jpg','.jpeg','.webp'} for a in args),
                  '第五步须提供实际九宫格阅读图')
        if v4:
            album.review_v4(root, s, args)
            if s.get('creative'):
                from creative import review
                review(root,s,args)
            if s['phase']==3:
                check(s.get('authorization'), '缺少本集生成授权')
        if n==7:
            from preflight import check_plan
            plans = []
            for a in args:
                if a.suffix.lower()=='.json':
                    data = json.loads(a.read_text(encoding='utf-8-sig'))
                    if isinstance(data, dict) and (data.get('module')=='video' or 'reference_images' in data):
                        plans.append(a)
            check(plans, '第七步需提交分段视频 JSON')
            for plan in plans:
                check_plan(root, plan)
                if v4:
                    boards = {digest(a) for a in args if '九宫格' in a.name}
                    for image in json.loads(plan.read_text(encoding='utf-8-sig'))['reference_images']:
                        if (root/image).exists():
                            check(digest(root/image) not in boards, '九宫格副本不可作为参考')
                prompt = resolve(root, json.loads(plan.read_text(encoding='utf-8-sig'))['prompt_file'])
                check(prompt in args, '请一同提交分段提示词正文')
        if n==9:
            from opening import validate as check_opening
            check_opening(args)
        if n in (1,2,4,5,6,7,9):
            from dialogue import validate
            validate(args)
        s['pending']={Path(os.path.relpath(a, root)).as_posix():digest(a) for a in args}
    elif action=='approve' or (v4 and action=='qc'):
        if v4:
            check(action==album.gate(s), '当前需要 '+album.gate(s))
            check(' '.join(args).strip(), '请提供质检证据或用户原话')
        check(s['pending'] and ' '.join(args).strip(),'需要待审成果和用户确认原话')
        pending = {Path(os.path.relpath(resolve(folder, k, n==9), Path(folder).resolve())).as_posix(): h
                   for k, h in s['pending'].items()}
        check(len(pending)==len(s['pending']) and all(digest(resolve(folder, k, n==9))==h for k,h in pending.items()),'文件已改变，请重新审核')
        event=dict(stage=n,part=s['part'],files=pending,time=datetime.datetime.now().astimezone().isoformat())
        event['reply' if action=='approve' else 'evidence']=' '.join(args)
        if v4:
            if s.get('creative'):
                from creative import review
                selection = review(Path(folder).resolve(),s,[resolve(folder,k,n==9) for k in pending])
                if s['phase'] == 1 and selection:
                    event['language'] = selection
                event['creative']=s['creative']
            if s.get('format'):
                from formats import review_files
                files = {str(resolve(folder,k,n==9)): k for k in pending}
                for path in review_files(s['format'],s['phase'],files):
                    key = files[path]
                    event.setdefault('preview', {})[key] = pending.pop(key)
            event.update(phase=s['phase'],action=action)
            if 'audit_pending' in s:
                event['audited']=s.pop('audit_pending')
        s['history'].append(event)
        s['pending']={}
        if v4:
            album.advance(s)
        elif n==8 and s['part']<s['total']: s['part']+=1
        else: s.update(stage=n+1,part=1)
    elif v4 and action=='rewind':
        check(len(args)==1 and 1<=int(args[0])<=min(5,s['phase']), '请指定已到达的五步阶段')
        phase=int(args[0])
        s.pop('audit_pending',None)
        s['history'].append(dict(rewind=phase,previous=s['phase']))
        s.update(phase=phase,stage=album.STAGES[phase-1],pending={},part=1)
        if phase<=3:
            s.pop('authorization',None)
        if phase==1:
            s['creative']=2
        if phase<=2:
            s['total']=0
    elif action=='rewind':
        check(len(args)==1 and 1<=int(args[0])<=min(9,n),'仅允许回退')
        s['history'].append(dict(rewind=int(args[0]),previous=n))
        s.update(stage=int(args[0]),pending={},part=1,total=0)
    elif action!='init': raise SystemExit('init/status/review/approve/segments/rewind')
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(s,ensure_ascii=False,indent=2))
    tmp.replace(p)
    if v4:
        print(album.PHASES[s['phase']-1],album.gate(s))
        return
    print('已完成' if s['stage']==10 else (s['stage'],s['part'],'待确认' if s['pending'] else '待制作'))
if __name__=='__main__': step(*sys.argv[1:])
