# 一切用户可见的操作都是算子：窗口、命令行、Python 控制台与控制端口，以及 mcp 是它的四个前端

Python API 必须能做到 GUI 能做的任何事：动作编辑、烘焙、导入导出。因此每个用户可见的操作都实现为一个**算子**：GUI 从键位或菜单调用它，Python 从脚本调用同一个算子，GUI 层不含任何业务逻辑。

## Considered options

- **GUI 优先，之后再抽出 API**：最常见的做法，也是「API 做不到某些事」这一结果的唯一来源，直接违反本决策。
- **GUI 与 API 各自实现一套**：两套逻辑必然漂移。

## Consequences

- 算子必须区分 invoke（需要交互上下文，如鼠标位置、当前选择）与 execute（纯参数驱动）。无头环境只走 execute，这是 CLI 能跑通同一批逻辑的前提。
- 撤销栈由算子负责压入，因此撤销在无头模式下同样工作。
- 工程文件必须能表达算子所需的全部状态，否则 API 无法完成 GUI 能做的事。
- 算子的名称与参数一旦公开就是兼容性承诺，需要像文件格式一样管理版本。
- 代价：算子层必须提前设计，不能"先写 GUI 再抽 API"。第一个里程碑恰好是纯 CLI，这件事被强制满足。

## 补记（2026-10-02）：`--help` 与 `--help <算子>` 合起来才是完整的帮助契约

算子的名字 + 参数表曾被渲染在同一份全局帮助里，于是"这里有哪些算子"这个问题要在几百行参数说明里找答案；参数说明也长成了工程过程的载体（哪一票做了什么、哪条测试钉着它）。用户读帮助是为了用工具，不是为了读过程。

决定：`--help` 是两段式的。

- `mmdm --help`：算子名字 + 一句用户语义的摘要。它回答"这里有哪些算子"，不是参数手册。
- `mmdm --help <算子>`（与 `<算子> --help`、`help <算子>` 等价）：该算子的完整参数表 + 面向用户的说明。

**Consequences**

- 这两份文本用用户语言写：不出现 ADR 编号、票号、测试文件名与路径、实测数字、退出码术语、内部符号名与头文件名。"为什么这样定"住在本目录，"当时发生了什么"住在票面，帮助里两样都不留，也不搬进 `docs/`。
- 判据只判行为与集合：帮助无副作用（不执行算子、不在磁盘上留文件）、某算子的帮助渲染出的参数名集合等于注册表声明的集合、GUI 的面板与命令行的帮助逐字节相同。措辞不写判据：它靠用户反馈迭代，没有"一次性钉住"。
- GUI 与命令行共用同一份用法文本，不给维护者另开一条携带内部引用的帮助通道。
- 算子的名称与参数仍是兼容性承诺（见上文的 Consequences）：本补记只改这两段文本的形状与内容。

## 补记（2026-10-03）：同一个非法参数组合在所有入口给出同一个结论

算子的名称与参数是兼容性承诺（见上文 Consequences）。这条补记说的是非法组合那一半：同一个越权的 `--substeps` 在所有入口必须给出同一个结论，即拒绝，不能「发一条 WARN 再往下跑」。

原来的形状：`bake` 收下 [1, 1024] 里的任意值，只发一条 `bake.substeps_not_in_profile` 的 WARN 就继续（rc=0），而 `dump_bones` / `physics_probe` / `eval_probe` / `export_abc` / GUI 时间轴一律拒绝。同一个非法组合在两个入口是两个结论，这就推翻了「入口之间可以互相替代」这个假设。今天五个 CLI 入口的判词是同一条（共同的那几句逐字相同，由 `tests/test_29_silent_flags.py` 的 `REFUSAL_HEAD` 钉住；`dump_bones` 与 `physics_probe` 在后面多一句「改 Profile 本身」的指路），GUI 那条按「点名 flag + Profile + 允许集合」判（判在会话那一层）。`bake` 的拒绝发生在建输出目录之前，所以拒绝等于什么都没做。

如实记还没统一的那半：退出码仍有两族。拒绝发生在算子执行期时是 rc=1（CLI 入口把 `result.ok` 翻译成 `0 : 1`），发生在解析期或 flag_scope 时是 rc=2（解析期那两处）。实测：`--substeps 3` 在 `bake` / `dump_bones` / `physics_probe` / `eval_probe` / `export_abc` 上都是 rc=1 且判词相同，而 `bake --physics off --gravity 0,-98,0` 是 rc=2（flag_scope 拒绝）。统一它要动 CLI 入口的全局约定，超出这条补记的射程。

是否改变产物语义：否。只改 CLI 契约（同一个非法组合从 rc=0 + WARN 变成非零 + 判词）；字节墙不需要重新生成，`--check` 17 条产物 0 条不同（证明没有误伤）。

## 补记（2026-10-03）：算子的产物也要有身份

上文 Consequences 说「算子的名称与参数一旦公开就是兼容性承诺，需要像文件格式一样管理版本」。这条补记把产物那一半补上：`physics_probe --output` 的 JSON 今天带 `"schema": "mmdm.physics.probe/1"` 与 `"version": 1`，两半必须一起出现（只给一半等于没有身份）。旧产物两个都没有，所以「缺 schema/version」只有「旧格式」这一个确定的读法。

射程写清楚：每一份探针 `--output` 都带它；`--ground-truth` 写的是 bake 的交换格式（它必须与 `bake --ground-truth` 逐字节相同，ADR-0022 那条修订的判据就是这条），所以它自己不带头，身份属于 bake 那一份。判据在 `tests/test_77_probe_world_and_identity.py` 的 `EveryProbeOutputCarriesItsFormatIdentityTest`（形状那一半 + 红臂：摘掉 `version` 就点名少了哪一半）。

产物语义：是（B 类）。6 条 `probe/synthetic:*` 的 JSON 多了两个顶层字段；摘掉这两个字段之后它们与改动前逐格相同（这就是「只是加了身份、没有换世界」的证据）。

## 补记（2026-10-03）：「不读 profile 文件」的算子怎么对待 `--profile`

`physics_selftest` 是另一个独立世界：它的配方编译在二进制里（帧率 30、重力 `(0, -98, 0)`、默认 `N=2`、自己的地面盒与两个单位盒），它不读任何 profile 文件。它今天每次跑都先用一条 INFO 把这件事说出来（读者不必靠读源码才知道「这里的数不是 bake 那个世界里的数」）。

`--profile` 因此是三态（`src/physics/physics_selftest_operator.cpp`）：

- 读不到（名字查不到、路径打错、文件坏了）：既有的点名 WARN、rc=0。对不读 profile 文件的算子，「读不到」与「没有」是同一件事（仓库内既有调用方就是这么传的，`tests/test_01_cli.py` 三处断言 rc=0）。
- 读得到但配方常量不一致（frame_rate / gravity / 默认 N）：点名拒绝（逐项列出不一致的字段）。那份 profile 会给出另一个世界，而这个算子无法履行它。「接受并忽略」会让同一个 flag 在 bake 上是另一个结果，而读的人看不出来。
- 一致：既有的点名 WARN（"NO effect" 仍然成立，算子不读 profile 的任何字段）。

拒绝落在 rc=1，不是 rc=2。这与上文那段「退出码仍有两族」一致：它发生在算子执行期，拒绝的是已解析的输入，不是 flag_scope（那一族判的是「被静默忽略的 flag」，这里不是，它被拒绝了）。要把它升成 rc=2 就得声明 `flag_scope_error`，那会打破既有断言 rc=0 的调用方。不要为了统一而把这条搬进 flag_scope。

判据：`tests/test_77_probe_world_and_identity.py` 的第三世界那一族（点名 INFO 在每一次跑里都有；四种「读不到 / 一致」仍然 rc=0；常量不一致的一份是 rc=1 且逐项点名）。产物语义：是（`physics_selftest` 的 stdout 多一行点名；数值、判定、rc 都不变）。

## Note (2026-10-03): interface text is English and is not translated; window text goes through one catalog

The decision above puts the operator in front and the front ends behind it. What follows is that same decision seen from the side of the words it prints, and it draws one line.

There are two kinds of text, and only one of them is translated.

- **Interface text**: help, diagnostic lines, report lines, and the verdicts the control port and the Python console print. It is English, and it is not routed through translation. It is a contract: a caller compares the line it received against the line it expects, byte for byte, so a locale-dependent line would make the contract unspecifiable. Identifiers in source are English for the same reason.
- **Window text**: menu items, panel titles, button labels, status bar labels. It goes through one language catalog: a stable key mapped to text, with one implementation that looks a key up. The key is the name in the source; the text is not.

Qt's own translation mechanism is not used. The Qt on this machine ships the base module only, with no tool that compiles translation files, and the compiled form is binary, which cannot be reconciled with documents that have to be reproducible byte for byte (ADR-0016).

This does not weaken the first note above: help is interface text, so the window and the command line still render it identically. What goes through the catalog is the window's own labels, not what the operator says.

This closes the line this ADR already drew instead of opening a new one. The refusal line is the clearest case. The rule established above is that one implementation unit gives one verdict, so one illegal combination gets one answer. Today that answer is written twice: once where the window reports it, once where the command line reports it. The two have already drifted into different sentences that mean the same thing. With three front ends (the window, the command line, and the Python console together with the control port), a text written per front end is three texts, three places to keep in step, and three chances for an external caller to be told three different things about one refusal. So the line belongs to the implementation unit, is written once, and is printed identically everywhere. Because a refusal also carries the same exit code everywhere (ADR-0024), a caller can match on the line or on the code and get the same answer. The language rule is not a new policy about translation. It is the rule "a front end is not an implementation unit, it is a call site" applied to the words as well as to the logic.

**Consequences**

- Source under the window carries interface text in English. Window text is looked up by key, so changing a wording is changing the catalog and not the code.
- Interface text is part of that front end's contract, and it is judged on behaviour and sets rather than on wording; the wording is iterated from user feedback (the first note above).
- A catalog entry no call site uses, and a call site whose key is not in the catalog, are both defects, and both are found by comparing the two sets against each other in both directions.
- Strings that Qt itself supplies, the buttons in a file dialog for instance, are not translated in the first version. This is accepted and stated in the documentation rather than silently left; pulling Qt's translations into the package is registered as future work.
- Comments are neither interface text nor window text, and this note does not reach them.

## 补记（2026-10-07）：前端从三个变成四个；mcp 是控制端口的客户，不是第四条执行路径

上文那句「三个前端」是当时的实数，今天是四个：窗口、命令行、Python 控制台与控制端口，以及 mcp。

第四个与另外三个的差别要写清楚：它不新增执行路径。mcp 是给外部 Agent 的那一面（一份包装程序 + 一份随包生成的 SKILL），它发的请求只有控制端口协议这一种，所以它调的每一样东西仍然是上面那两个执行单元（算子与会话命令）经同一条线到达同一个会话。它既不实现 MCP 协议，也不自带一份算子表，名字与参数表的唯一来源仍然是注册表（ADR-0026）。

多一个前端，代价落在文本上，不在实现上。上一条补记（interface text 那条）已经算过这笔账：一个前端一份措辞就是一处必须保持同步的地方。前端从三变四让那笔账多一份，所以那条规则在这里不变，只是更值钱：措辞属于实现单元，一个实现单元给一个结论，四个前端把它逐字节相同地印出来。上一条补记里写下的「三个」是那一日的实数，不改。历史不重写。

## 补记（2026-10-12）：执行单元只有一个

上一条补记里写着 mcp "调的每一样东西仍然是上面那两个执行单元（算子与会话命令）"。执行单元今天只有一个：会话命令层已被移除，一切用户可见的操作都是算子（见 0041）。

那句"三个前端 / 四个前端"里的「前端」也不再是本仓的分层：分层是算子层与界面层两层，Python 不属于任何一层，它是每一层各自的出口（`mmdm` 与 `mmdm_gui`）；窗口、命令行、控制端口与 mcp 各有自己住的那一层。

这条补记只说明旧措辞的哪一半过期，不改上文任何决定：菜单仍然是薄接线，算子仍然是唯一实现单元。

## 补记（2026-10-18）：视图状态也欠着算子那一半 —— 技术障碍已经消失

正文那句「Python API 必须能做到 GUI 能做的任何事」是本仓的验收标准，而它今天还有一处不成立：编辑器相机（轨道 / 平移 / 推拉 / 对齐会话相机）、面板与 dock 的显隐、语言开关，都是**宿主面方法**，没有算子名；能力清单那条判据把它们逐条排除在外（它们只进前端记录，不进会话账）。

原因是**当时做不到**，不是决定变了：界面层注册算子那件事落地之前，算子只能住在会话库的声明表里，而"窗口自己那几格"够不到那张表，于是只能长成宿主面方法。0041 那条补记把界面层注册算子、以及"一条算子的一行 = 声明 + 实现"都落地了，障碍因此整个消失——一张清单一条实现，界面层的算子不比别处的算子特殊。

所以这一条的结论从「做不到」变成「欠着」：

- 新东西不再走那条老路：渲染的三个显示开关（手柄 / 网格 / 坐标轴）从一开始就是算子（0044），它们改的是**画出来的东西**，也就是那条渲染算子的产物。
- 余下三样（相机 / 面板 / 语言）记成一张票。在那张票落地之前，能力清单里那句"窗口里能做出来的每一件改动都有算子名"对它们仍然是一个洞——这是**已知的**洞，不是判据的误报，也不许把它当成"这类事本来就不该是算子"的依据。
- 那张票的形状：能力清单加行、窗口路径的白名单收窄（直调点变成算子调用）、词汇表里"视图状态"这一类要么消失、要么改成"算子能改、只是不进撤销栈与工程文件"。

## 补记（2026-10-22）：界面层没有"只是端口的"只读请求；internal 也有一份文档，仍不是承诺

上文那句「菜单仍然是薄接线，算子仍然是唯一实现单元」在界面层还有两处没做到：控制端口的 `widgets` 与 `window` 两条只读请求不是算子，而"窗口自己的事"里有一半（接指针与按键、点大纲那一行、按一个菜单项、在控制台跑一段、关窗、读活控件、让画面跟上）连名字都没有 —— 它们只住在窗口验收器械的一条自有文法里，只有那一台器械够得到。那条文法是产品里唯一一处"不是算子"的界面，同一件事因此有两个写法（`frame:30` 与 `set_frame`）。

决定：

- **窗口自己的事也有算子名。** 那一半长成界面层的算子，多数 `Internal`；器械那条自有文法整套退役，器械改收一份脚本，脚本经这一层自己的 Python 出口驱动窗口。判据里"控件读数 vs 答案"的比对不再由器械自己推导，读的是两条算子各自的答案。
- **只读请求由一条读数算子背书。** `widgets` 这个名字既是算子也是端口那条请求，一份实现两个面；端口的 `window` 块留在端口那一侧（它带端口的自有计数与模态状态，算子够不到那几格）。
- **`Internal` 也有一份随包文档（`PYTHON-API-INTERNAL.md`），但它仍然不是承诺。** 名字可以改、可以删，不换号。理由是那半件事今天已经成立（内部算子经控制端口本来就叫得动），而没有一处文本说得出它们存在 —— 一个拿着包的 agent 因此点不动一扇活窗口。文档补的是"这一版有哪条"，不是"明年还有哪条"。

**后果**

- "有文档"与"是承诺"从此是两件事，词表里**可见性**单独成词：`Visible` 进 `--help` / `PYTHON-API.md` / 随包文本，`Internal` 只进那份内部清单。
- 三条随包文本（PYTHON-API / SKILL / CONTROL-PORT）的渲染源不变，包里多一份文件、清单多一条、打包验收多一条逐字节对账。
- 一份新增的 Internal 算子只让那份清单自己多一节，没有人要跟着改一个字。
