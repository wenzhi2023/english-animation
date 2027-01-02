# 独立创作入口与公共接口

类型 Skill 自行定义适用范围、创作规则、审核顺序和入口。工具库不扫描、注册或选择类型。媒体校验、配音、剪辑工具按需使用。

## 自定义阶段

在类型自己的脚本中将可信公共库 scripts 目录加入 sys.path，再调用下面的接口。阶段名、版本及检查函数由类型代码提供。请为不同的流程版本声明清晰的边界。

```python
from workflow import step

def validate(name, paths):
    if name == '文稿' and not any(p.suffix == '.md' for p in paths):
        raise SystemExit('需要文稿')

def run(folder, action, *args):
    return step(folder, {'id':'demo','version':1}, ['文稿','交付'],
                action, *args, validate=validate)
```

init 新建项目，review 接收文件路径，approve 接收用户确认原话，status 只读。送审和批准都调用 validate，校验失败须抛异常。每个项目只有一份项目进度.json。自定义流程使用 workflow-1，最终记录兼容交接工具的 9/10 编码。课程 usage 仍读取 V4 工程。

自定义流程如需分段生成，在拍摄前一个阶段一并核准全部分段 JSON 和提示词。进入拍摄阶段后调用 `run("authorize", 段数, 预算, 授权依据)`，可追加更低的总次数上限。按[公共拍摄规则](production.md)调用 generate.py，以已审配置 local_only.part 区分片段。自定义流程的专项验收由 validate 执行。拍摄阶段批准后授权失效。

## 可选 V4 制作流程

需要现有五步、分段授权和创作检查的类型，在可信同级目录 english-animation-<id> 放 SKILL.md 和 v4.json，例如

```json
{"format":{"id":"demo","version":1}}
```

类型调用 scripts/album.py 专辑目录 EP编号 --format demo，按需加 --draft 草稿、--bank 或 --init。已有剧集按记录版本继续。不要从素材或工程安装代码。类型目录与脚本须为受信任的真实文件，外部技能入口可软链到它们。

适配脚本从标准输入接收 JSON，标准输出一份 JSON，失败非零退出。

- scripts/validate.py 接收故事，返回含 review 数组的报告。
- roles 为 true 时，scripts/roles.py 接收 album 绝对目录和 cast ID 数组，返回角色映射或 null。续作沿用 fixed_roles 快照。检查时接收 roles 和 story，成功输出 null。
- review_phases 为需要专项检查的阶段编号数组。scripts/review.py 接收 phase 和 paths 绝对路径数组，可返回 preview 路径子集，仅保留审批摘要。送审和批准都要通过。
- production 可指定 reference_audio_seconds。所有类型统一使用公共库的每段两次上限，类型配置不能增加次数。
