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
    if action=='status':
        print(json.dumps(s,ensure_ascii=False,indent=2))
        return
    if action=='segments':
        check(n==8 and not s['total'] and len(args)==1 and int(args[0])>0,'仅在进入步骤8时设置段数')
        s['total']=int(args[0])
    elif action=='review':
        check(n<=9 and args and (n!=8 or s['total']),'请提供成果，步骤8先设置段数')
        root = Path(folder).resolve()
        args = [review_path(root, a, n==9) for a in args]
        if n==5:
            check(any(a.suffix.lower() in {'.png','.jpg','.jpeg','.webp'} for a in args),
                  '第五步须提供实际九宫格阅读图')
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
                prompt = resolve(root, json.loads(plan.read_text(encoding='utf-8-sig'))['prompt_file'])
                check(prompt in args, '请一同提交分段提示词正文')
        if n==9:
            from opening import validate as check_opening
            check_opening(args)
        if n in (1,2,4,5,6,7,9):
            from dialogue import validate
            validate(args)
        s['pending']={Path(os.path.relpath(a, root)).as_posix():digest(a) for a in args}
    elif action=='approve':
        check(s['pending'] and ' '.join(args).strip(),'需要待审成果和用户确认原话')
        pending = {Path(os.path.relpath(resolve(folder, k, n==9), Path(folder).resolve())).as_posix(): h
                   for k, h in s['pending'].items()}
        check(len(pending)==len(s['pending']) and all(digest(resolve(folder, k, n==9))==h for k,h in pending.items()),'文件已改变，请重新审核')
        s['history'].append(dict(stage=n,part=s['part'],files=pending,reply=' '.join(args),time=datetime.datetime.now().astimezone().isoformat()))
        s['pending']={}
        if n==8 and s['part']<s['total']: s['part']+=1
        else: s.update(stage=n+1,part=1)
    elif action=='rewind':
        check(len(args)==1 and 1<=int(args[0])<=min(9,n),'仅允许回退')
        s['history'].append(dict(rewind=int(args[0]),previous=n))
        s.update(stage=int(args[0]),pending={},part=1,total=0)
    elif action!='init': raise SystemExit('init/status/review/approve/segments/rewind')
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(s,ensure_ascii=False,indent=2))
    tmp.replace(p)
    print('已完成' if s['stage']==10 else (s['stage'],s['part'],'待确认' if s['pending'] else '待制作'))
if __name__=='__main__': step(*sys.argv[1:])
