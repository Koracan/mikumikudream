# ADR 摘要

每条 ADR 一句话讲它的中心思想。本文件只是索引：定论、理由与适用域以各 ADR 原文为准。

- [0001 放弃对 MMD 物理的逐位忠实](0001-abandon-bit-exact-mmd-physics.md)：不复刻 MMD 物理到数值等价，只承诺"大体效果一致"，并把确定性（同二进制 + 同输入 ⇒ 逐位相同）立为失去外部锚点后唯一的信任来源。
- [0002 IO 用 nanoem，求值用 saba，烘焙与控制骨架自研](0002-absorb-saba-source.md)：按许可与"写侧必须语义无损"划分第三方边界 —— 读侧交 vendored nanoem，写侧自研，求值器以 saba 为起点改写。
- [0003 独立应用：Qt 外壳 + 自研 operator/keymap/undo 内核](0003-standalone-app-qt-rhi.md)：做独立应用（Qt 6 外壳 + Qt RHI 视口），"像 Blender"的实质是自研的 operator / keymap / context / 撤销栈内核，而不是控件库。
- [0004 烘焙 = 塌陷为纯 FK，且必须抵消消费者的二次求值](0004-bake-collapses-to-pure-fk.md)：烘焙把求值结果固化为纯 FK、并对付与写逆变换 —— 键空间值由**一次解析式换算**写出（用同一次求值里的真 base 与真付与量），替掉了"写候选 → 重放 → 比残差 → 回写"的数值迭代；「在 mmd_tools 中重放一致」保留并要由自动化看着，「在 MMD 中重放一致」已撤销。
- [0005 以 MIT 发布，并在 GitHub Release 分发二进制](0005-mit-license-and-binary-distribution.md)：以 MIT 发布并分发二进制，因此 Qt 6 必须动态链接（LGPLv3），而第三方声明的必备清单以仓库根的 `THIRD_PARTY_NOTICES` 为唯一出处。
- [0006 自研工程文件格式，永不写出 .pmm](0006-own-project-format-never-write-pmm.md)：工程文件用自研文本 JSON + 相对路径引用外部资产，`.pmm` 永不写出、只作未来的只读导入候选 —— 不把项目押在别人的内存布局上。
- [0007 一切用户可见的操作都是算子：窗口、命令行、Python 控制台与控制端口，以及 mcp 是它的四个前端](0007-operators-are-the-api.md)：每个用户可见操作都实现为算子，四个前端调用同一个它，前端层不含业务逻辑；`--help` 与 `--help <算子>` 合起来才是完整的帮助契约（补记）；第四个前端 mcp 只是控制端口的客户，不新增执行路径（补记）。
- [0008 内部坐标系与单位沿用 MMD](0008-mmd-coordinate-system-internally.md)：内部一律用 MMD 的坐标系与单位（左手系、Y-up、1 单位 ≈ 8cm），只在导入/导出的边界做转换。
- [0009 起始帧的物理初态：动画姿态 + 零速度，且起始帧内不推进物理](0009-start-frame-physics-initial-state.md)：起始帧是显式概念、与「帧 0」区分开，且「任意帧 = 从起始帧连续跑到该帧」成立；「初态 = 该帧动画姿态」与「起始帧内不推进物理」已由 0022 的预滚取代，「MMD 渲染态从起始帧的动画姿态与零速度开始」降级为本仓无法复核。
- [0010 导出面零开销：消费者只需要未修改的 PMX 与烘焙后的动作](0010-zero-overhead-export-surface.md)：交付面只有未修改的 PMX + 烘焙 VMD（+ 可选 ABC），内部构造一律不出现，任何塌陷不成纯 FK 的功能不许进入交付路径。
- [0011 未编辑的 FK↔IK 往返逐位恒等：惰性接管](0011-fk-ik-round-trip-is-bit-exact.md)：FK→IK 转换只建立约束、惰性接管，只有被真正动过的帧才解算覆盖，从而未编辑的往返逐位等于原始 FK。
- [0012 撤销 = 原样恢复编辑数据，事务 = 一次手势的异构 delta 列表](0012-undo-restores-the-edit-data-as-recorded.md)：撤销由算子动词按记录原样恢复编辑数据、宿主在一次手势上开合事务，撤销后派生量与求值结果统一重算。
- [0013 运行期相对 exe 定位嵌入的 CPython，编译期的 home 降级为回退](0013-runtime-finds-its-python-relative-to-the-exe.md)：运行期先找 exe 旁的 `python/`，编译期的 `MMDM_PYTHON_HOME` 只作可见的回退，两侧 ABI 不一致时报错而不挑一个。
- [0014 便携数据落在 exe 旁；不可写时落用户目录](0014-portable-data-lives-next-to-the-exe.md)：数据根默认取 exe 旁目录（真写一次来判断可写性），不可写时可见地退到用户目录而不崩，并留 `$MMDM_DATA_DIR` / `$MMDM_DATA_MODE` 两个逃生口。
- [0015 发布构建不烘构建机的绝对路径](0015-the-release-build-carries-no-build-machine-path.md)：发布/便携构建把编译期 home 烘成空串、期望 ABI 改从 pin 取，让"包里没有构建机绝对路径"成为会红的断言。
- [0016 行尾是接口的一部分](0016-line-endings-are-part-of-the-interface.md)：谁被记了字节就给谁一条"确定行尾"的规则，规则住在树旁的 `.gitattributes` 里而**不做仓库根通配**。
- [0017 默认窗口就是编辑器：窗口持有会话，菜单是薄接线](0017-the-default-window-holds-the-session.md)：默认窗口自己持有唯一会话、菜单只把它接到会话的无头可调命令上 ——"每块逻辑都能被无头调用"不等于"那个能用的东西存在"。
- [0018 docs 只讲环境与构建](0018-docs-are-build-guides-not-design-notes.md)：实现的标准是代码、历史住 `.scratch`、指导思想住 ADR，且不许任何判据去读 docs 的文本。
- [0019 注释只解释"看上去奇怪/难懂"的代码](0019-comments-explain-only-what-code-does-not.md)：注释只在代码看上去奇怪或难以理解时写、且只写"为什么必须这样写"，`src/` 里不记历史、不指向文档、不复述代码。
- [0020 默认档是快档，全量档是显式声明](0020-the-default-tier-is-the-fast-one.md)：不在快档的模块**不被收集**（不是 skip，0-skip 基线语义不变），快档必须自报"未跑多少条 + 怎么跑到"，名单住在 runner 的代码里且每条理由非空。
- [0021 物理的目的与判据](0021-physics-purpose-and-criteria.md)：物理的目的是还原 PMX 作者的意图，MMD 物理只是手段、不延伸到它的缺陷；判据是与 MMD 采集对比但 H2 只覆盖稳态，预滚的正当性归 H1，缺陷清单与读取侧限制在此登记。
- [0022 预滚：物理的初始化过程，不是帧域的一部分](0022-preroll.md)：从建模静置态两端速度为零地缓动到动作在起始帧的姿态、再保持一段，参数计物理步数；起始帧的物理骨输出 = 预滚收敛后的状态，且预滚属于世界种子、重建时必须重放。
- [0023 mode-2 的写回](0023-mode2-writeback.md)：物理演算＋骨位置对齐的骨，物理只写旋转、位置由物理旋转后的父链逐节给（真 MMD 采集判定）；通道多一位说明位置算不算物理的，产物里 mode-2 的物理落在旋转键上。
- [0024 refusal has exactly one set of exit codes](0024-refusal-has-exactly-one-set-of-exit-codes.md)：拒绝在所有前端报同一个码，四个值定死为 0 跑完且判过 / 1 跑了但判定否或脚本自崩 / 2 拒绝（什么都没做）/ 3 这个前端没有这条入口；它取代 ADR-0007 第二条补记记下的「退出码仍有两族」，并把「拒绝」从「在哪个阶段被发现」上摘下来。
- [0025 mmdm_gui's command line is real subcommands, generated from one table in the registry](0025-the-gui-command-line-is-real-subcommands.md)：命令行与 `mmdm` 同形，两段式帮助；入口名、参数表、默认值、可见性与执行上下文是注册表上的一份声明而不是每个前端各写一遍，未声明的参数一律拒绝（码 2），手抄的互斥清单随之消失。
- [0026 help, README and the Python API doc share one machine-readable source (the registry)](0026-one-machine-readable-source-for-the-docs.md)：帮助、README 与 Python API 文档全部由注册表的那个机器可读出口渲染；选它而不是解析人类文本或从 C++ 源生成，因为只有它回答的是「程序实际有什么」。
- [0027 a module is the blocks it declares; the runner schedules them](0027-a-module-is-the-blocks-it-declares.md)：调度单位从模块下沉到**块**；模块只声明**独立性**（哪些用例可以重叠、哪些必须同块），调度策略仍然归 runner —— 所以块数不随 `-j` 变、峰值并发仍然由 `-j` 封顶；未声明的模块仍然恰好一块，执行行为逐字不变。它修正 test-suite-runtime「不拆模块」那一条：那条的依据（跨模块环境泄漏、崩溃被限制在一个模块里）只管跨模块，管不到模块内部的并行，而实测里整跑那条尾巴正是模块内部的串行造成的。
- [0028 第三条档 self-test 与 pattern 覆盖档位](0028-the-third-tier-is-the-self-test-one.md)：判测试机器的那批模块有自己的档（既不进快档也不进全量档、只建开发版），full 从此不含自检族；self-test 与 pattern 是显式窄跑不报射程，显式 pattern 覆盖档位、默认 pattern 串建之前被拒，「跑一切」= 两条命令连跑。
- [0029 mcp 是一个前端，但它不是 MCP](0029-mcp-is-a-front-end-but-not-mcp.md)：mcp 是给外部 Agent 的那一面（包装程序 + SKILL），它只说控制端口那一种协议、既不实现 MCP 客户端也不实现 MCP 服务器，而作为第四个前端它不新增执行路径 —— 它是控制端口的客户。
- [0030 agent 优先，打断是它的配套](0030-agent-first-and-interruption-is-its-counterpart.md)：agent 的命令可以打断用户（模态按类处置、半开手势事务回滚），用户不能中断 agent 的命令 —— 出口是在 harness 侧停掉 agent，窗口侧是 `kill`（它的契约住在控制端口那条 ADR），而这推翻的是导出那条 "NO CANCEL" 写下的三处。
- [0031 控制端口有自己的线程与一条串行队列](0031-the-control-port-has-its-own-thread-and-a-serial-queue.md)：控制端口的线那一侧搬出 GUI 线程、执行与响应组装留在 GUI 线程，"忙"从具名拒绝重锚成排队，并多出一类答案不依赖 GUI 线程的控制请求 —— `kill` 的定义只住在这一条。
- [0032 响应里那一格只有一个意思](0032-one-field-one-meaning.md)：`ok` 一律是「这条请求自己判定的答案是『是』」（跑完了且没被拒）—— 它曾经在两封信封里有两个读法（普通那条路读成「没被拒」），现在统一由唯一一处实现给出，协议号随之升到 `/3`，因为旧号的意思不许被悄悄改写；那个随包客户端只读退出码，所以不受影响。
- [0033 端口状态是控制类请求](0033-port-status-is-a-control-class-request.md)：`status` 由端口自己答出、答案里不含会话读数（会话读数改由 `session state` / `mmdm.session.state()` 提供），并点名「没人要的活」；`widgets` 不搬进这一族，协议号随之升到 `/4`。
- [0034 请求以 NUL 结尾就够：客户端不半关](0034-the-request-ends-at-nul-so-the-client-does-not-half-close.md)：半关之后的空闲连接会被环境在 120.0 s 拆掉（实测：不半关空等 700 s 无事、真端口上排队 212.3 s 拿到答案），所以客户端只发"JSON + NUL"、不做 `shutdown(SHUT_WR)`；端口侧应用层心跳与客户端侧 keepalive 都登记为将来项，服务端侧 keepalive 实测无效。
- [0035 两份预览：一份用来看，一份用来交付](0035-two-previews-one-to-look-at-the-other-to-deliver.md)：编辑时看的**实时预览**（常驻、按现实时间推进、不可复现）与交付读的**导出预览**（从起始帧重放、逐位可复现）分开命名；默认按"有没有真窗口"分（无真窗口默认导出预览，让既有判据零改动），控制端口与截图服从当前模式，所以那条路上的读数不总等价于交付结果。
- [0036 两条预览平等地站在同一套世界推进结构上](0036-both-previews-stand-on-one-world-machinery.md)：世界怎么推进（建世界 / 重置 / 走子步 / 预滚 / 报告 + 世界帧号那一格）是**公共结构**，什么时候推进、推进多少、什么时候重建归各自的**策略**，模式判断不许出现在公共结构里；"世界的起点"这个名字保留但搬出公共结构，物理层改由策略显式请求重建（否则就得在导出求值器上加一条续走旁路）；实时预览不上预滚（所以从第一帧就与导出不同）、按节拍走不按挂钟走（落后丢掉），编辑读物理写回**之前**那一遍姿态（于是编辑语义与产物都与模式无关）。
