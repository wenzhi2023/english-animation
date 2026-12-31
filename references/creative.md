# V4 创作与独立看片

新写、重写和剧本盲审先读[编剧室流程](writing/room.md)，从 10–15 个种子筛到五案、三案，再完成七遍专项改稿。仅写剧本时不初始化、不回退、不进入拍摄。


新作第一阶段按[对照规范](benchmark.md)比较候选并预演，第四阶段封存初看后比较同类作品。新版将关键项的主要障碍纳入返修条件，评分不代替审批。

新建工程和明确回到第一阶段的 V4 工程使用 creative=2，须同时执行[新版试读与终剪检查](craft.md)。creative=1 旧工程继续沿用本页原有字段。精创、半自动和自动都检查。既有审批和原任务不转换，不为升级擅自 rewind。旧版只读回放用 narrative.py。不得把测试或回放当成历史审批。保留分段授权、原任务恢复、费用限制、用户定稿和媒体规则。

## 从角色出发

导演先核实年龄和允许类型。缺少系列资料时，在本技能按 cast.md 设计系列共同体验、搭档、场景和声音。先试同一件麻烦，让两人各做一次错误决定，记录欲望、习惯、盲点、预备动作、意外反应和换办法的动作。交换人物还能原样成立，就重新设计。写出互相干扰及交换主导的时刻。区分稳定设定和本集猜想。按工作区采纳规则准备专辑设定、演员登记和世界资料，齐备后再用 album.py 初始化。已有专辑从原件读取，不改正典。

## 第一阶段

先看最近三个已有集和同集旧稿。用 hypit media tile 加密关键动作，rea-video tiles 或 decompose 辅助拆看两条同类参考，逐段核对画面和声音。提炼观众何时比角色先知道、下一个问题怎样出现、声音如何影响选择，避免照搬角色或情节。在看不到画面的情况下不得声称完成。

先写五条机制不同的故事。每条用一段动作讲清具体愿望、障碍、错误、意外后果、最后回报和取舍。换道具、换位置或换词不算新机制。删除台词、笑声和解释，试讲仍能看懂才进入候选。排除违反年龄、时长或可拍性的方案。优先选择观众有下一步期待、角色不可互换、结尾能回溯的方案，说明其余落选理由。先完成最佳案的无声试读，再按 [专辑入口](album.md) 查库。让角色在需要交流时开口，词句不合适就换。示范与复练要改变判断或行动。故事型不强插答题。

在原故事 JSON 保留 direction、direct 与表演字段。加 development，以下字段都是实质内容，禁止用编号或换同义词凑数。

- author 写实际创作会话标识。silent 为无声复述，swap 写互换后哪里失效，language 写必须开口的理由，structure 与 ending 写机制和结尾方式。
- ideas 数组每项含 mechanism、want、obstacle、mistake、reversal、payoff、tradeoff。choice 精确指向一个 mechanism。
- cast 以实际角色 ID 为键，每项含 want、habit、blindspot、prepare、surprise、repair。独角戏写环境阻力。
- recent 以最近三集实际 EP 编号为键，各含 structure、ending、difference。references 数组每项含 name、at、end、mechanism、difference，时间用秒。结构和结尾同时重复必须重选。
- 每个 beat 加 flow。按下节记录事件，action 和 end 从 beat 继承。对白拍补 speechNeed。面向观众的互动问句写 challenge，紧跟 wait，再用确实改变状态并回答期待的揭晓。喜剧写 payoff。development.holds 对应下节长区间。

用 timeline.py 建稿。第一阶段同时 review 故事 JSON 与生成的创作方案.md。若预拍验证失败，改剧本，不要靠导演文字解释漏洞。

## 事件记录

使用同一套事件语法描述计划和实际发生的动作。两遍分别写，禁止复制。事件从 1 连续编号，end 是累计结束秒，第一拍从零开始。角色与观众分别记忆，不自动同步。每拍按行动前的知识检查 uses，再更新 world 和 notice。获得线索后才行动要分两拍。

```json
[
 {"end":2,"kind":"setup","action":"想开门，发现门把手太高","want":"出门","world":{"把手高度":"够不到"},"notice":{"a":{"cue":"指尖差一截","learn":{"把手高度":"够不到"}},"viewer":{"cue":"同框看见距离","learn":{"把手高度":"够不到"}}},"expect":["怎样够到"]},
 {"end":4,"kind":"attempt","action":"搬来矮凳","who":"a","motive":"站高些","because":1,"uses":{"把手高度":"够不到"},"world":{"凳子位置":"门边"}},
 {"end":6,"kind":"payoff","action":"站上去刚好碰到把手","because":2,"plant":1,"needs":{"凳子位置":"门边"},"world":{"把手高度":"够得到"},"answer":["怎样够到"]}
]
```

- world 只变更实体属性。needs 是可核实的前置物理条件。notice 键是演员 ID 或 viewer。cue 写可见视线、遮挡、声音或触觉。误判时写 misread 和具体误导线索。没有看见就不替角色写入真相。不得以“进展”代替实体。
- setup 建立愿望。choice、attempt 写 who、motive、uses、because。effect 和 payoff 也必须写 because 指向真实引发它的前拍。payoff 另用 plant 指向铺垫。讲不出两拍之间的因果就淘汰。reveal、reaction 表示新发现和身体反应。
- expect 和 answer 是同名问题数组。先回答已有问题，再提出下一问。观众提前知道答案时可让观众期待角色的反应。短暂情绪表演可在 anticipation 写具体期待。ask、wait、repeat、insert、bridge 不计作推进。wait.play 写独立判断任务或持续表演，不泄题。challenge 形如 {"mode":"help","who":"a","test":"出口位置"}。guess 不能已知，help 允许观众先知但求助者不能已知，choose 和 imitate 分别为选择和模仿。
- watch 返回超过五秒的复看区间。用 holds 数组逐段写 from、to、evidence，说明具体声音变化、用力或预测如何支撑等待。没有证据就删改。长镜头本身不判失败。
- 初看 findings 数组只列未解决的问题，含 at、code、evidence。即使结构检测没报错，动机、物理、视线、笑点、时机、语言或声音在看片时不成立也必须列出。不能凭笑声证明好笑。

## 第二至五阶段

2. 机位表每段除 frames、camera 外补中文 sightline、contact、continuity、soundCue、risk、fallback。用关键帧实际确认视线遮挡和接触顺序。若单镜无法表现重要动作，拆拍或简化，先改前置设计。前四项随 timeline.py 进入导演正文。review 含机位表、全套分段 JSON 和正文。preflight --ready 回读已核对文件，改版重审。不能凭猜测付款。
3. 原片逐段核听核看。单独建立初看.json 和对照.json，随当前任务下载的唯一原片送审。跨段从上一段实际尾态开始记录，必要时首拍标明可见的既有条件。片段无需完整闭环。技术可修偏差列入 discrepancy 并在第四阶段复查。决定性动作缺失不得以计划替代。
4. 先按因果剪辑、修对白并做完整声音。对双语成片重新独立初看，再比对。每版新目录。review 同时交初看.json、对照.json、观察.json、audit.py 的成片检查.json、双语版、无字幕版和 SRT。观察.json 按 pace.md 填八项及 beats，加 sha256 绑定双语版，responses 以 pace.py 每条 review 原文为键逐条写处置。可在观察文件附上已封存的 events 和 findings 运行 direction.py，阶段审核以初看原件为准。
5. 提交相同两版视频和字幕。只接受用户选定。所有步骤在 review 和 qc/approve 重查。上游改变后恢复同摘要文件或回退到对应步骤，保留旧版记录。

## 独立看片顺序

创作者不兼任初看者。使用独立且没有继承创作上下文的看片会话，只给实际视频与本节的观察要求。先静音看，后带声完整播放，核对动作前后和音效落点。不给剧本、导演意图、参考答案或前一版结论。若无法独立复核，明确未完成，不得换署名自批。初看者记录真实 reviewer 标识、sha256（视频文件）、retell、prediction、drop、sound、contrast（最意外的反差）、events、holds、findings。脚本不能验证看片人的独立性或主观判断。

```sh
python3 -B scripts/narrative.py 视频.mp4 初看.json
python3 -B scripts/narrative.py 原片.mp4 初看.json --fragment
```

封存原始观察再开放剧本，对照两条参考同类片段。另写对照.json，blind 与 story 分别是初看文件和故事文件的 SHA256。填写 sightline、motive、payoff、interaction、sound、discrepancy 和 unresolved 数组。区分观察与推测，检查删掉提问是否毫无影响，检查听声前后判断是否改变。未解决的主要问题阻止推进。修好后重新看片，不改写旧观察。详情参照 tests/test_narrative.py 中的离线全流程样例，其模拟数据仅用于接口测试。
