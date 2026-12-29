"""Prepare or submit individual pickups using the reviewed cast and line text."""
import argparse
import json
from pathlib import Path

from generate import studio
from stage import check, digest, resolve


def prepare(root, story, number, speed, leadout):
    state=json.loads((root/'项目进度.json').read_text())
    check(state.get('version')==4 and state['phase']==4,'仅限待修复的 V4 工程')
    source=resolve(root,story)
    files=next(e['files'] for e in reversed(state['history']) if e.get('phase')==1)
    check(files.get(story)==digest(source),'须使用已批准的故事')
    beats=[b for b in json.loads(source.read_text())['beats'] if b.get('en')]
    check(1<=number<=len(beats) and .5<=speed<=2,'检查句号及语速')
    line=beats[number-1]
    cast=root.parent.parent/'角色库/角色.json'
    check(digest(cast)==state['album']['cast_sha256'] and line['actor'] in state['album']['cast'],
          '核对本集音色版本')
    actor=next(a for a in json.loads(cast.read_text()) if a['id']==line['actor'])
    check(actor['声音状态']=='已确认' and actor['音色任务ID'] and actor['参考文本'],'缺少定稿音色')
    return dict(module='voice',voice_task_id=actor['音色任务ID'],reference_text=actor['参考文本'],
                text=line['en']+(' ... '+leadout if leadout else ''),speed=speed)


def pickup(root,folder,number,request,action,call=studio):
    out=(root/folder).resolve()
    check(out.is_relative_to(root/'临时素材'),'补录只存临时区')
    if action=='preview':
        print(number,request['text'])
        return
    out.mkdir(parents=True,exist_ok=True)
    path=out/f'{number}.json'
    wav=path.with_suffix('.wav')
    if path.exists():
        record=json.loads(path.read_text())
        check(record['request']=={**request,'request_id':record['request']['request_id']},'参数改变请另开版本')
    else:
        check(action=='reserve','先预留')
        voices=call('voices')['voices']
        check(any(v.get('id')==request['voice_task_id'] and v.get('status')=='completed'
                  and v.get('sample_text')==request['reference_text'] for v in voices),'音色不可用或原文不符')
        record=dict(request={**request,'request_id':call('uuid')['request_id']})
        with path.open('x') as f:
            json.dump(record,f)
    def save():
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(record,ensure_ascii=False,indent=2))
        tmp.replace(path)
    if action=='reserve':
        check('id' not in record,'已预留，请查原任务')
        job=call('reserve',body=record['request'])
        record['id']=job['id']
        save()
    else:
        check(record.get('id'),'用相同参数恢复预留')
        job=call('inspect' if action=='submit' else 'status','--task',record['id'])
    if action in ('reserve','submit'):
        payload=dict(job['payload'])
        if 'deployment_id' in payload:
            check(payload.pop('deployment_id')==job['deployment_id'],'部署不符')
        check(job['id']==record['id'] and payload==record['request'],'云端参数不符')
    if action=='submit':
        check(not record.get('attempted') and job['status']=='reserved','禁止重复提交')
        record['attempted']=True
        save()
        job=call('submit','--task',record['id'])
    if action=='download':
        check(job['status']=='completed' and not wav.exists(),'任务未完成或已下载')
        call('download','--task',record['id'],'--out',str(wav))
    print(number,record['id'],job.get('status','uncertain'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('episode','story','folder'):
        p.add_argument(name)
    p.add_argument('line',type=int)
    p.add_argument('--speed',type=float,default=1.)
    p.add_argument('--leadout',default='')
    p.add_argument('--action',default='preview',choices=['preview','reserve','submit','status','download'])
    args=p.parse_args()
    root=Path(args.episode).resolve()
    req=prepare(root,args.story,args.line,args.speed,args.leadout)
    pickup(root,args.folder,args.line,req,args.action)
