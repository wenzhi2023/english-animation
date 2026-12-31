# V4 创作模式

类型1映射到 situational v1。先运行 scripts/album.py 专辑目录 EP编号 读取已有模式。新作加 --format situational 查看路由，读输出 skill 指向的同级技能及其 references/contract.md。采用其情境编剧、导演与专项看片规则。选定无声动作后再 --bank。短答可只用一个完整单词，复练要有新动作或判断，稳定引导者可通过观察和保护贡献行动。专辑的建议时长和词数按情境调整，明确的用户要求优先。

只写剧本用 --format situational --draft 草稿.json。正式开工在原 --init 命令同时传 --format situational，后续沿用进度顶层 format。第一阶段故事包含同版 format，timeline 及正式审稿都执行专项检查。第四阶段把本类型的实片观察写进原有终剪评审。保留原编剧比选、独立看片、费用授权及全部五步。没有模式的旧工程不补字段。

扩展时只在 scripts/formats.py 注册可信同级目录和协议版本。validate.py 从标准输入读一份故事，失败退出非零，成功输出含 review 字符串数组的 JSON。不得根据剧本内容拼执行路径。升级须保留历史版本读取。课程资源接口不依赖注册表。

专辑根可选 固定搭档.json，例如 `{"situational":{"guide":"actor_a","learner":"actor_b"}}`。ID 来自已确认角色库。选题前先读取带 --format 的 context.fixed_roles，仅使用指定的引导者及探索者，写入 situation.teaching。--draft 及正式故事校验核对双方身份，--init 在进度顶层保存 fixed_roles 供续作使用。未配置的模式和既有工程不追溯改角。

## 类型1第一阶段动态预演

整集新送审遵循同级 english-animation-situational/references/animatic.md。故事 JSON、创作方案 Markdown、完整二维动态预演 MP4 一次交 stage.py review。先向用户展示能直接播放的动作预演，静态分镜仅辅助。只写稿、--draft 和已登记的旧待审包不补交。确认时按原流程核对全部文件摘要，历史 preview 保留预演摘要，后续制作不依赖本地预演副本。确认创作方案不自动采纳预演媒体或授权拍摄。
