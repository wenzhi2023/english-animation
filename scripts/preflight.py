"""Offline validation of local video plans. Never uploads or reserves."""
import argparse
import json
import re
from pathlib import Path

from dialogue import validate
from stage import check, digest, review_path

BOARD = re.compile(r'九宫格|九格|九宮格|故事板|分镜网格|story[ _-]?board|3\s*[×x*]\s*3', re.I)


def approved_boards(root):
    state = root / '项目进度.json'
    if not state.exists():
        return set()
    return {h for entry in json.loads(state.read_text())['history']
            for name, h in entry.get('files', {}).items()
            if (entry.get('phase') == 2 and BOARD.search(name))
            if Path(name).suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp'}}


def check_plan(folder, config, ready=False, *, recovery=False):
    root = Path(folder).resolve()
    path = review_path(root, config)
    plan = json.loads(path.read_text(encoding='utf-8-sig'))
    check(plan.get('module') == 'video' and plan.get('task_type') == 'reference_to_video',
          '请提供本地多模态视频分段配置')
    check(isinstance(plan.get('prompt_file'), str), '缺少提示词文件')
    prompt = review_path(root, root / plan['prompt_file'])
    validate([prompt])
    text = prompt.read_text(encoding='utf-8-sig')
    check(text.strip(), "导演正文为空")
    check(not BOARD.search(text), '移除导演正文中的故事板说明，按实际素材重排编号')
    check(text.count('“') == text.count('”'), '对白引号未配对')
    spoken = re.findall(r'“([^“”\n]*)”', text)
    outside = re.sub(r'“[^“”\n]*”', '', text)
    check('“' not in outside and '”' not in outside, '每句对白单独使用成对中文双引号')
    check(not re.search('[a-zA-Z]', outside), '正文引号外有英文，请用中文标注镜号、重音和表演')
    for sentence in set(spoken):
        if spoken.count(sentence) > 1:
            print('请核对重复对白是否为剧本安排：', sentence)
    check(not any(k in plan for k in ('image_ids','video_ids','audio_ids','image_id','prompt')),
          '本地配置不得混用远端 ID 或内嵌正文')
    local = plan.get('local_only', {})
    tail = local.get('previous_tail')
    check(isinstance(local.get('part'), int) and local['part'] >= 1, '请填写 local_only.part')
    check(bool(tail)==(local['part']>1), '首段不传尾帧，续段须提供实际尾帧')
    boards = approved_boards(root)
    if ready:
        state = json.loads((root / '项目进度.json').read_text())
        if state.get('version')=='workflow-1':
            check(state.get('authorization') and 0 < state['cursor'] < len(state['steps'])
                  and state['stage']==state['steps'][state['cursor']]
                  and local['part']<=state['total'], '自定义阶段缺少拍摄授权或分段无效')
            approved = next(e['files'] for e in reversed(state['history']) if 'files' in e)
        else:
            check(state['stage']==8 and local.get('part')==state['part'], '配置不是当前待制作片段')

            check(state.get('version')==4,'拍摄需要 V4 工程')
            from album import verify
            verify(root, state)
            check(state['phase']==3 and state.get('authorization'), '缺少本集生成授权或已结束生成')
            if not recovery:
                from creative import ready as verify_creative
                verify_creative(root,state)
            approved = next(e['files'] for e in reversed(state['history']) if e.get('phase')==2)
        for source in (path,prompt):
            check(approved.get(source.relative_to(root).as_posix())==digest(source),
                  '配置或正文未通过拍摄设计审核，请重新送审')

    total = 0
    for key, label, limit in [('reference_images','图',9), ('reference_audios','音频',3),
                              ('reference_videos','视频',3)]:
        refs = plan.get(key, [])
        check(isinstance(refs, list) and len(refs) <= limit and
              all(isinstance(f, str) and f for f in refs), f'{key} 格式或数量不符')
        if key == 'reference_images':
            check(refs and len(set(refs)) == len(refs), '需要不重复的独立参考图')
            if local.get('part', 1) > 1 or tail:
                check(tail and tail in refs, '请在参考图中保留上一段实际末帧位置')
        total += len(refs)
        for name in refs:
            file = (root / name).resolve()
            check(not BOARD.search(name) and not BOARD.search(file.name), '故事板仅供人阅读，不能用作模型素材')
            if not ready and name == tail and not file.exists():
                continue
            check(file.is_file(), f'素材缺失：{name}')
            actual = digest(file)
            check(actual not in boards, '检测到阅读图的同内容副本')
            expected = local.get('sha256', {}).get(name)
            if name != tail:
                check(expected, f'缺少素材摘要：{name}')
            if expected:
                check(actual == expected, f'素材发生变化：{name}')
        if label != '视频' or refs:
            numbers = {int(n) for n in re.findall(label + r'\s*(\d+)', text)}
            check(numbers == set(range(1, len(refs)+1)), f'{label}编号与引用列表不一致')
    check(total <= 12, '参考素材合计超过 12 份')
    return total


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('episode')
    parser.add_argument('plan')
    parser.add_argument('--ready', action='store_true')
    args = parser.parse_args()
    print('已核对素材数', check_plan(args.episode, args.plan, args.ready))
