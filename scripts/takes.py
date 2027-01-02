"""Shared segment policy for all animation formats."""
from stage import check, digest, resolve

MAX_TAKES = 2


def authorization(total, budget, reply, limit='auto'):
    check(type(total) is int and total > 0, '请核对段数')
    maximum = total * MAX_TAKES
    if limit == 'auto':
        limit = maximum
    check(str(limit).isascii() and str(limit).isdecimal()
          and total <= int(limit) <= maximum and str(budget).isascii() and str(budget).isdecimal()
          and int(budget) > 0 and reply.strip(), '请核对段数、次数上限、费用上限和授权依据')
    return dict(limit=int(limit), budget=int(budget), reply=reply)


def check_capacity(state, part, *, adding):
    retired = [j for event in state.get('history', []) for j in event.get('retired_jobs', [])]
    jobs = retired + state.get('jobs', [])
    check(1 <= part <= state['total'], '分段编号越界')
    check(sum(j['part']==part for j in jobs) + int(adding) <= MAX_TAKES,
          '本段已达两次上限，不能借用其他段次数')


def retake_evidence(root, job, reason, call):
    check(job and job.get('attempted') and job.get('id') and
          job.get('status') in ('completed','failed'), '先查原任务，未确认终态不可补拍')
    evidence = dict(id=job['id'], status=job['status'])
    if job['status']=='completed':
        check(reason and reason.strip(), '成功片段补拍须填写质检不合格原因 --reason')
        check(job.get('file'), '先下载原片并完成质检')
        raw = resolve(root,job['file'])
        checksum = digest(raw)
        check(raw.stat().st_size and job.get('sha256',checksum)==checksum, '原片已变更或为空')
        evidence.update(reason=reason.strip(), sha256=checksum)
    remote = call('inspect','--task',job['id'])
    check(remote.get('id')==job['id'] and remote.get('status')==job['status'],
          '远端原任务状态不符，先核对原编号')
    return evidence


def review_source(root, state):
    jobs = [j for j in state.get('jobs',[]) if j['part']==state['part']]
    check(0 < len(jobs) <= MAX_TAKES, '核对本段任务数量')
    job = jobs[-1]
    if len(jobs)==2 and jobs[0].get('status')!='failed':
        evidence = job.get('retake_of',{})
        check(evidence.get('id')==jobs[0].get('id') and evidence.get('reason')
              and evidence.get('status')=='completed', '缺少首拍质检不合格记录')
    check(job.get('file') and job.get('status','completed')=='completed', '缺少本段当前任务原片')
    raw = resolve(root,job['file'])
    if 'sha256' in job:
        check(digest(raw)==job['sha256'],'原片摘要不符')
    return raw
