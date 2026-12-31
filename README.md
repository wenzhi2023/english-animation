# English Animation · 英语启蒙动画导演

V4 新作先执行[创作比选、认知检查与独立看片](references/creative.md)。本技能负责系列、角色、表演、故事和选词。新集先选有趣的故事，再从 english-album 选适龄词汇和句型。以下基础格式需按新流程补齐，旧审批不回填。


面向 3–8 岁儿童的 Codex Skill。用原创角色和短剧练习英语，支持 30、45、60、75 秒，默认 45 秒。按 15 秒规划素材，剪辑时长灵活，可按专辑选择审核模式。

## V4 专辑入口

[五步流程与三种模式](references/album.md) 支持精创、半自动和全自动审核路由。第一阶段提供只读预览、初始化和进度管理，默认半自动。[第二阶段](references/production.md) 提供故事时间表、分段导演配置和授权生成工具。旧工程继续使用下方九步流程。

V4 第四、五步按 [第三阶段混剪与复核](references/repair.md) 执行。支持逐句补录、帧级剪辑、双语字幕和导出音轨偏移检测。剪辑需要 NumPy 和 Pillow。

第三阶段支持[原片排查与成片复核](references/audit.md)，包括样音复读、错词、角色音色、嘴部变化和双语字幕检查。

**第四阶段 · 待开发**。批量制作、跨集并发调度、批次预算与异常恢复、集中审核和批量交付。

## 安装

需要 Git、Python 3.11 或更新版本、FFmpeg 和 ffprobe。图片优先原生生图，没有原生能力时用声影，视频生成需要同级目录下的 [声影 Skill](https://github.com/wenzhi2023/ShengyingSkill) 和有效授权。仅策划故事时无需视频额度。

在尚未安装本技能时运行以下命令。已有版本请先备份个人配置。

```sh
git clone https://github.com/wenzhi2023/english-animation.git ~/.codex/skills/english-animation
cd ~/.codex/skills/english-animation
python3 -B scripts/studio.py --help
```

最后一条命令用于检查声影入口，需要先安装到 ~/.codex/skills/shengying。使用环境变量 SHENGYING_API_KEY 或本地声影私有配置，切勿把密钥写入仓库。视频生成可能消耗额度。

## 开始创作

1. 修改 config.json 中的 project 和 cast，分别指向系列目录和其中的角色库。仓库仅含示例设定，不含角色图片、声音或剧集。
2. 在 Codex 新会话中输入「使用 $english-animation 为我的原创系列准备角色库」。已有素材可提供角色.json、全员.png、单人四视图 PNG 和标准 WAV。
3. 输入「使用 $english-animation 设计五个 45 秒的故事，练习 on、under、behind。先给我看选题」。
4. 旧版逐步确认选题、剧本、选角、文字分镜、仅供人阅读的九宫格、彩色关键帧、导演提示词、分段制作和后期。续作时提供剧集目录。

## V3.0 创作指南

从[故事结构](references/story.md)选择开场与反转，用[喜剧表演](references/comedy.md)和[情境英语](references/english.md)设计可预测的动作，在[视听设计](references/directing.md)和[创作质检](references/quality.md)阶段复核音画与学习线索。完整规则见 [SKILL.md](SKILL.md)。

## 离线检查

每段在第 5 步出一张九宫格供人理解剧情。第 6 步起只用独立素材，不把阅读图拆格、上传或写进导演提示词。旧记录保留，续作遇到旧引用先另存新方案，重新编号、核对并送审。

- 第 7 步使用 `python3 -B scripts/stage.py 剧集目录 review 分段.json 提示词.txt 审阅单.md`，一次列全各段文件。配置示例字段见[分段检查](references/editing.md)。
- 第 8 步提取上一段已审尾帧后，上传、复用或预留前执行 `python3 -B scripts/preflight.py 剧集目录 分段.json --ready`。此命令只检查本地文件，不会创建云任务。
- 运行 `python3 -B -m unittest discover -s tests` 进行离线回归。
