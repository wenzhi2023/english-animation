# English Animation · 英语启蒙动画导演

面向 3–8 岁儿童的 Codex Skill。用原创角色和短剧练习英语，支持 30、45、60、75 秒，默认 45 秒。每段 15 秒，每步由创作者审核。

## 安装

需要 Git、Python 3.11 或更新版本、FFmpeg 和 ffprobe。图片生成需要 ImageGen，视频生成需要同级目录下的 [声影 Skill](https://github.com/wenzhi2023/ShengyingSkill) 和有效授权。仅策划故事时无需视频额度。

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
4. 逐步确认选题、剧本、选角、文字分镜、九宫格、彩色关键帧、导演提示词、分段制作和后期。续作时提供剧集目录。

## V2.0 创作指南

从[故事结构](references/story.md)选择开场与反转，用[喜剧表演](references/comedy.md)和[情境英语](references/english.md)设计可预测的动作，在[视听设计](references/directing.md)和[创作质检](references/quality.md)阶段复核音画与学习线索。完整规则见 [SKILL.md](SKILL.md)。
