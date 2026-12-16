"""持久化剧集审核进度。"""
import hashlib,json,sys,datetime
from pathlib import Path

def check(ok,msg):
    if not ok: raise SystemExit(msg)

def digest(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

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
        if n==9:
            from opening import validate as check_opening
            check_opening(args)
        if n in (1,2,4,5,6,7,9):
            from dialogue import validate
            validate(args)
        s['pending']={str(Path(a).resolve()):digest(a) for a in args}
    elif action=='approve':
        check(s['pending'] and ' '.join(args).strip(),'需要待审成果和用户确认原话')
        check(all(digest(a)==h for a,h in s['pending'].items()),'文件已改变，请重新审核')
        s['history'].append(dict(stage=n,part=s['part'],files=s['pending'],reply=' '.join(args),time=datetime.datetime.now().astimezone().isoformat()))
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
