"""Single approved V4 segment. No network by default, no automatic resubmission."""
import argparse
import fcntl
import hashlib
import os
import json
import re
import subprocess
import sys
from pathlib import Path

from takes import check_capacity, retake_evidence
from formats import limits
from preflight import check_plan
from stage import check, digest, resolve


def studio(*args, body=None):
    cli = Path(__file__).with_name('studio.py')
    result = subprocess.run([sys.executable,'-B',str(cli),*args],capture_output=True,
                            input=json.dumps(body).encode() if body else b'')
    check(result.returncode==0, '声影调用未确认，请按原编号核对任务')
    return json.loads(result.stdout)


def payload(root, plan, ids):
    check(plan['duration'] in (5,10,15) and plan['aspect_ratio'] in ('16:9','9:16')
          and plan.get('generation_mode','fast') in ('fast','quality','economy'), '视频参数错误')
    data = {k:plan[k] for k in ('module','task_type','duration','aspect_ratio','seed','generation_mode')
            if k in plan}
    data['prompt'] = resolve(root,plan['prompt_file']).read_text(encoding='utf-8-sig')
    for kind in ('image','audio','video'):
        items = []
        for name in plan.get('reference_'+kind+'s',[]):
            path = (root/name).resolve()
            check(path.is_relative_to(root) or any(path.is_relative_to(root.parent.parent/d)
                  for d in ('角色库','世界观')), '素材路径越界')
            key = digest(path)
            value = ids.get(key)
            check(isinstance(value,str) and re.fullmatch('[a-zA-Z0-9_-]+',value),
                  f'请核对视频模块素材编号 {name} {key}')
            items.append(value)
        if items:
            data[kind+'_ids'] = items
    return data


def run(root, config, ids, action='preview', cost=None, call=studio, *, reason=None):
    root = Path(root).resolve()
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX | fcntl.LOCK_NB)
        return execute(root, config, ids, action, cost, call, reason=reason)
    finally:
        os.close(fd)


def execute(root, config, ids, action, cost, call, *, reason=None):
    path = root/'项目进度.json'
    state = json.loads(path.read_text())
    custom = state.get('version')=='workflow-1'
    check((custom or state.get('version')==4) and not state['pending'], '只处理当前未送审片段')
    config = resolve(root,config)
    # Retrieval of an existing task must not depend on newly required creative files.
    check_plan(root,config,True,recovery=action in ('status','download'))
    plan = json.loads(config.read_text())
    part = plan['local_only']['part'] if custom else state['part']
    data = payload(root,plan,ids)
    signature = hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
    jobs = state.setdefault('jobs',[])
    attempts = [j for j in jobs if j['part']==part]
    job = attempts[-1] if attempts else None

    def save():
        tmp = path.with_suffix('.job.tmp')
        tmp.write_text(json.dumps(state,ensure_ascii=False,indent=2))
        tmp.replace(path)

    if action=='preview':
        return data
    check(action in ('reserve','retake','submit','status','download'), '未知操作')
    policy = limits(state.get('format')) if not custom and action in ('reserve','retake','submit') else {}
    if 'reference_audio_seconds' in policy:
        seconds = sum(float(subprocess.check_output(['ffprobe','-v','error','-show_entries',
                      'format=duration','-of','csv=p=0',str(root/name)]))
                      for name in plan.get('reference_audios', []))
        check(seconds<=policy['reference_audio_seconds'], '参考音频超过时长限制，先截取完整短句并重新审核')
    if action in ('reserve','submit','retake'):
        check_capacity(state,part,adding=action=='retake' or not job)
    if action=='retake' or not job:
        check(action in ('reserve','retake'), '请先预留，禁止跳过')
        auth = state['authorization']
        check(type(cost) is int and cost>0 and len(jobs)<auth['limit'] and
              sum(j['cost'] for j in jobs)+cost<=auth['budget'], '核对单次最高费用与剩余预算')
        evidence = retake_evidence(root,job,reason,call) if action=='retake' else None
        job = dict(part=part,cost=cost,signature=signature,
                   request_id=call('uuid')['request_id'])
        if evidence:
            job['retake_of'] = evidence
            action = 'reserve'
        jobs.append(job)
        save()
    check(job['signature']==signature,'参数已改变，先核对原任务')
    data['request_id'] = job['request_id']
    if action=='reserve':
        check(not job.get('id'), '已有任务，只查原编号')
        result = call('reserve',body=data)
        job['id'] = result['id']
        save()
    else:
        check(job.get('id'), '原预留响应丢失，须以相同参数恢复')
        result = call('inspect' if action=='submit' else 'status','--task',job['id'])
    if action in ('submit','reserve'):
        actual = dict(result['payload'])
        if 'deployment_id' in actual:
            check(result.get('deployment_id') and actual.pop('deployment_id')==result['deployment_id'],
                  '服务端部署编号不符')
        for k in ('module','request_id'):
            if k not in actual and result.get(k)==data[k]:
                actual[k]=result[k]
        check(result['id']==job['id'] and actual==data, '云端参数与审核版本不一致，停止')
    if action=='submit':
        auth = state['authorization']
        check(len(jobs)<=auth['limit'] and sum(j['cost'] for j in jobs)<=auth['budget'],
              '当前授权额度不足')
        check(result['status']=='reserved' and not job.get('attempted'), '禁止重复提交')
        job['attempted']=True
        save()
        result=call('submit','--task',job['id'])
    if action=='download':
        check(result['status']=='completed','任务尚未完成')
        out=root/'临时素材'/'原片'/f"{part:02}-{job['request_id']}.mp4"
        check(out.resolve()==out and not out.exists(),'请核对输出路径')
        out.parent.mkdir(parents=True,exist_ok=True)
        call('download','--task',job['id'],'--out',str(out))
        check(out.is_file() and out.stat().st_size, '未下载到原片')
        job.update(file=out.relative_to(root).as_posix(),sha256=digest(out))
    job['status']=result.get('status','uncertain')
    save()
    return job


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('episode')
    parser.add_argument('config')
    parser.add_argument('ids', type=Path)
    parser.add_argument('--action',choices=['preview','reserve','retake','submit','status','download'],default='preview')
    parser.add_argument('--cost',type=int)
    parser.add_argument('--reason', help='首拍成功但质量不合格的具体原因')
    args=parser.parse_args()
    print(json.dumps(run(args.episode,args.config,json.loads(args.ids.read_text()),args.action,args.cost,reason=args.reason),
                     ensure_ascii=False,indent=2))
