# Python API 概念减负：前期计划

状态：待逐条决定。决定填最后一列，留空表示待定，可写 `采纳`、`否决`、`暂缓`、或改成什么。

范围：只列这一侧能做的。另有一轮并行重构负责“界面层不注册算子”，它会让 GUI 与 CLI 的算子表一致；那部分不在本计划里，见第五节。

依据：`tools/package_docs/api_doc_prose.md`（散文 117 行，上限 120，渲染后 949 行）、`build/api.json`、本机 `--api-json` 实测（GUI 112 个算子名 / CLI 95 个，同一 `mmdm.api/1`）。

取舍判据：一个概念对用户有没有可见后果？没有后果的删掉或藏进实现；有后果但名字陌生的，换成用户已经知道的名字。

## 一、建议

| 编号 | 建议 | 落点 | 收益 | 成本 · 风险 | 用户决定 |
|---|---|---|---|---|---|
| S1 | 按注册表在模块初始化时生成 `mmdm.<算子名>(**参数)`；`__all__` 取可见部分；docstring 由 summary 与参数的 help 拼 | `src/host/python_module.cpp` 的 `PyInit_mmdm`；`.pyi` 由同一份 `--api-json` 渲染 | 参数错、必填漏传、类型不对由 CPython 报 `TypeError`；补全与 `help()` 可用；参数类型表作为概念消失 | 112 个名字进一个命名空间；要写 docstring 拼装与 stub 生成 | 可以，但是用 mmdm.ops.<算子名> 而不是裸 mmdm，因为我想强调“算子”这个概念（它是会话的唯一写者），而且 mmdm 名下还有其他子模块，我不想算子和子模块是同一级 |
| S2 | `invoke_operator` 改名 `call`，只留这一个动态入口，文档一句话“名字在字符串里时用它” | 同上 | 名字变成“调用函数”，不再是“调用算子的那个入口” | 现有脚本与 `src/python_scripts/**` 要跟着改 | 有了 mmdm.ops.<算子名>以后，invoke_operator 完全可以删了，没必要改成 call |
| S3 | 返回 `data` 本身，失败就 raise；删掉 `ok`、`error` 与异常的 `.result` | `python_module.cpp:798-846` | 成功路径上 `ok` 恒 True、`error` 恒空串，`.result` 与异常消息同源：三个键的信息量只有一份 | 返回值形状变，脚本要改 | 采纳 |
| S4a | 删 `FlagScopeError`，四处来源并入 `InvalidParams`：`crossings` 的数字范围、`ik_solve` 的互斥两格、`render_frame` 的必填、`motion_set_morph_key` 的“这个入口不收 `model`/`motion`/`output`”；顺带去掉拒绝文字里的 `--` | `python_module.cpp:79` 与 `python_module_refusals()`；`door.cpp:30-34` 与 `237-240`；`crossings_family.cpp:409`、`ik_solve.cpp:446`、`picture.cpp:143`、`edit_writes.cpp:847` | 这个名字来自命令行；“组合”也不对，三处是参数校验；用户分不出“谁先拒的” | 少一个类；`door.cpp:239` 现在拿这一格表示“有名字没实现”，要另找一格；`mmdm_ik/switch.py:8` 要跟改 | 采纳 |
| S4b | 把“跑通但判否”与“没跑”合成一个自有异常类，`RuntimeError` 为基；`InvalidParams` 与 `Unknown` 交给 `TypeError` / `KeyError` | `python_module.cpp:79-126`、`answer.h` 的 `CallStatus` | 4 个类降到 1 个；今天的界线是“谁先拒”（形状对不上 vs 值不对），不是用户能感知的两类事 | 丢掉“谁拒的”这一内部事实；诊断类客户要另找读数 | 采纳 |
| S4c | 删 `exit_code` 属性与散文里的退出码表；退出码只留在 CLI 与控制端口文档 | `api_doc_prose.md` 的 `{{exit_codes}}`、`python_module.cpp` | 进程读数不混进 Python 词汇表 | 文档少一张表，CLI 侧不动 | 采纳 |
| S5 | `scope()` 改名 `undo_group()`；叙述从“门”改成“一次撤销的一步”；禁止嵌套 | `python_module.cpp:128` 起的 `kCommandApi` 与 `kModuleDoc` | 用 Qt/图形软件已有的词，不必解释“门”与“层” | 与 glossary 的“作用域”措辞要对齐；嵌套规则删除要改实现 | 采纳 |
| S6 | `command` 改名 `callback` | 同上；`src/python_scripts/mmdm_plugins.py:182` | Qt 用户认识 slot/callback；`command` 已经被菜单行占用 | 一处内部调用点要改 | 采纳 |
| S7 | 内部算子在注册表里加 `_` 前缀，`PYTHON-API-INTERNAL.md` 随之瘦身 | 45 个 `OperatorVisibility::Internal` 的名字 | “有一半名字不是承诺”不再需要一段散文；“不是承诺”变成 Python 的既有约定 | 名字在注册表里改，C++ 调用点与探针脚本跟改；不能在模块里再造一套 `_` 名 | 采纳 |
| S8 | 入口表删 `needs the session` 列 | `src/host/api_document.cpp` 的 `needs_context`、`api_doc.py` 表头 | 三行全 yes 的单值列不是概念 | 导出里那格保留即可 | 采纳 |
| S9 | “内置脚本”与“sys.path”两节搬出用户文档 | `api_doc_prose.md:58-80` → `docs/agents/` 或内部文档 | 立刻腾出散文预算的近六分之一；那是贡献者知识，不是 API 用户知识 | 搬走后要有人读得到 | 否决。一方面用户可能需要调这些内置脚本，另一方面用户可以在不改本仓代码，只有发布包的情况下自己添加插件 |
| S10 | “两种预览”压成 `set_preview` 参数一句；取值 `export` / `real-time` 改名 `replay` / `live` | `api_doc_prose.md:109-111`；算子声明的 values | “重放 / 实时”自带“可不可复现”，不用定义 | 取值是承诺面的一部分，随换号一起；产物侧文字要跟 | 否决。replay 和 live 并不明显比原有的两个名字更好，而且“可不可复现”，“导出预览与烘焙结果逐位相同”的重要语义仅靠名字传达是不可靠的 |
| S11 | 架构词（调用口、作用域、宿主、前端、模块入口、可写面、作业）不进 PYTHON-API.md | `api_doc_prose.md:26-42` | 这些词解释程序怎么搭的，不解释脚本怎么写 | glossary 与 ADR 里照旧 | 部分采纳。可写面要进PYTHON-API.md，它影响用户对撤销栈的预期 |
| S12 | `writes:` 与 `data:` 小语言降级为 docstring 一行（`Reads.` / `Edits the document.` / `Moves the view.`）加类型注解 | `api_doc_prose.md:14-24`；`api_doc.py` 的两格渲染 | 散文少两节概念；“读还是写”仍在答案里 | `--api-json` 那两格照旧，只是不再进散文 | 采纳 |
| S13 | `mmdm.ui` 与 `mmdm.dialogs` 并成 `mmdm.window`（窗口把手） | `src/python_scripts/mmdm/{ui,dialogs}.py`；ADR 0026 指名了 `mmdm.ui` | 与并行重构的落点对齐；Qt 用户认识“窗口对象” | 先要和另一个人说定这个名字，见 P1；ADR 0026 要改一句 | 采纳 |
| S14 | 名字语法贯通：`ik_key`（写文档，无动词）这类例外改成动词形式 | `src/operators/ik_writes.cpp:193` 等 | 用户学到的“读 `<名词>_key` / 写 `<名词>_set_key`”不再一进门就破例 | 只在换号那一次做；`select_row`、`keypose` 是命令，不在此列 | 采纳 |

## 二、不做

| 编号 | 不做的事 | 理由 | 用户决定 |
|---|---|---|---|
| X1 | 不把 `mmdm` 拆成 `mmdm.edit` / `mmdm.view` 子模块 | 拿一个新概念（命名空间布局）换可读性；平铺模块是 Python 用户的先验 | 采纳 |
| X2 | 不整体改成 `get_` / `set_` 前缀 | `set_frame` 只写视图不写文档，`set_` 会撒谎；60 多处改动换不到概念减少 | 采纳 |
| X3 | 不给旧名字留别名或兼容分支 | PHILOSOPHY 明令：不留兼容，也不刻意拒绝 | 采纳 |

## 三、需要先定的事

| 编号 | 待定 | 影响 | 用户决定 |
|---|---|---|---|
| P1 | 窗口把手的名字用 `mmdm.window` 还是 `mmdm.ui` | S13 的落点；两拨人各起一个名字会留成两个名字 | mmdm.window |
| P2 | S2 到 S6、S7、S10、S13、S14 是否全部塞进同一次换号（`mmdm.api/2`），只拆 commit 不拆版本 | 换号次数是这个仓库最贵的东西；每拆一次版本，旧脚本多断一次 | 全部塞进同一次换号 |
| P3 | 是否连 `undo_group` 也删掉，改成“没有开着的组时自动开一层” | 少一个概念，但一个回调连写三次会变成三格撤销；动 ADR 0007 | 留undo_group |
| P4 | 为“算子表在 Python 上的投影”写一条 ADR | 要断两句话：`set_frame` 与 `call("set_frame")` 不算两个名字；生成的模块必须由注册表建立，不得源码扫描 | 按我的决定，没有call("set_frame")这种东西了。adr只写另一半 |

## 四、落地批次

| 批次 | 内容 | 前置 | 备注 |
|---|---|---|---|
| 1 | S1 + S2 | 无 | 对并行重构免疫：按注册表建模块，表怎么变它跟着变。可以立刻开工 |
| 2 | S3 + S4a、S4b、S4c | 1 | 抛异常的边界一次收干净 |
| 3 | S5 + S6 + P3（若采纳） | 2 | 作用域那一族的词一次换完 |
| 4 | S13 + S14 + S10 | 并行重构定表 | 名字的批次，必须跟着换号走 |
| 5 | S7 + S8 + S9 + S11 + S12 | 表定 | 纯删与藏，加散文重写；`.pyi` 与文档在这一批一次成型 |

批次 1 之后就可以停手验收：它不依赖任何人，也不改任何领域语义。

## 五、并行重构带来的三件事（不归本计划）

| 事项 | 说明 |
|---|---|
| 表一致 | 界面层不再注册算子之后，GUI 与 CLI 的名字集合相同，`mmdm.api/N` 的承诺重新变成一张表 |
| `.pyi` 只有一份 | S1 的生成物不必按二进制分支 |
| 一处交叉风险 | 现在被移出表的二十来个名字是 agent 驱动窗口的实际手段（`PYTHON-API-INTERNAL.md` 与 SKILL.md 就为这个存在）。它们离开表的那一版，替代入口必须已在同一版落地；按 PHILOSOPHY 不能留别名，所以不能分两版做 |

## 六、成功的判据

| 判据 | 今天 | 目标 |
|---|---|---|
| 写第一段能跑的脚本前必须读的行数 | 115 | ≤ 30 |
| 必须学会的自造概念 | 约 18 | ≤ 4（模块、函数、异常、`mmdm.window`） |
| 自有异常类 | 4 | 1 |
| 散文行数 | 117 | ≤ 60 |

这四个数都能在产物里数出来，不靠感觉。
