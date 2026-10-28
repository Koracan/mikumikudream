# 测试清理清单 03 续：其余产品模块的 §0.3

- 树：`7392e4b7`（分支 `test-cleanup/09-audit-rest`）
- 射程：`tests/test_*.py` 的 289 个模块，减掉 `SELF_TEST_ONLY` 的 29 个、减掉样张 7 个，剩 253 个产品模块、89514 行、7619 条 `assert*`。`tests/*.cpp` 见证与 fixture 生成器不入镜。
- 状态：研究票。没有跑测试，没有改测试文件，没有改产品；只新增本文件。
- 证据：AST 扫过 253 个模块的每一条 `assert*`，抽四类 §0.3 形状：文本片段 118 处、被当成对象比较的整串散文 1 处、计数 291 处、整行形状 7 处。另有 712 处是"值比较 + 一句给人看的失败消息"（先被当成整串候选，抽掉消息后一条不剩）。文本候选落在 67 个模块里，四类候选合计落在 180 个模块里；§2-§7 行级判读 46 个模块，§8 逐模块点名其余 207 个。
- 160 个模块的 docstring 已经记着更早几刀（票 05/07/09/11/12/13/14/17/18/19/20）的清理；本文件只判今天树上的判据，不重开那些，只把"今天还在"的 §0.3 形状挑出来。

## 0. 怎么读

- 候选（删 / 改）一行一条断言；同一处循环、同一句 needle 的多处出现记一行，位置列列出全部行号。留下的断言按用例合并为一行。
- "合法改动会红在哪"写的是一个具体的、同样正确的产品写法，不是"想象中可能"。
- `删` 不等于丢覆盖：产品已经结构保证的、判据自身措辞的、散文内容的，删掉不算丢；答不出"换一种正确写法为什么仍然绿"的，删。
- `改` 必须仍能被产品级反证打红；改完当前树要绿。
- `留` 也列出来，用来校准边界。
- 本文件不跑测试。需要一次真实读数才能定的，写"需要一次读数"并进 §11 的待办。

## 1. 计数

| 组 | 模块 | 逐条判读的行 | 删 | 改 | 留 |
|---|---:|---:|---:|---:|---:|
| §2 状态行、声明表与读数 | 4 | 12 | 4 | 3 | 5 |
| §3 读数、拒绝与帮助 | 5 | 13 | 4 | 4 | 5 |
| §4 账本 | 4 | 12 | 6 | 2 | 4 |
| §5 文本与 i18n | 16 | 56 | 42 | 9 | 5 |
| §6 计数与布局（其余模块的行） | 0 | 6 | 0 | 0 | 6 |
| §7 数值 / golden | 17 | 13 | 0 | 4 | 9 |
| §8 其余模块（每个模块一行） | 207 | 207 | 0 | 0 | 207 |
| 合计 | 253 | 319 | 56 | 22 | 241 |

注：§8 的 207 行各是一个模块的结论（每个模块名出现恰好一次），没有逐条候选行；§6 的 6 行是已经从 §2-§5 计过模块的其余计数行，所以模块列记 0。46 个行级判读的模块 = §2 的 4 + §3 的 5 + §4 的 4 + §5 的 16 + §7 的 17。

## 2. 状态行、声明表与读数

### 2.1 test_123_session_state_shape

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L138-152 + L172-180 | 整行顺序 | `shape_problems` 判 missing / extra / 且 `got != wanted` 时报 "the same cells in another order"；用例要 `problems == []` | 声明表与答案漂移 | 同一套格换一种同样正确的顺序（JSON 对象顺序不是承诺）：红 | 改 | 只判集合（missing / extra）；删掉 order 那一段 |
| 2 | L222-230 | 谓词自检 + 措辞 | 交换两行声明后要求 `shape_problems` 报红，并 `assertIn("another order", ...)` | 判据函数自己坏了 | 换一种同样正确的过滤实现：仍绿；判的是函数不是产品 | 删 | 注入（答案里少一格 / 多一格）记进票面注入表；`"another order"` 是判据自己的话 |
| 3 | L183-201 | 承诺的存在 | 被点名的读数带自己的格；没被点名的读数的格不在答案里 | 读数分族失效 | 产品合法加一格到某一族：仍绿（只点名"在 / 不在"的格） | 留 | 产品目标 |
| 4 | L219-220 | 前提 | 控制臂静默且非空 | 这一跑没走到 | 不会红 | 留 | 前提 |

### 2.2 test_125_the_readings_are_their_own_operators

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L176-180 | 清单数 | `assertEqual(len(self.names), 5)`：声明表里恰好五个 NamedReading | 少一个读数 | 产品合法加第六个具名读数：红 | 删 | "恰好五个"不是产品目标；L181-186 已按名字逐个判 |
| 2 | L65-84 + L188-190 | 器械自检 | `timing_owners` 用 `reading.replace("_","") in when.lower()` 配对，`problems == []` | 器械自己猜不出某格属于哪个读数 | 产品合法改名一个 timing（`WhenEvidenceIsNamed` → `OnEvidence`）：红，产品行为没变 | 删 | 器械的命名约定；"每个读数至少有一格"由 L193 判 |
| 3 | L195-198 | 同义反复 | state 家族的格 == 声明表里 ALWAYS / WITH_THE_SESSION 的格 | —— | 不会红：`owners` 把这两种 timing 直接映射到 STATE_READING（L67），两侧是同一张表 | 删 | 同一份源 |
| 4 | L181-186 | 承诺 | 每个读数行声明自己的名字为算子面 | 声明与面漂移 | 合法加读数：仍绿（不数个数） | 留 | 产品承诺 |
| 5 | L191-194 | 承诺 | 每个读数至少拥有一格 | 声明了一条不带格的读数 | 换一种同样正确的分族：仍绿 | 留 | 产品目标 |
| 6 | L436-455 | 手抄名单 | `per_reading` 手抄每个读数该答的格，并对每个读数 `assertTrue(names)` | 两张面答的格不一致 | 产品合法给某个读数加一格：红（名单里没有它）；合法加第六个读数：红 | 改 | 从声明表取该读数自己的格（`family_cells`），整份 data 两张面比；不再手抄 |

### 2.3 test_122_operator_answer_carries_data

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L240-242 | 布局计数 | `stdout.count('"data"')` == 算子条数 | 有的算子条目不带 data 这一格 | 同一件事换一种同样正确的渲染（格子挪进嵌套对象 / 换个键序）：红 | 改 | 解析 JSON，判每个 entry 带这一格；不数文本里出现几次 |

### 2.4 test_182_the_internal_operator_list_ships

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L280-281 | 两份渲染 | 可见文档的节 == 出口报的可见名单 | 文档与出口各写一份 | 两份都由产品从同一张表渲染，换一种同样正确的节名：仍两侧相同 | 留 | 两侧独立维护（文档渲染 / 出口 JSON） |

## 3. 读数、拒绝与帮助

### 3.1 test_83_operator_declarations

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L163-166 | 器械拼法 | `assertIn("60/60 检查通过", self.text)` | 器械少跑了一条检查 | 器械换一种同样正确的汇总写法（`checks: 60/60`）：红 | 改 | `assertEqual(len(self.decl), UNIT_CHECKS)` + rc=0；decl 行是每条检查自己那一行 |
| 2 | L110-111 | 散文片段 | 拒绝里含 `"refusing"` | 拒绝不点名 | 换一句同样正确的拒绝：红；rc=2 与"不留产物"已判 | 删 | 措辞不判 |
| 3 | L113-114 | 散文片段 | 拒绝里含 `"not accepted by the interactive entry"` | 不点名哪个参数没有位置 | 换一句同样正确的拒绝（`--model has no place here`）：红 | 改 | 只断言点名 `--model`（缺的那个参数）；整句不判 |
| 4 | L140-151 | 值 / 契约数 | 异常类名 `FlagScopeError`、两种 exit_code=2、ok=false、`log == [text]`、恰好一行 | 两个入口的拒绝不一致 | 换一种同样正确的实现：这些值仍是这些值 | 留 | 产品 API 面 |

### 3.2 test_67_help_is_visible

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L294-298 | 两把尺 | `[HELP-PAYLOAD]` 的 bytes / lines / sha256 与 payload 本体对 | 读数与实际交付的字节不是一回事 | 换一种同样正确的探针：仍对得上 | 留 | 两处独立测量（探针自数 / 判据自数） |
| 2 | L287 | 下界 | payload > 600 字节 | 帮助是一段空壳 | 合法缩短帮助：仍远大于 600 | 留 | 下界合法 |
| 3 | L325-331 | 判据自身措辞 | `assertIn("not the same copy", problem)` | 判定函数坏了 | 换一种同样正确的判定实现：仍绿 | 删 | 判据自己的话 |

### 3.3 test_87_gui_entries

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L789-820 | 判据自身报告 | `short_reading_report` 的标记、条目名、`"no summary line below it"`、`"closing note"`、`"does not render"`、`"declared but not rendered"` | 短读数被当成产品的措辞 | 换一种同样正确的报告写法：红；判的是器械的报告格式 | 删 | 报告成形不是产品面；要留就等报告变成产品读数 |
| 2 | L714-728 | 布局前提 | 两段帮助里"以长名字开头"的行 >= 20（L716 第二段入口 >= 8） | 器械看不见帮助 | 产品合法把两个参数渲染在同一行（`--a, --b`）：红 | 改 | 前提从声明表的参数个数来，不从渲染布局来 |
| 3 | L448 | 承诺 | 内部入口不在 `--help` 清单里 | 内部入口泄进公开面 | 换一种同样正确的清单渲染：仍不在 | 留 | 产品承诺 |

### 3.4 test_88_viewport_entries

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L147 | 有且仅有 | `assertEqual(sorted(self.tables[PROBE]), ["backend"])` | 后端探针顺手问了别的 | 产品合法给探针加一格（`adapter`）：红 | 改 | `assertIn("backend", ...)`；只判"有哪些" |

### 3.5 test_141_the_command_line_declares_its_answers

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L346 | 判据自身措辞 | 报告里不含 `"does not render the parameter"` | 短读数被说成产品没渲染 | 换一种同样正确的报告措辞：红 | 删 | 判据自己的话 |
| 2 | L136-138 | 前提 | 出口报 >= 30 个算子 | 器械几乎什么都没看见 | 合法删掉一批内部算子：仍远多于 30 | 留 | 前提地板 |

## 4. 账本

### 4.1 test_59_window_wiring

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | L139-170 + L526-553 | 手抄名单 | `ACCOUNT_LINE` 31 条"动作 → 会话账行数（+ 一句中文理由）"，`assertEqual(account, wanted)` | 动作分错账（该落会话账的落前台，或反之） | 产品合法新增一个菜单动作：`ACCOUNT_LINE[name]` KeyError，整个模块红；合法把某个动作改成分账：红 | 删 | 产品没有"按动作分账"的读数；保留 L545-549 的"恰好一行"与按 `a_reading` 判的读 / 做分账（`account_line_of`） |
| 2 | L545-549 | 契约数 | 一次触发恰好一行账（会话账 + 前台记录） | 菜单项没接到会话 / 落两行 | 换一种同样正确的接线：仍恰好一行 | 留 | 契约数 |
| 3 | L560-561 | 同义反复 | `[ACTION-COUNT] account_lines` == 每步 `account_line_of` 之和 | 总数与逐步对不上 | 不会红：两边都是同一次跑里产品自己累计的同一条计数器 | 删 | 同一份源 |
| 4 | L526-533 | 承诺 | 触发的菜单项数 == `ACTIONS`；被拒的那几个 == `REFUSED_ON_THIS_FIXTURE` | 菜单项漏接 / 该拒的没拒 | 换一种同样正确的接线：仍是这些名字 | 留 | 产品目标 |

### 4.2 test_61 / test_64 / test_66：accounting 一族

`accounting_line_problems`（`tests/account_declaration_support.py:65-113`）与 `account_line_of_a_step`（在 test_61 L360-369、test_62 L401、test_64 L367-376、test_66 L297-306 各抄一份）判的是"读一次零行账、做一次恰好一行"，而产品 `session_executor.cpp` 的 `the_one_line_verdict` 用同一个 `a_reading` 当场拒绝违规调用。判据再判一遍是判自己。根因见 §9.1。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | test_61 L438-441；test_64 L393-395；test_66 L346-353 | 同义反复 | `problems = accounting_line_problems(step)`；`assertEqual(problems, [])` | 算子落错账 | 不会红：产品在同一份 `a_reading` 上已经拒了那种调用 | 删 | 同一份源（§9.1） |
| 2 | test_61 L346-357；test_66 L319-330 | 同义反复 | `help_versus_declaration_problems`：帮助报的参数集合与入口声明两向对账 | 帮助少报 / 多报参数 | 不会红：`entries.cpp` 就是循环 `entry.params` 渲染帮助，两侧同一份源 | 删 | 同一份源（样张 test_62 第 2 条同形） |
| 3 | test_61 L442-445；test_64 L396-399 | 契约数 | 一次调用恰好一行账 | 没接上会话 / 写两行 | 换一种同样正确的接线：仍恰好一行 | 留 | 契约数 |
| 4 | test_66 L293-294 + L306 | 手抄名单 | `THE_LINE_LANDS_IN_THE_RECORD = ("move_camera",)`：落到前台记录而不是会话账的那几条 | 相机手势写进了会话账 | 产品合法让另一个"做"也落前台记录：红 | 删 | 名单该来自产品声明；先留按族的 `record_only_problems` 契约 |
| 5 | test_66 L309-316 | 形状锚 | `A_PARAMETER_ROW = re.compile(r"^[ \\t]+(?P<name>--[a-z][a-z0-9-]*)\b")`：只认行首的长名字 | 帮助里的参数没被读到 | 产品合法把两个参数渲染在同一行、或加缩进外的排版：红 | 改 | 取整页所有 `--name` 记号，不钉行首 |
| 6 | test_66 L357-359 + L660-663 + L795-796 | 散文片段 | `words` 里每个词都要出现在 `step["message"]`（`"at the limit"`、`"is NOT navigation"`、`"left button"`） | 拒绝 / 结论不点名 | 换一句同样正确的结论：红；而 rc、status、具名格已判 | 删 | 措辞不判 |
| 7 | test_66 L927 | 整行形状 | `assertIn("[OK] gui viewport: requested=d3d11 backend=D3D11", blob)` | 没走 D3D11 | 同一后端换一种同样正确的打印（多一格 / 换顺序）：红 | 改 | 解析 `backend` 这一格的值 |
| 8 | test_66 L888；test_64 L622 | 注入标记 | `[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 is injected` | 注入没生效（这一臂在空转） | 不会红（标记由产品打印注入值） | 留 | 判据自己的注入前提 |

## 5. 文本与 i18n

### 5.1 主题模块

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | test_77_audit_text L26-38 + L81-83 | 散文形状 | `body.count("(") != body.count(")")`：每条审计正文的括号要成对 | 审计正文被定长缓冲截断 | 产品换一种同样正确的正文（不带括号解释）：仍绿；而截断落在括号成对处就漏 | 删 | 散文不做判断；要判截断就等产品给 `truncated` 一格（模块 docstring 已写同样的重新立条件） |
| 2 | test_82_i18n_catalog L440-442 | 散文片段 | `assertIn("no session yet", panels["properties_pose"])` | pose 行退化成界面文案 | 换一句同样正确的诊断：红；而产品自己有 `pose.problem` 这一格 | 改 | 与产品自己的 `pose.problem` 读数比，不钉那句话 |
| 3 | test_82_i18n_catalog L470-479 | 自检计数 | 删掉受害行后恰好少 2 行（zh / en 各一行） | 反证没真删掉 | 目录合法多一种语言 / 少一行注释：红 | 删 | 反证只要"少了这一行"，不必数删了几行 |
| 4 | test_82_i18n_catalog L484-487 | 见证抬头 | `blocks` 里有 `"window i18n after-clicks clicks=1"` | 点一次语言后没有第二块读数 | 换一种同样正确的分块名：红 | 留 | 器械的分块名是找到那一块的钥匙（前提），不是产品面 |
| 5 | test_234_the_rest_of_the_surface L490-556 | 资产事实 | spec 声明的段数 / 索引 / 偏移 / 键数 | 写侧与 spec 不一致 | 换一份 spec：那是另一条测试；同一份 spec 换一种正确实现仍对得上 | 留 | 期望值来自 spec 资产 |
| 6 | test_108_the_packaged_texts L168-199 | 行为 + 值 | 具名块只是加格；最短示例打印本会话的帧号 | 文档示例读不到产品 | 换一种同样正确的文档措辞：仍绿 | 留 | 判的是"示例能跑"，不是文本 |
| 7 | test_02_vendor_verify L84 / L103 / L116 | 工具措辞 | `"[OK] reference source"`、`"candidates searched"` | 校验器不点名 | 换一种同样正确的校验器输出：红 | 删 | 措辞不判；rc 已判 |
| 8 | test_02_vendor_verify L106 | 契约 | skip 理由带取回命令 `mise run fetch_vendor_refs` | 跳过不给取回办法 | 换一条同样能取回的命令：仍点名一条命令 | 留 | test-disciplines §4 的 skip 契约 |
| 9 | test_05_profile L80 / L103 / L107 | 散文片段 | `"built-in default"` 在 / 不在输出里 | 静默用了内置默认而不是具名 profile | 换一句同样正确的诊断：红 | 改 | 判 `profile.name` / `source` 两格 |
| 10 | test_08_h1 L266 | 成因措辞 | `assertIn("zero thickness", shapes[0]["reason"])` | 退化形状不点成因 | 换一句同样正确的成因：红 | 删 | 成因措辞；产品把成因做成 `code` 格再立 |
| 11 | test_02_fixtures L548 | 散文片段 | 失败里含 `"when --spec-dir is absent"` | 缺省路径没被说出来 | 换一种同样正确的提示：红 | 删 | 措辞不判 |
| 12 | test_02_dsh_root L116 | 路径命名 | 首个候选路径里含 `"main checkout"` | 候选顺序 / 标注不对 | 换一种同样正确的候选标注：红 | 删 | 候选顺序与目录名不是产品面 |
| 13 | test_02_fixture_provenance_pins L176 | 判据自身措辞 | 红里含 `"historical fact"` | 判定函数坏了 | 换一种同样正确的判词：仍绿于产品的合法改动 | 删 | 判据自己的话 |
| 14 | test_114_the_world_keeps_running L621 | 判据自身措辞 | `problems` 里有 `"nothing was compared"` | 反证在空转 | 不会红于产品改动 | 删 | 判据自己的话 |
| 15 | test_136_the_host_lives_once L448-455 | 判据自身措辞 | `problems` 里有 `"2 of the two starts"` | 同一数据目录起了两个宿主 | 换一种同样正确的判词：红 | 删 | 判据自己的话；计数已由 L396 判 |
| 16 | test_92_window_follows_the_port L261 / L301 / L307 | 判据自身措辞 | 三句 problem 片段（`"before the edit"`、`"did not follow"`、`"nobody named the appearance"`） | 窗口没跟端口走 | 换一种同样正确的判词：红 | 删 | 判据自己的话 |
| 17 | test_84_api_json_exit L246 / L261 / L278 / L287 | 判据自身报告 | `"does not render"`、`"stops in the middle of a pair"` | 短读数被说成产品没渲染 | 换一种同样正确的报告写法：红 | 删 | 判据自己的话 |
| 18 | test_fixture_channel_discipline L278 | 判据自身措辞 | 红里含 `"measures the ik segment"` | 判定函数坏了 | 换一种同样正确的判词：红 | 删 | 判据自己的话；模块主题是 fixture 生成（不入镜，移档见 §10） |
| 19 | test_61_recorded_bytes_eol L104-105 | 工具措辞 | git 的 `"has no fixed line endings"` / `"text eol=lf"` | 录下的字节行尾不稳 | git 换一种同样正确的说法：红 | 删 | 主题是测试机器（§10），且判的是措辞 |

### 5.2 其余文本片段（全部 118 处里除上面已列的）

统一裁决：产品 / 器械 / 判据自己的措辞默认 `删`；needle 里带一个具体值（帧号、条数、`0`）的改判那个值。

| 位置 | needle | 判的是 | 动作 |
|---|---|---|---|
| test_04c_camera L439 | `"0 camera keyframes"` | 器械自报的条数（值 0） | 改：判那个计数格 |
| test_05_instance_transform L118 | `"non-uniform scale"` | 产品拒绝的成因词 | 删 |
| test_05_instance_transform L202 | `"[OK] rest data unchanged"` | 见证的检查名 | 删 |
| test_08_h2 L149 / L206 | `"not executed"` | 产品判词 | 删 |
| test_08_h2 L205 | `"exit code policy: H1 and H2"` | 帮助 / 诊断的一句话 | 删 |
| test_08b_fk_to_ik_snapshot L714 | `"was removed"` | 产品判词 | 删 |
| test_107_nothing_replays L522 | `"not in [start, end]"` | 拒绝里的区间形状 | 改：判区间两个端点值 |
| test_11_cli_closure L119 | `"[driver] operator=collapse ok=True"` | 驱动见证的整行 | 改：取 operator / ok 两格 |
| test_11_rest_vs_pose L175 / L182 / L185 | 三条 `[FAIL] <检查名>` | 见证的检查名 | 删（rc 已判） |
| test_130_quit_with_save_prompt L572 | `"[FAIL] question (Save before quitting?)"` | 见证的整行 | 改：判 question 这一格 |
| test_133_the_first_windowless_host L838 | `"nothing was done"` | 产品判词 | 删 |
| test_136 L455 | `"2 of the two starts"` | 判据自己的判词 | 删（计入 §5.1 第 15 行，此处不重复） |
| test_141_a_run_keeps_no_window L184 / L459 / L465 | `"no request op named"`、`"outside the driven range"`、`"were both given"` | 产品判词 | 删 |
| test_141_the_flag_matrix L77 / L151 | `"no effect"` / `"physics off"` | 产品判词 | 删 |
| test_15_timeline L363 / L367 / L378 / L424 | `"edit data"` 与三句判据自己的判词 | 判据自己 | 删 |
| test_16_selection L314 / L324 / L521 / L585 | `"correct verdict"`、`"is NOT the same result"`、`"interactive entry"` | 判据自己 / 产品判词 | 删 |
| test_178_the_camera_move L245 / L246 | `"skin count"` / `"batch digest"` | 器械的两格名 | 改：按格名取值 |
| test_17_undo L431 / L542 | `"the scrub WROTE EDIT DATA"` / `"there is nothing to "` | 见证 / 产品判词 | 删 |
| test_186_the_probe_takes_a_script L140 / L143 | `"nothing was done"` / `"no inline source"` | 产品判词 | 删 |
| test_18_keyframing_loop L285 / L378 | `"correct verdict = miss"` / `"data-path operator"` | 见证 / 产品判词 | 删 |
| test_190_the_row_model L307 / L311；test_191 L232 | `"no morph evaluation support"` | 产品判词（同一句三处） | 删 |
| test_19_vertex_oracle_samples L95；test_28_clean_ik L205 | `"does not match"` | 产品判词 | 删 |
| test_20_project_file L416 | `"contradicts itself"` | 产品判词 | 删 |
| test_232 L254 / L274 / L276 / L316 | `"already on disk with the bytes this spec writes"`、两处 spec 拒绝、`"no such spec dir"` | 产品判词 | 删 |
| test_235 L151 / L183 | `"3 spec(s) read from"` / `"stop reading every segment behind it"` | 值 3 / 产品判词 | 改（判 spec 计数）/ 删 |
| test_27_invalid_params L334；test_13_gui_shell L274 | `"unknown operator"` | 产品判词 | 删（rc 已判） |
| test_28_gui_screenshot L596 | `"cannot write"` | 产品判词的成因 | 删 |
| test_29_tda_miku L74；test_42 L256；test_43 L365；test_55 L437；test_60_file_actions L457；test_63 L398 / L409 | 一句句产品 / 见证判词 | 措辞 | 删 |
| test_37 L283；test_40_ik_grab_gui L258 / L301；test_40_ik_graph L119 | `"fold this segment into PURE FK"`、`"NOTHING was written"`、`"0 taken over frame(s)"` | 判词 / 值 0 | 删 / 改（判 `taken_over` 计数） |
| test_48_ingest_witnesses L176 / L187 / L253 | 三句见证判词 | 措辞 | 删 |
| test_64_window_input_parity L543；test_82（已列） | `"no session yet"` | 产品诊断 | 改（与 `pose.problem` 比） |
| test_68_export_progress L484 / L578 | `"progress callback threw"` / `"left a product behind"` | 产品判词 | 删 |
| test_75_preroll L364；test_80_asset_policy L114 | 判据自己的判词 | 措辞 | 删 |
| test_84_api_json_documents L70；test_84b L353 | `"2 TAB separated fields"` / `"name the language"` | 产品拒绝的成因 | 删 / 改（判那两个字段名） |
| test_97_mcp_skeleton L387；test_99_mcp_kill L517 | `"no live host is publishing a control port"` / `"nothing was running"` | 产品判词 | 删 |
| test_c3_append_translate L166 | `"MikuMikuDance v9.32 x64"` | 资产里录下的工具名（值） | 留（值来自资产） |
| test_flag_scope_sinks_into_operators L102 | `"no effect"` | 产品判词 | 删 |

## 6. 计数与布局

裁决（spec 第 2 条）：契约数留（每个用例恰好一条结果、读一次零行账、做一次恰好一行）；清单数删（读数有几格、帮助有几行、表格有几列）；资产 / 规范的事实留（它们是期望值的上游）；前提地板留。散见 §2-§5 的行不再重复，这里只列其余模块里按同一把尺子裁过的计数行。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | test_145 L70-72 | 前提地板 | `assertGreaterEqual(len(self.rows), LEAST_ROWS=20)` | 声明表读出来是空的 | 合法删掉一批声明行：仍远多于 20 | 留 | 地板合法 |
| 2 | test_09_oracle L116 | 资产事实 | `assertEqual(len(rows), 15)`（5 帧 × 3 骨） | 采样少了一截 | 换一份采样规格：那是另一条测试 | 留 | 期望来自采样规格 |
| 3 | test_04_eval L500 | 规范 | `assertEqual(len(values), 16)` | 矩阵少了元素 | 换一种同样正确的实现：仍是 4×4 | 留 | 4×4 是数学 |
| 4 | test_03_inspect L61 | 资产事实 | `assertEqual(len(self.parsed["models"]), 1)` | 读侧把一份模型读成两份 | 资产换一份：那是另一条测试 | 留 | 期望来自 PMX |
| 5 | test_28_gui_screenshot L458 | 契约数 | 两次截图调用各有答复 | 一次调用丢了答复 | 换一种同样正确的实现：仍是两条 | 留 | 契约数 |
| 6 | test_87 L714-730 | 前提地板 | 第二段入口 >= 8、第一阶段名字 >= 2 | 器械看不见帮助 | 换一种同样正确的渲染：仍是这些 | 留 | 地板合法（布局前提那一行见 §3.3 第 2 行） |

## 7. 数值 / golden（第二遍）

期望值必须来自资产 / 规范 / 上游；"今天跑出来是多少"不是上游。

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 改写目标 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | test_05_physics L230-231 | 实测带 | `15 <= len(reversals) <= 30` | 求解器把反弹次数算错 | 换一种同样正确的积分（半隐式 → 辛普勒）：反弹次数落在带外，红 | 改 | 同一次跑内的相对关系（有地面 vs 无地面）或产品自报的反弹计数，不用实测带 |
| 2 | test_05_physics L260 | 实测容差 | 注释：`界 1e-5 跟着解算器噪声走，实测 4.6 倍余量` | 求解顺序的不对称变大 | 合法的解算顺序变化把不对称推到 1e-5 以上：红 | 改 | 改成同一跑内的两侧之差（无地面时 < 有地面时），或从 Bullet 规范取界 |
| 3 | test_05_physics L335 + L372 | 资产事实 | 真资产 90 个刚体；被夹住的刚体恰好是那两根 | 读侧丢刚体 / 夹错对象 | 换一份资产：那是另一条测试 | 留 | 期望来自 PMX 与注入的字节 |
| 4 | test_03_start_frame_semantics L34-37 | 实测 golden | 一帧自由落体的实测位移 0.27203917，起始帧要走同样多 | 起始帧没走子步 | 合法改子步数：位移按公式变，实测常数不再成立 | 改 | 从 `g`、`dt`、子步数算出期望位移（规范），不抄实测值 |
| 5 | test_04_eval L910 | 重锚 golden | 注释：`实测更正（本次重锚时量的…）` | 曲线求值错 | 合法换一种插值实现：实测重锚值变，红 | 改 | 从曲线块字节 + 规范算期望；需要一次行级判读 |
| 6 | test_55_fixture_shape（docstring） | 实测带 | `越界样本 <= 400（实测 340 的 1.18 倍）、最坏 <= 125 度（实测 96.215 的 1.30 倍）` | 夹具的退化程度失控 | 合法换一种夹具采样：实测值变，红 | 改 | 同一跑内相对（越界样本数 > 0 且夹紧后的角度小于越界前），或从规范取 180 度那类硬界 |
| 7 | test_04c_camera L183 + L189 | 格式 / 资产 | 插值块 24 字节；尾巴 49 字节 = 1 灯 + 1 阴影 + 0 IK | 相机段布局读错 | 换一种同样正确的读法：仍 24 / 49 | 留 | VMD 规格（6×4）与这份资产的实际段 |
| 8 | test_04c_camera L169 + L200 | 资产 pin | 外部产品文件的 sha256 | 资产被换掉 | 换一份 MMD 产物：那是另一条测试 | 留 | pin 来自资产；重新立见模块 docstring |
| 9 | test_06_bake L245 / L263 / L301-302 / L311 | 资产事实 | 31 帧、41 个密集块、21 帧 | 烘焙丢帧 / 密度错 | 换一段动作 / 换帧域：那是另一条测试 | 留 | 帧域来自动作文件 |
| 10 | test_07_abc L98-100 | 资产事实 | `n_verts` 与顶点数 | 导出少顶点 | 换模型：那是另一条测试 | 留 | 期望来自 PMX |
| 11 | test_03_motion L135-137 | 资产事实 | 15037 个骨键、13075 个非默认键 | 读侧丢键 | 换动作：那是另一条测试 | 留 | 消息自己写着 "is it a different file?" |
| 12 | test_09_oracle L226 | 资产事实 | `len(ours_series) == 51` | 采样短了一截 | 换采样规格：那是另一条测试 | 留 | 期望来自采样规格 |
| 13 | test_14_viewport L169 + L223；test_160（docstring）；test_194（docstring）；test_212 | 票面 / 两臂 | 两个实例；单位变换给单位矩阵；每一条都是同一次跑内两臂之差 | 实例数 / 矩阵错；两臂其实是一臂 | 换一种同样正确的装配：仍是两个实例、两臂仍不同 | 留 | 票面点名"two instances"；其余是同一次跑内的相对判据 |

## 8. 其余模块（207 个，每个模块一行）

三种结论的含义：`留 / 无 §0.3` = AST 扫描没有文本片段 / 计数 / 整行形状候选；`留：候选是契约数 / 资产数 / 值` = 有候选，按 §6 的尺子裁完是留（计数是契约数或资产事实、整串是值比较）；`候选：needle 见 §5.2` = 散文 needle 已在 §5.2 逐条给了动作。族理由见本表后的五行。

| 模块 | 结论 |
|---|---|
| test_01_python_home | 留 / 无 §0.3 |
| test_02_python_embed | 留：候选是契约数 / 资产数 / 值 |
| test_02_python_pin | 留：候选是契约数 / 资产数 / 值 |
| test_03_h2_window | 留：候选是契约数 / 资产数 / 值 |
| test_03_inspect | 留：候选是契约数 / 资产数 / 值 |
| test_03_qt_whitelist | 留 / 无 §0.3 |
| test_04_crt_app_local | 留 / 无 §0.3 |
| test_05_eval_seam | 留 / 无 §0.3 |
| test_05_instance_transform | 候选：needle 见 §5.2 |
| test_05_portable_data | 留：候选是契约数 / 资产数 / 值 |
| test_06_portable_package | 留：候选是契约数 / 资产数 / 值 |
| test_07_export_abc | 留：候选是契约数 / 资产数 / 值 |
| test_08_e2e | 留 / 无 §0.3 |
| test_08_h2 | 候选：needle 见 §5.2 |
| test_08_manifest | 留：候选是契约数 / 资产数 / 值 |
| test_08b_fk_to_ik_snapshot | 候选：needle 见 §5.2 |
| test_09_oracle_vertices | 留 / 无 §0.3 |
| test_101_the_queued_request_gets_its_answer | 留 / 无 §0.3 |
| test_102_command_phases | 留 / 无 §0.3 |
| test_103_world_start_points | 留：候选是契约数 / 资产数 / 值 |
| test_104_edit_digest_once | 留 / 无 §0.3 |
| test_105_evidence_leaves_the_ordinary_answer | 留 / 无 §0.3 |
| test_106_the_appearance_leaves_the_ordinary_answer | 留 / 无 §0.3 |
| test_107_nothing_replays_unless_someone_names_it | 候选：needle 见 §5.2 |
| test_109_the_cost_stops_growing_with_the_project_size | 留：候选是契约数 / 资产数 / 值 |
| test_10_whole_motion_fold | 留：候选是契约数 / 资产数 / 值 |
| test_110_first_press_shows_the_session | 留：候选是契约数 / 资产数 / 值 |
| test_111_one_world_machinery_two_policies | 留：候选是契约数 / 资产数 / 值 |
| test_112_the_mode_is_a_session_cell | 留：候选是契约数 / 资产数 / 值 |
| test_113_the_viewport_entries_take_the_preview | 留 / 无 §0.3 |
| test_115_menu_face | 留 / 无 §0.3 |
| test_115_seed_transient | 留 / 无 §0.3 |
| test_115_start_frame_hint | 留 / 无 §0.3 |
| test_115_switching_and_resetting | 留：候选是契约数 / 资产数 / 值 |
| test_116_edits_read_the_pose_before_physics | 留 / 无 §0.3 |
| test_117_the_real_time_criteria_and_their_anchors | 留 / 无 §0.3 |
| test_118_the_packaged_texts_say_which_copy | 留：候选是契约数 / 资产数 / 值 |
| test_119_nothing_replays_unless_named_in_real_time | 留：候选是契约数 / 资产数 / 值 |
| test_11_cli_closure | 候选：needle 见 §5.2 |
| test_11_rest_vs_pose | 候选：needle 见 §5.2 |
| test_121_the_digest_operator | 留：候选是契约数 / 资产数 / 值 |
| test_122_the_beat_clock_keeps_its_schedule | 留 / 无 §0.3 |
| test_124_session_actions_are_operators | 留：候选是契约数 / 资产数 / 值 |
| test_127_the_answer_says_it_refused | 留：候选是契约数 / 资产数 / 值 |
| test_128_two_python_exports | 留：候选是契约数 / 资产数 / 值 |
| test_129_one_name_two_paths | 留：候选是契约数 / 资产数 / 值 |
| test_12_key_order | 留 / 无 §0.3 |
| test_130_quit_with_save_prompt | 候选：needle 见 §5.2 |
| test_132_typed_operator_parameters | 留 / 无 §0.3 |
| test_133_the_first_windowless_host | 候选：needle 见 §5.2 |
| test_134_the_port_declares_what_this_host_serves | 留：候选是契约数 / 资产数 / 值 |
| test_135_the_windowless_host_edits | 留 / 无 §0.3 |
| test_137_the_interface_layer_is_absent | 留：候选是契约数 / 资产数 / 值 |
| test_138_run_script_really_runs_on_a_windowless_host | 留 / 无 §0.3 |
| test_139_the_flight_can_be_held_open | 留：候选是契约数 / 资产数 / 值 |
| test_13_gui_shell | 候选：needle 见 §5.2 |
| test_13_oracle_samples | 留：候选是契约数 / 资产数 / 值 |
| test_141_a_run_keeps_no_window | 候选：needle 见 §5.2 |
| test_141_the_counter_proofs_are_arithmetic | 留 / 无 §0.3 |
| test_141_the_fixture_the_judgment_assumes | 留：候选是契约数 / 资产数 / 值 |
| test_141_the_flag_matrix_of_the_plain_commands | 候选：needle 见 §5.2 |
| test_141_the_sources_say_it | 留：候选是契约数 / 资产数 / 值 |
| test_142_operators_install | 留：候选是契约数 / 资产数 / 值 |
| test_143_the_operator_api_is_a_leaf | 留：候选是契约数 / 资产数 / 值 |
| test_144_the_cursor_parks_on_the_old_frame_or_the_named_one | 留：候选是契约数 / 资产数 / 值 |
| test_144_the_internal_headers_are_guarded | 留：候选是契约数 / 资产数 / 值 |
| test_145_one_row_is_a_declaration_and_its_implementation | 留：候选是契约数 / 资产数 / 值 |
| test_146_the_window_paths_are_whitelisted | 留：候选是契约数 / 资产数 / 值 |
| test_148_the_session_actions_are_the_library_private | 留 / 无 §0.3 |
| test_14_sdef_real_spherical_deform | 留：候选是契约数 / 资产数 / 值 |
| test_150_the_view_state_names_are_operators | 留 / 无 §0.3 |
| test_151_the_render_core_is_the_only_way_to_draw | 留：候选是契约数 / 资产数 / 值 |
| test_152_one_command_one_png | 留：候选是契约数 / 资产数 / 值 |
| test_153_the_session_frame_and_its_device | 留：候选是契约数 / 资产数 / 值 |
| test_154_the_display_switches_are_operators | 留：候选是契约数 / 资产数 / 值 |
| test_155_the_window_run_draws_with_the_gpu | 留 / 无 §0.3 |
| test_156_the_window_shows_the_grid_the_axes_and_the_handles | 留 / 无 §0.3 |
| test_15_packaged_acceptance_extended | 留：候选是契约数 / 资产数 / 值 |
| test_15_timeline | 候选：needle 见 §5.2 |
| test_161_the_menu_turns_the_display_switches | 留 / 无 §0.3 |
| test_162_the_material_segments_of_an_instance | 留：候选是契约数 / 资产数 / 值 |
| test_163_the_gpu_draws_once_per_material | 留 / 无 §0.3 |
| test_164_the_eight_cell_stream_and_the_grey_cpu | 留 / 无 §0.3 |
| test_165_the_gpu_culls_the_back_face | 留 / 无 §0.3 |
| test_167_the_blend_and_the_draw_order | 留 / 无 §0.3 |
| test_168_the_toon_ramp_and_the_specular | 留 / 无 §0.3 |
| test_169_the_sphere_maps | 留 / 无 §0.3 |
| test_170_the_standard_asset_through_both_renderers | 留 / 无 §0.3 |
| test_171_the_ambient_and_the_substitute_ramp | 留 / 无 §0.3 |
| test_172_the_bone_report_is_built_when_asked | 留：候选是契约数 / 资产数 / 值 |
| test_173_the_two_arms_on_one_state | 留：候选是契约数 / 资产数 / 值 |
| test_174_the_beat_hands_over_and_draws_in_two_cells | 留 / 无 §0.3 |
| test_175_the_batch_shares_the_asset_geometry | 留：候选是契约数 / 资产数 / 值 |
| test_176_the_same_frame_beat | 留 / 无 §0.3 |
| test_177_the_viewport_rebuilds_only_what_changed | 留 / 无 §0.3 |
| test_178_the_camera_move_does_not_skin | 候选：needle 见 §5.2 |
| test_180_the_batch_is_reconciled | 留 / 无 §0.3 |
| test_181_the_shot_entry_draws_the_frame | 留：候选是契约数 / 资产数 / 值 |
| test_183_a_call_is_a_reading_or_a_doing | 留 / 无 §0.3 |
| test_184_the_window_takes_input_and_acts | 留：候选是契约数 / 资产数 / 值 |
| test_185_the_window_readings_and_the_catch_up_seam | 留：候选是契约数 / 资产数 / 值 |
| test_186_the_probe_takes_a_script | 候选：needle 见 §5.2 |
| test_188_the_probe_is_the_python_entry | 留 / 无 §0.3 |
| test_189_the_bone_line_is_a_cone_between_two_markers | 留 / 无 §0.3 |
| test_18_interp_curve_attribution | 留 / 无 §0.3 |
| test_18_keyframing_loop | 候选：needle 见 §5.2 |
| test_190_the_row_model_reads_the_disk | 候选：needle 见 §5.2 |
| test_191_the_structure_view_selects_only | 候选：needle 见 §5.2 |
| test_192_a_drag_is_a_beat_per_displayed_frame | 留：候选是契约数 / 资产数 / 值 |
| test_193_the_ik_graph_comes_from_the_model | 留：候选是契约数 / 资产数 / 值 |
| test_195_the_keymap_and_the_window_key | 留：候选是契约数 / 资产数 / 值 |
| test_196_the_menu_opens_the_bone_overlay | 留 / 无 §0.3 |
| test_197_the_properties_follow_the_number | 留：候选是契约数 / 资产数 / 值 |
| test_198_frame_stepping | 留 / 无 §0.3 |
| test_199_the_capability_table_lands | 留 / 无 §0.3 |
| test_19_fold_integration | 留：候选是契约数 / 资产数 / 值 |
| test_19_ik_grab_key_space | 留 / 无 §0.3 |
| test_19_vertex_oracle_samples | 候选：needle 见 §5.2 |
| test_200_the_drag_produces_key_space_numbers | 留 / 无 §0.3 |
| test_201_the_candidate_waits_for_the_return | 留：候选是契约数 / 资产数 / 值 |
| test_202_the_selection_is_a_set | 留：候选是契约数 / 资产数 / 值 |
| test_203_a_drag_moves_the_selected_group | 留：候选是契约数 / 资产数 / 值 |
| test_204_the_time_view_shows_the_selected_rows | 留：候选是契约数 / 资产数 / 值 |
| test_20_project_file | 候选：needle 见 §5.2 |
| test_211_the_structure_columns_can_be_dragged | 留：候选是契约数 / 资产数 / 值 |
| test_213_the_structure_view_shows_the_whole_selection | 留：候选是契约数 / 资产数 / 值 |
| test_214_the_time_view_draws_the_whole_selection | 留：候选是契约数 / 资产数 / 值 |
| test_21_eval_probe_selfchecks | 留：候选是契约数 / 资产数 / 值 |
| test_220_the_marker_measures_what_it_picks | 留 / 无 §0.3 |
| test_221_the_marker_is_a_circle_or_a_square | 留 / 无 §0.3 |
| test_231_the_marker_wears_the_colours_of_its_bone | 留 / 无 §0.3 |
| test_232_a_spec_writes_the_first_sample | 候选：needle 见 §5.2 |
| test_233_the_camera_section_enters_the_spec | 留：候选是契约数 / 资产数 / 值 |
| test_235_the_channel_discipline_moves_to_authoring_time | 候选：needle 见 §5.2 |
| test_23_report_flag_scope | 留 / 无 §0.3 |
| test_23_vmd_key_order | 留：候选是契约数 / 资产数 / 值 |
| test_24_camera_interp_byte_order | 留：候选是契约数 / 资产数 / 值 |
| test_25_interleaved_tracks | 留：候选是契约数 / 资产数 / 值 |
| test_26_saba_harness_recipe | 留 / 无 §0.3 |
| test_27_collect_semantics | 留：候选是契约数 / 资产数 / 值 |
| test_27_invalid_params_exit_code | 候选：needle 见 §5.2 |
| test_28_clean_ik_truth_ingest | 候选：needle 见 §5.2 |
| test_29_silent_flags | 留 / 无 §0.3 |
| test_29_tda_miku_full_character | 候选：needle 见 §5.2 |
| test_30_deform_after_physics_frame_order | 留 / 无 §0.3 |
| test_30_internal_ik | 留：候选是契约数 / 资产数 / 值 |
| test_32_motion_edit | 留：候选是契约数 / 资产数 / 值 |
| test_33_write_back | 留：候选是契约数 / 资产数 / 值 |
| test_34_session_camera | 留：候选是契约数 / 资产数 / 值 |
| test_35_inserted_curve_rule | 留：候选是契约数 / 资产数 / 值 |
| test_36_session_honesty | 留：候选是契约数 / 资产数 / 值 |
| test_37_refuse_ik_solved_keys | 候选：needle 见 §5.2 |
| test_38_append_translation_key_space | 留 / 无 §0.3 |
| test_39_append_fixture_shape | 留：候选是契约数 / 资产数 / 值 |
| test_40_ik_derive_fold | 留：候选是契约数 / 资产数 / 值 |
| test_40_ik_graph_from_model | 候选：needle 见 §5.2 |
| test_40_ik_takeover_invoke | 留：候选是契约数 / 资产数 / 值 |
| test_41_fold_agrees_with_the_session | 留：候选是契约数 / 资产数 / 值 |
| test_42_ik_chain_matches_real_mmd | 候选：needle 见 §5.2 |
| test_43_near_reach_motion | 候选：needle 见 §5.2 |
| test_45_append_source_written_back | 留：候选是契约数 / 资产数 / 值 |
| test_48_ingest_witnesses | 候选：needle 见 §5.2 |
| test_50_lamb_witness | 留：候选是契约数 / 资产数 / 值 |
| test_58_real_mmd_attribution | 留：候选是契约数 / 资产数 / 值 |
| test_60_file_actions | 候选：needle 见 §5.2 |
| test_60_sha256_single_implementation | 留 / 无 §0.3 |
| test_63_export_baked_vmd | 候选：needle 见 §5.2 |
| test_65_physics_in_the_window | 留：候选是契约数 / 资产数 / 值 |
| test_68_export_progress | 候选：needle 见 §5.2 |
| test_69_strings_point_at_real_things | 留：候选是契约数 / 资产数 / 值 |
| test_70_atomic_bake_products | 留：候选是契约数 / 资产数 / 值 |
| test_71_comments_carry_no_ticket_or_doc_pointer | 留：候选是契约数 / 资产数 / 值 |
| test_72_joint_limit_guard | 留：候选是契约数 / 资产数 / 值 |
| test_73_mode2_angular_guard | 留：候选是契约数 / 资产数 / 值 |
| test_73_vmd_physics_byte | 留：候选是契约数 / 资产数 / 值 |
| test_74_mmd_tools_replay | 留：候选是契约数 / 资产数 / 值 |
| test_75_preroll | 候选：needle 见 §5.2 |
| test_76_physics_hang | 留：候选是契约数 / 资产数 / 值 |
| test_77_implicit_ground | 留：候选是契约数 / 资产数 / 值 |
| test_77_non_finite_adjacent_holes | 留 / 无 §0.3 |
| test_77_non_finite_readings | 留 / 无 §0.3 |
| test_77_probe_world_and_identity | 留 / 无 §0.3 |
| test_77_rewind_and_the_layer | 留 / 无 §0.3 |
| test_77_step_inputs_one_source | 留 / 无 §0.3 |
| test_77_world_advance | 留：候选是契约数 / 资产数 / 值 |
| test_79_physics_long_range | 留：候选是契约数 / 资产数 / 值 |
| test_80_asset_policy | 候选：needle 见 §5.2 |
| test_81_engine_math_single_implementation | 留 / 无 §0.3 |
| test_84_api_json_control_port | 留 / 无 §0.3 |
| test_84_api_json_documents | 候选：needle 见 §5.2 |
| test_84b_packaged_api_doc | 候选：needle 见 §5.2 |
| test_85_link_determinism_flag | 留：候选是契约数 / 资产数 / 值 |
| test_86_deterministic_relink | 留 / 无 §0.3 |
| test_89_session_source_group | 留：候选是契约数 / 资产数 / 值 |
| test_91_console_and_executor | 留：候选是契约数 / 资产数 / 值 |
| test_92_control_port | 留 / 无 §0.3 |
| test_92_kill_and_the_control_class | 留：候选是契约数 / 资产数 / 值 |
| test_92_limits_and_preferences | 留：候选是契约数 / 资产数 / 值 |
| test_92_what_the_port_runs | 留：候选是契约数 / 资产数 / 值 |
| test_93_control_port_notices_in_the_package | 留 / 无 §0.3 |
| test_97_mcp_skeleton | 候选：needle 见 §5.2 |
| test_98_mcp_can_act | 留：候选是契约数 / 资产数 / 值 |
| test_99_mcp_kill | 候选：needle 见 §5.2 |
| test_c3_append_translate | 候选：needle 见 §5.2 |
| test_c3c5_collect_assets | 留：候选是契约数 / 资产数 / 值 |
| test_flag_scope_sinks_into_operators | 候选：needle 见 §5.2 |
| test_io_vmd_curve_semantics | 留 / 无 §0.3 |

族理由：A 构造 / 环境 / 夹具 / 包与链接——期望来自产物或 pin；B 物理 / 姿态 / 数值——期望来自资产或规范；C 几何 / 顶点 / 动作 / 导出——期望来自 PMX / VMD / ABC；D 窗口 / 界面 / 读数——同一次跑内两臂之差；E 会话 / 算子 / 账本 / 控制口 / 宿主——契约数或退出码。

## 9. helper 根因

### 9.1 accounting 一族（`accounting_line_problems` + `account_line_of_a_step` 的四份拷贝）

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 调用者 / 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `tests/account_declaration_support.py:65-113` | 同义反复 | `accounting_line_problems(step)`：读一次零行账、做一次恰好一行，对着产品 `a_reading` 判 | 算子落错账 | 不会红：产品 `session_executor.cpp:591 the_one_line_verdict` 用同一个 `a_reading` 当场拒绝 | 删 | test_61 L438-441、test_62 L436-439（样张）、test_64 L393-395、test_66 L346-353、test_126 L386-387（样张） |
| 2 | test_61 L360-369、test_62 L401、test_64 L367-376、test_66 L297-306 | 手抄名单 | `account_line_of_a_step`：读一次 0、做一次 1，另加 test_66 的"落前台记录"白名单 | 分错账 | 合法新增一个动作 / 合法改分账：红（白名单里没有它） | 删 | 与 #1 同源；test_66 的白名单见 §4.2 第 4 行 |
| 3 | test_59 L139-170 | 手抄名单 | `ACCOUNT_LINE`：31 条动作 → 行数（+ 中文理由） | 动作分错账 | 合法新增菜单动作：KeyError，整模块红 | 删 | 见 §4.1 第 1 行 |

### 9.2 help 与声明两向对账（同一份源）

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 调用者 |
|---|---|---|---|---|---|---|---|
| 1 | test_61 L346-357 与 test_66 L319-330（两份一模一样的 body） | 同义反复 | `help_versus_declaration_problems`：帮助报的参数集合与入口声明两向对账 | 帮助少报 / 多报 | 不会红：`entries.cpp:323 entry_help_text` 就是循环 `entry.params` | 删 | test_61、test_66；样张 test_62 的第 2 条同形 |

### 9.3 `words=` needle

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 调用者 |
|---|---|---|---|---|---|---|---|
| 1 | test_62 L448-451（样张）、test_64 L454-456、test_66 L357-359 | 散文片段 | `for word in words: assertIn(word, step["message"])` | 结论 / 拒绝不点名 | 换一句同样正确的判词：红 | 删 | 失败面由 rc、status、具名格判（§4.2 第 6 行） |

### 9.4 判据自己那份报告的措辞

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 调用者 |
|---|---|---|---|---|---|---|---|
| 1 | test_87 L789-820、test_84_api_json_exit L246-287、test_92_window_follows_the_port L261-307、test_141_the_command_line L346、test_67 L331、test_114 L621、test_136 L455、test_02_fixture_provenance L176、test_fixture_channel_discipline L278、test_123 L230 | 谓词自检 / 措辞 | `assertIn("<自己写的一句话>", problem / report / " ".join(problems))` | 判定函数坏了 | 换一种同样正确的判定实现或判词：红；判的是器械不是产品 | 删 | 它们各自模块的 CanGoRed 臂；注入记进票面注入表（样张第 4-5 条同形） |

### 9.5 器械自报的拼法

| # | 位置 | 形状 | 判据原文 | 拦的真事 | 合法改动会红在哪 | 动作 | 调用者 |
|---|---|---|---|---|---|---|---|
| 1 | test_83 L163-166 | 布局 | `assertIn("60/60 检查通过")` | 器械少跑一条 | 换一种同样正确的汇总写法：红 | 改 | 数 `decl` 行（每条检查一行） |
| 2 | test_12_key_order L?（已在票 19 删掉同形的那一条） | 布局 | 探针自报的"15/15 检查通过" | 器械少跑 | 换一种写法：红 | 删 | 已删；这里只记同一族的先例 |

## 10. 移档

移档单独开票，排在删判据之后；这里只列这一遍看见的主题。

| 模块 | 主题 | 现档 | 应到 | 依据 |
|---|---|---|---|---|
| test_71_comments_carry_no_ticket_or_doc_pointer | 提交钩子的注释规则 | 快档 | 自检档 | 与已在自检档的 test_157 判同一条规则的另一面；判的是测试机器（提交时的钩子） |
| test_61_recorded_bytes_eol | 录下来的文件的行尾（`.gitattributes`） | 快档 | 自检档 | 判的是仓库里录下来的字节，不是产品 |
| test_fixture_channel_discipline | fixture 生成器与注册表 | 快档 | 自检档 | spec 的"不入镜"条款 + 主题是测试机器 |
| test_02_python_home / test_02_python_embed / test_02_python_pin / test_02_dsh_root / test_02_fixtures / test_02_fixture_provenance_pins / test_02_vendor_verify | 解释器、检出根、夹具、vendor 源 | 快档 | 自检档（建议，需一次性决定） | 判的是这台机器上的检出与资产；产品换一种正确写法不会红在这里 |
| test_60_sha256_single_implementation / test_81_engine_math_single_implementation | "这个仓库里只有一份实现" | 快档 | 自检档（建议） | 判的是源码树 / 构建图的结构（它们自己读的是编译数据库与链接图，不是产品行为） |
| test_26_saba_harness_recipe | mise 配方与 fetch 任务 | 快档 | 自检档 | 主题是构建脚本 |
| 其余产品模块 | 产品 | 不动 | 不动 | 主题相符；产品内部快 / 全分工不动 |

## 11. 不入镜 / 判不了 / 待办

- 不入镜：`tests/*.cpp` 测试见证、fixture 生成器、自检档模块的 §0.3（自检档单独一波）。
- 判不了（要一次行级判读 + 资产 / 规范，不跑测试）：test_04_eval L910 的重锚 golden、test_55_fixture_shape 的两条实测带、test_03_start_frame_semantics 的 0.27203917、test_05_physics 的 1e-5 容差。§7 给了"改成什么"，没给"改成哪个值"。
- 需要一次读数：test_160 与 test_194 的几何阈值藏在 C++ 探针里（`tests/*.cpp`，不入镜）；要判它们得先读那份见证，列待办。
- 291 处计数候选按 §6 的尺子批量裁过；少数"清单数"可能藏在没抽到的 `len(x) == len(y)` 里（两侧都来自产品），铺满时按同一把尺子抽读。
- 删掉的那几面覆盖与重新立的条件：state 文档的格序（重新立：格序进 `--help` / ADR）；审计正文截断（重新立：产品给 `truncated` 一格）；"这次调用落哪个账"（重新立：产品有一格报它）；帮助参数表（重新立：帮助变成机器消费的出口）；"这三句拒绝只在算子层写了一份"（已在票 05-20 删掉，重新立：链接期读数）。

## 12. 要你签的边界

1. 状态行 / 声明表：同一份源的两向对账删（test_123 的格序、test_125 的 state 家族对账）；单向包含留（test_125 "每个读数有自己的面"）；清单数删（"恰好五个读数"）。
2. 账本：`accounting_line_problems` 一族全删（含四份 `account_line_of_a_step` 拷贝）；手抄的 `ACCOUNT_LINE` 与 `THE_LINE_LANDS_IN_THE_RECORD` 删；"一次调用恰好一行"留。
3. 帮助：`help_versus_declaration_problems` 两向删；`A_PARAMETER_ROW` 改为容忍渲染变化；`[HELP-PAYLOAD]` 两把尺留。
4. 文本：118 处散文 needle 默认删；needle 里带一个具体值的改判那个值；见证 / 注入标记留（它们是前提）。
5. 散文形状：test_77_audit_text 的"括号成对"删；要判截断就等产品给一格。
6. 数值：实测带与实测容差改（§7 第 1、2、4、5、6 条）；资产 / 规范事实留。
7. 移档：§10 那一批按主题移自检档，单独开票；本文件不搬文件。
8. §8 的"留"档是按形状清单 + 族理由给的，不等于逐条读过；铺满时按同一把尺子抽读，抽到的按 §2-§7 的格式补行。

