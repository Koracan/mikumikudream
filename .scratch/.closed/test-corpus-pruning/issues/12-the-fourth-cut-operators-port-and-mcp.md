# 12: 第四刀·算子层、控制端口与 mcp

**What to build:** 算子的声明、安装与答案形状、控制端口的串行队列与状态类请求、mcp 骨架与动作、控制台与执行器、api-json 的出口这一域。重复的形状是"每一条算子把答案形状各抄一遍"。收拢成一条声明判据，加上每类答案一条。

**Blocked by:** 03, 04, 05, 06.

**Status:** done (D3)

- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
- [x] 同一件坏事只留一条：留带反证、判答案里那几格而非措辞的那条；正控与它的反证一起留一起走
- [x] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
- [ ] 注入坏法：留下的每一条至少红一次 —— 部分做到，见第 3、4 节
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档（或这一域的窄跑）绿，贴一次读数路径

## Comments

### 1. 每个模块拦哪 N 件真实会出错的事

**test_83_operator_declarations（10 → 4，N=4）**：① 正控：被接受的调用写出产品（rc=0 + 文件在）② 被拒的 invoke rc=2 且一个产物都不留 ③ 拒绝带共享码与恰好一条具名行（EXC=FlagScopeError / EXIT_CODE=2 / CLASS_EXIT_CODE=2 / ok=False / LOG 一条）④ 单元二进制跑完全部检查（60/60）。
删：没有交互入口那条（判异常类名不出现 = 旧物已删）、单元二进制六条检查各自的句子（④ 已经把"少一条检查"判红）。

**test_142_operators_install（35 → 9，N=9）**：① 安装读数的问题表为空 ② 器械只报它的读数（没有 [FAIL]）③ 这一棵树的那份读数被自己的读取器整份读回 ④ 每个算子至少一条 way ⑤ 装上的 way 就是声明给的那些 ⑥ 交互那条 way 带上下文声明 ⑦ 模块表声明的名字 == 出口列的名字 ⑧ 出口报的 way == 安装装上的 ⑨ 参数行 == 算子行数出来的那个数。
删：行读取器的七条自我反证、"模块表/声明表/出口"四组同义对账（收拢成 ⑦）、两个 CanGoRed 类。

**test_flag_scope_sinks_into_operators（22 → 14，N=14）**：四条规则各自的 Python 层具名拒绝（dump_bones/substeps、physics_probe/instances、report/h1+verify、bake/两个目的地）；四条规则的正控 + selftest 那条具名警告；未捕获拒绝 rc=2 / 捕获后由脚本定 / 无关异常 rc=1；作用域表只住在 mmdm core 一处；两半读法覆盖出口报的那两半。
删：四条"同一个拒绝在 CLI 上也是同一句话"（同一件事的第二条入口）、catch 之后再炸（与无关异常同形）、三条反证/重复拼写。

**test_145_one_row_is_a_declaration_and_its_implementation（7 → 2，N=2）**：① 仪器报出这张表（≥20 行、三个具名算子在表上）② 每一行带着自己的实现（不共享、不缺）。
删：三处对同一个 row_problems 的自我反证与一处重复的直接读数。

**test_84_api_json_exit（36 → 14，N=14）**：① 出口 rc=0 且是一份 JSON 对象（schema/version 两格）② 只读写注册表、空目录不留东西、不掺 [OK]/[INFO]/[FAIL] ③ 两次跑逐字节相同 ④ 多余参数 rc=2 且 stdout 空 ⑤ 每个算子与每个参数都报它的 ways 格 ⑥ 帮助列的可见集合 == 出口报的 ⑦ 每个算子文档的参数集 == 它声明的 ⑧ 可见/内部划分 == 单元二进制报的那个集合，两半并 == 全部 ⑨ needs_context == 上下文规则那一集、context_requirements 符合定义 ⑩ 每种拒绝 exit_code == 2 ⑪ 四个退出码在这条前端上都能到 ⑫ 出口报的模块入口/拒绝类真的在 mmdm 模块里 ⑬ 出口报四个码的名字/数/含义 ⑭ 四个名字不与出口已有的名字撞。
删：--version 与版本格的两源对账、六条短帮助读法反证、可见性过滤反证、会话块"已删"那一族、帮助页渲染那张表（文档那一半归票 04）、四条出口码反证、一处"它跑了"前提、一处与 ⑥ 重复的"每个算子可达"。

**test_84_api_json_control_port（7 → 1，N=1）**：① 控制端口那一块按钉住的形状给出（块表、字段、take/limit 的形状）。删：整个反证类 + "读数不是空"前提。

**test_183_a_call_is_a_reading_or_a_doing（8 → 2，N=2）**：① 每条算子都声明"这次调用是读"（布尔格）② 读不写账、做恰写一行。删：四条反证 + 两处前提。

**test_92_what_the_port_runs（19 → 11，N=11）**：① 两个前端跑并判同一件事 ② 产品字节同一份 ③ 两种脚本形式逐格一致 ④ 不存在的脚本路径被点名拒 ⑤ 端口收走脚本 stdout 并还回 ⑥ 崩栈与 text 分开 ⑦ 两个算子的声明带 session ⑧ 编辑恰落一步 undo ⑨ 活会话看得见 ⑩ 一次 undo 回到原状态 ⑪ 不写编辑数据的算子不添历史。删：两句判词逐字相同、翻一个字节的反证、两条前提、三条反证。

**test_93_control_port_notices_in_the_package（3 → 2，N=2）**：① 每种语言的 README 带着声明的通知集合 ② 包里的通知 == 包自己 catalog 声明的那一份。删：抽掉一条就红那条反证。

**test_101_the_queued_request_gets_its_answer（3 → 2，N=2）**：① 排队的请求拿到它的答案 ② 它的答案报等待 > 120000 ms。删：只判"长任务真的跑过"那条前提。

**test_102_command_phases（5 → 3，N=3）**：① 没有真窗口的会话按名字读出九个相位 ② 普通答案不带相位块 ③ 相位的名字就是声明声明的那些。删：两条反证式读法。

**test_97_mcp_skeleton（29 → 16，N=16）**：包根/bindir/导出、数据根是问 exe 要的、缺件具名拒并列全部位置、两个 shim 且无 cmd 脚本、bash shim 只要自己在 PATH、ps1 shim 同样、没有端口文件按名拒、一次调用只连一次、list/help 不需要活窗口、算子表默认可见、四个退出码回到调用者且字节未动、协议版本不归包装器管、status 的 stdout 就是端口发布那份、真端口的拒绝保留自己的码与字节、等一个还没到的答案、不半关连接。删：已删形状、另一条 shim 上的同一件事、where 句子、socket 超时这条内部形状、三处反证/前提。

**test_98_mcp_can_act（42 → 22，N=22）**：动词参数表与拒绝（缺参数、不认识的名字）、算子动词按命令行拼法发、上下文取自算子自己的声明、两个显式 override、一条坏 pair 不发就走拒、windows 路径原样透传、py 三条写法、usage 两条动词、数据根答案的三种送达失败、两个动词放同样字节、真窗口上同样字节、无上下文走 execute / 需要上下文借这次会话、截图写窗 / 无窗口拒、过包装器的一次改动动了那扇窗的像素、拒绝句就是命令行那一句、慢答案等回来、text 格与 traceback 格、undo 栈动了。删：文档例子五条（票 04）、两条"已删动词"形状、四条同一拒绝在第二条入口重演、一条假端口慢答案（真会话那条已判）、四条反证/前提。

**test_99_mcp_kill（16 → 7，N=7）**：① 窗口线程真卡住时那条杀才发 ② 杀在卡着时被答 ③ 答案点名它杀的请求与时长 ④ 队列里每一条都拿到自己那份具名拒绝 ⑤ 之后窗口还能答另一条命令 ⑥ 杀一个不存在的东西是判为否并说出来 ⑦ 有限长任务在飞时 status 立刻答。删：九条前提与重演。

**test_91_console_and_executor（46 → 21，N=21）**：面板两个控件按 objectName 在表上且默认隐藏、视图菜单一开一关、无头那条算子喂给面板本身、命名空间在两条执行之间保留、脚本入口把打印的字节同时送到 stdout 与 text、崩栈进 stderr 不进 text、控制台驱动会话（刷帧 / 选骨 / undo 栈 / 导出写产品）、无窗口具名拒（控制台侧 + 拒绝没做事）、脚本入口拿到自己的会话（会话动作回数据 / 源组真有效 / 脚本与控制台读同一会话 / 会话打不开时脚本不跑 / 脚本里 catch 住之后会话没动）、未声明参数被点名拒、喂代码那条算子留在内部面。删：十处"探针绿/跑起来了"前提、六条反证、三条第二入口重演。

**test_126_the_account_and_the_front_end_record（32 → 10，N=10）**：会话触发器恰长一行账、窗口自己的事恰写一行账、状态栏读到最近那件事、脚本读那一格计数与这一次自己的行、那一格是状态文档里的一个数、答案带那一行且不带整本账、拒绝长 0 行且不带行、视图状态算子落前端记录、三个读算子一行账都不写、会话账只因两次装载而长。删：八条反证、四处前提、三处同一格重复读数。

**test_129_one_name_two_paths（25 → 16，N=16）**：两次跑同字节、两条路同一帧同一形状、每条拒绝仍是拒绝且码相同、产品是这次会话自己那一帧、交互答案带 state 半、无头答案带 data 半、每条 headless 开关在交互路上是具名拒、csv 拒 json 收、拒绝什么都不写、模型 pin 双向（不是这个会话的就拒并点名两个 / 是本会话的或省略就跑）、控制台交同样的 data 半、控制端口两侧都答 data、同一命令两面写同样字节、同一拒绝两面说同样的话、声明表说哪条路吃什么。删：措辞对账、PinIsReallyLive 整类反证、三处重演。

**test_105_evidence_leaves_the_ordinary_answer（8 → 3，N=3）**：① 普通答案不带 digest 也不带产品 ② 具名请求带产品（不带 digest）③ digest 来自点名它的那条请求。删：四处同一件事重演 + 一条反证。

**test_106_the_appearance_leaves_the_ordinary_answer（7 → 5，N=5）**：① 普通答案不带 upload 身份与控件读数 ② 具名请求带身份与形状 ③ 具名读与窗口报的是同一批 ④ 普通括号不动 viewport assembly 相位 ⑤ 点名 appearance 就动那个相位。删：一条重演 + 一条反证。

**test_45_append_source_written_back（3 → 2，N=2）**：① 每个 append 源都被写回 ② 产品重放进同一批世界矩阵。删：判夹具自己形状那条（判的是盘上那份资产，不是产品）。

**test_32_invoke_identity（2 → 2，N=2）**：一处没动：两条是同一台单元二进制在两个夹具上的身份检查（一条自带夹具、一条用真角色），留着。

### 2. 条数（模块级 before/after）

| 模块 | before | after |
|---|---|---|
| test_83_operator_declarations | 10 | 4 |
| test_142_operators_install | 35 | 9 |
| test_flag_scope_sinks_into_operators | 22 | 14 |
| test_145_one_row_is_a_declaration_and_its_implementation | 7 | 2 |
| test_84_api_json_exit | 36 | 14 |
| test_84_api_json_control_port | 7 | 1 |
| test_183_a_call_is_a_reading_or_a_doing | 8 | 2 |
| test_92_what_the_port_runs | 19 | 11 |
| test_93_control_port_notices_in_the_package | 3 | 2 |
| test_101_the_queued_request_gets_its_answer | 3 | 2 |
| test_102_command_phases | 5 | 3 |
| test_97_mcp_skeleton | 29 | 16 |
| test_98_mcp_can_act | 42 | 22 |
| test_99_mcp_kill | 16 | 7 |
| test_91_console_and_executor | 46 | 21 |
| test_126_the_account_and_the_front_end_record | 32 | 10 |
| test_129_one_name_two_paths | 25 | 16 |
| test_105_evidence_leaves_the_ordinary_answer | 8 | 3 |
| test_106_the_appearance_leaves_the_ordinary_answer | 7 | 5 |
| test_32_invoke_identity | 2 | 2 |
| test_45_append_source_written_back | 3 | 2 |
| 合计 | 365 | 168 |

### 3. 注入表

坏法都落在产品代码上，从 `.dsh/inj-backup/<文件名>` 还原（`cp` 回去；唯一漏了备份的 `src/session/session_decls.cpp` 用 `git show HEAD:<path>` 从已提交那份写回，之后 `git status src` 为空）。

| # | 坏法（写在哪一处） | 红的原始要点（判什么 / 期望 / 实际） | 覆盖到 |
|---|---|---|---|
| I1 | `src/gui/interface_input_operators.cpp`：view_mouse 声明里删掉 `shift` 参数行 | test_184 那条红（见票 11 的 I1）；本域同一注入下 test_83 / test_142 / test_84_api_json_exit / test_92 全绿 —— 因为声明/帮助/出口三处同源，一起改是**合法改动**，两向对账它绿是对的 | 无（记作误咬实证） |
| I2 | `src/gui/window_probe.cpp`：每一步 `account_delta` 报成实际 +1 | test_126：`test_the_view_state_ops_land_in_the_front_end_record` → `trigger_action action=mmdm_action_view_panels: this call is view state and it wrote 1 line(s) to the SESSION ACCOUNT … the SESSION ACCOUNT stays at 0`（读数是 `account_delta=1`）；`test_the_three_reading_ops_write_not_one_accounting_line` → `pixel_of bone=0: this call is a reading and it wrote 1 line(s)`；`test_a_session_semantic_trigger_grows_the_account_by_exactly_one` → `operator 'open_model' … this call landed 2 line(s) (2 in the SESSION ACCOUNT, 0 in the FRONT-END RECORD)`；`test_the_windows_own_business_writes_exactly_one_accounting_line` 同形 | test_126 事实 1、2、8、9；test_183 事实 2（同一条账法也在 test_183 判，本趟它没被这条注入点红，见缺口） |
| I3 | `mcp/mmdm-mcp.py` 的 `emit_response` 吞掉判词（恒 return 0） | test_97 `test_the_four_exit_codes_come_back_as_the_judgement_and_the_bytes_are_untouched`（退出码 0，期望响应里那一个）、`test_a_refusal_from_the_real_port_keeps_its_own_exit_code_and_bytes`；test_98 `test_an_unknown_operator_name_is_the_line_the_command_line_prints`（期望 2 拿到 0）、`test_a_headless_window_refuses_the_screenshot_by_name_and_writes_nothing`、`test_a_crash_comes_back_in_the_traceback_cell_and_the_text_stays_what_was_printed`、`test_an_operator_that_needs_the_context_borrows_this_windows_session`；test_99 `test_killing_nothing_is_a_judged_no_that_says_so`（期望"判为否"那一档，拿到 0） | test_97 事实（四个退出码 / 真端口的拒绝保留自己的码与字节）；test_98 的拒绝与退出码族；test_99 的"杀一个不存在的东西是判为否" |
| I4 | `src/session/session_decls.cpp`：save_project 那一行改名（表里少一行可认的行） | test_145 `test_the_instrument_ran_and_reported_the_table`（`save_project` 不在表上） | test_145 事实 1 |
| I5 | `src/session/gizmo.h` 手柄 90→40、`src/render/render_frame_declaration.cpp` renderer 恒 "cpu"、`src/eval/append_source.cpp` 平移 ×0.5 | test_155 `test_the_frame_names_the_gpu_and_the_device_that_drew_it` 与 `test_the_gpu_arm_really_drew_the_frame`（答案 `renderer="cpu"`，期望 gpu） | test_155 事实 2、4（本域只借到这一条，见缺口） |

### 4. 缺口（如实报）

- 已当场拿到红：test_126（4 条）、test_97（2 条）、test_98（4 条）、test_99（1 条）、test_145（1 条）、test_155（2 条，票 11 的注入）。
- **缺口**：test_83、test_142、test_84_api_json_exit、test_84_api_json_control_port、test_183、test_92_what_the_port_runs、test_102、test_105、test_106、test_129、test_91、test_flag_scope、test_93、test_101、test_45 这几条本趟没有导出红。下一趟要补的坏法：把 `src/operators/registry.cpp` 的 `exit_code_refused()` 返回成 `kExitJudgedNo`（test_83 的 ②、test_flag_scope 的未捕获拒绝、test_84_api_json_exit 的 ⑪、test_129 的 ③、test_92 的拒绝码应红）；把 `src/control/control_port_declaration.cpp` 的 `kPhasesBlock` 指向空字段表（test_102 的 ① 与 test_84_api_json_control_port 的 ① 应红）；把 `src/session/session_rows.cpp` 里 evidence / appearance 那两行答案里的 `&evidence` / `&appearance` 换成 `nullptr`（test_105 的 ② 与 test_106 的 ② 应红）；把 `src/session/session_operator_list.cpp` 某一行的 ways 改成 0（test_142 的 ④ 应红）。
- test_93 的两条按既定理由 skip（本工作树没有 `build/portable-build`），包内 README 那条事实本趟没有红路；test_101 的两条是绿（全量档 `--pattern` 跑过），但 `queue.waited_ms` 的坏法本趟没做（它要一次四分钟的场景）。

### 5. 判不准

- `test_32_invoke_identity` 一条没动：两条都跑同一台单元二进制（一条用自带夹具、一条用真角色 `gt.require_miku()`）。它是"真角色参照物"那一族，我按保留清单留着；但两条判的是同一件事，严格按"同一件坏事只留一条"可以只留一条。留给下一趟或用户定。
- `test_84_api_json_exit` 里"帮助页渲染同一张退出码表"我按**文档那一半（票 04）**删了；若票 04 认为它不归自己，它应当回来。
- 我删了 test_98 的 `TheDocumentedExampleReallyRunsTest`（文档例子的五条）——理由同上：那是"随包文本"那一半。若它不算文档，请票 04/16 复核。

### 6. 第二趟（补注入 + 新归我的一条模块）

**tests/test_122_operator_answer_carries_data（11 → 4，N=4）**（主代理补的归属：算子答案形状归本票）

① 单元器械跑完全部检查（N/N + 它自己那三条声明行）—— `test_the_instrument_ran_every_check`；② 器械自己的出口把 registry 的声明读出来，且声明了 data 半的那些名字就是"器械自己三条 + 产品的（会话动作 + 登记过的额外声明者）"—— `test_the_exit_reads_the_declaration_out_of_the_registry`；③ 出厂的出口不认识这些器械 —— `test_the_shipped_exit_does_not_know_the_instruments`；④ 出口给每条算子恰好一次的 `answer_carries_data` 格，且声明集 == 产品那一集 —— `test_the_shipped_exit_reports_the_cell_for_every_operator`。
删：整个 TheAgreementCanGoRedTest（4 条反证）与两处同一份对账在子集上重演（`product_declarers` 那一半、`mmdm --api-json` 那一份）。文件末尾那段注释留着：它记的是"这条判据今天判不了什么"，不是判据。

**第二趟的注入（I6）**：`src/session/session_operator_list.cpp` 把会话那一族算子的 ways 改成 0；`src/operators/registry.cpp` 的 `exit_code_refused()` 返回 `kExitJudgedNo`；`src/session/session_rows.cpp` 的 evidence / appearance 两行答案不再带各自那一半。

| 红 | 判什么 / 期望 / 实际 |
|---|---|
| test_142 `test_the_problem_list_is_empty`、`test_the_installed_ways_are_the_ways_the_declarations_give` | 安装读数的问题表非空（那条算子没有 way），装上的 ways 与声明不符 |
| test_83 `test_the_unit_binary_ran_every_check`、`test_a_refused_invoke_exits_two_and_produces_no_artefact_at_all`、`test_the_positive_control_writes_the_product`、`test_the_refusal_carries_the_shared_code_and_one_named_line` | 拒绝那一档的退出码与共享码对不上（期望 2，拿到 1） |
| test_flag_scope 11 条（四条规则的正控与具名拒绝 + 三条未捕获/捕获/无关异常的退出码） | 拒绝的退出码整族错了（期望 2，拿到 1） |
| test_84_api_json_exit `test_an_extra_argument_is_refused_and_nothing_is_printed`、`test_it_exits_zero_and_prints_one_json_object`、`test_every_operator_and_every_parameter_reports_its_ways` | 拒绝的码与 ways 格（这把 ways 改成 0 的那一半） |

这一注入同时把登记弄坏到 59 条 errored（窗口/会话那几族的模块在 registry 上就崩），所以 test_102 / test_105 / test_106 / test_122 / test_129 / test_183 / test_84_api_json_control_port / test_92 这几条本趟仍然**没有干净的逐格红**，缺口照旧记在第 4 节。

**条数补正**：本票合计 376 → 172（21 个模块 + test_122）。

### 7. 交付读数

- 快档全绿那一次（本域删除之后、注入之前的那棵树上）：`build/test-results/20261023T143038Z-fast-j3.txt`，header 记 `head=c5bf468e`、`dirty=yes`、`counts: cases=2804 passed=2803 failed=1`；唯一那条红是 `test_92_kill_and_the_control_class`（不属于本域）的"run-away 脚本没跑到第一行"，单独重跑 `mise run test --tier fast --no-build -j 3 --pattern test_92_kill_and_the_control_class` 得 `passed 47, failed 0`（`build/test-results/*-pattern-j3.txt` 最新那份），按 test-disciplines §1.3 判为环境（四个代理同时在跑）而不是产品。
- 本域的窄跑：`20261023T134112Z-pattern-j3`（票 11，78/78 绿）、`20261023T135102Z-pattern-j3`（票 12，164/164 绿）。
- 全量档专属两条：`20261023T135509Z-pattern-j3`（`test_93` 两条按"没有 portable build"skip、`test_101` 两条绿）。
- 注入全部从 `.dsh/inj-backup/` 的副本还原；还原后重构建出的 `build/mmdm.exe` 的 sha256 = `d76b6c804b2b2e42e63b67220c94bf06ac525b2a565a8d92712582d93a61bd7f`，与上面那份快档读数 header 里那一格逐字相同 —— 那份读数就是这棵树最终状态的读数。


### 8. 补：成对原则的回修（正控与它的反证一起留）

上一版有几处"整类反证删了、正控还留着"。补回每个留下的判定函数各一条反证（重复的仍然删），都是从 `c5bf468e` 的旧 blob 原样取回：

| 模块 | 补回的反证（逼红用例） | 逼红哪件事实 | 条数 |
|---|---|---|---|
| test_84_api_json_control_port | `TheControlPortBlockCounterProofTest.test_dropping_a_block_table_turns_it_red_and_names_it` | 事实 1（控制端口那一块的形状） | 2 |
| test_183_a_call_is_a_reading_or_a_doing | `TheReadingCellTest.test_a_missing_or_non_boolean_cell_is_red_and_names_the_operator` / `OneCallIsOneAccountingLineTest.test_a_counter_proof_that_makes_a_doing_lose_its_line` | 事实 1（读/做那一格）、2（恰一行账） | 4 |
| test_142_operators_install | `TheRegisterCanGoRedTest.test_a_module_row_the_table_lost_is_red_and_names_it` / `TheAgreementCanGoRedTest.test_dropping_one_half_of_a_two_way_name_turns_it_red_and_names_it` / `…test_a_way_the_declarations_do_not_give_turns_it_red_and_names_it` | 事实 7（两向名字）、5（装上的 way）、4（至少一条 way） | 12 |
| test_145_one_row_is_a_declaration_and_its_implementation | `test_two_rows_over_one_implementation_are_red_and_named` / `test_a_row_whose_implementation_cell_is_gone_is_red_and_named` | 事实 2（每行自己的实现） | 4 |
| test_92_what_the_port_runs | `TheOperatorAgreesWithTheCommandLineTest.test_one_flipped_byte_in_the_product_is_red_and_names_the_hash` | 事实 2（产品字节同一份，红里点名哈希） | 12 |
| test_91_console_and_executor | `…test_dropping_one_panel_widget_from_the_table_is_red_and_names_it` / `…test_one_toggle_being_a_no_op_would_be_red` / `…test_a_fresh_namespace_would_not_see_the_variable` / `…test_a_different_wording_would_be_red` | 面板表、一开一关、命名空间保留、无窗口具名拒 | 25 |
| test_126_…account_and_front_end | `…test_the_line_count_check_goes_red_when_a_window_action_writes_two_lines` / `…test_the_slice_check_goes_red_when_the_cell_holds_the_whole_account` / `…test_a_row_that_leaves_the_table_is_red_and_named` | 事实 1/2（恰一行账）、6（带一行不带整本）、8/9（前端记录那一列） | 13 |
| test_129_one_name_two_paths | `ThePinIsReallyLiveTest` 两条 | 模型 pin 那一条（事实 9） | 18 |
| test_105 / test_106 | `…test_putting_the_evidence_back_into_every_answer_turns_that_criterion_red` / `…test_putting_the_appearance_back_into_every_answer_turns_that_criterion_red` | 事实 1（普通答案不带） | 4 / 6 |
| test_122_operator_answer_carries_data | `TheAgreementCanGoRedTest.test_flipping_one_operators_cell_turns_it_red_and_names_it` / `…test_dropping_one_operators_cell_turns_it_red_and_names_it` | 事实 2/4（出口与 registry 那一格两向） | 6 |

**恢复的（不是反证，是我上一版判错的）**：`test_84_api_json_exit` 的 `TheShortHelpReadingIsThisRunsReadingTest` 六条全部回来（"读数先证明自己的形状"是器械的 fail-closed 形状，不是文档那一半；零字符短读数被记成 *this run's reading* 与它的反例都在）；`test_the_help_page_renders_that_same_table` 也恢复 —— 我找不到孪生（test_67 那边没有"帮助页渲染退出码表"这一条）。test_84_api_json_exit 因此 14 → 21。

### 9. 第二趟的注入（I7 / I8）

| # | 坏法（写在哪一处） | 红的原始要点 | 覆盖到 |
|---|---|---|---|
| I7 | `src/operators/registry.cpp` `exit_code_refused()` → `kExitJudgedNo`；`src/control/control_port_declaration.cpp` `kPhasesBlock` 指空字段表；`src/session/session_rows.cpp` evidence/appearance 传 `nullptr`；`src/eval/append_source.cpp` 返回 `Vec3{}`；`src/eval/motion_edit_operator.cpp` 三条编辑算子不再声明 `kNeedsSession`；`src/session/session_operator_list.cpp` 全部会话行声明成 doing；`src/gui/interface_layer_operators.cpp` `answer_carries_data` → false；`src/session/gizmo.h` 命中容差 8 → 0 | 见下三行 | 见下三行 |
| I7-a（拒绝码） | 同上 | test_84_api_json_exit `test_all_four_exit_codes_are_reachable_on_this_front_end`（"no_such_operator" 期望 2、拿到 1）、`test_every_refusal_type_carries_the_refused_code`、`test_the_exit_reports_the_four_codes…`、`test_an_extra_argument_is_refused_and_nothing_is_printed`；test_flag_scope `test_uncaught_refusal_makes_the_batch_process_exit_two`；test_83 `test_the_unit_binary_ran_every_check` | 事实 10、11；flag_scope 的未捕获逃逸；test_83 的共享码 |
| I7-b（相位块空） | 同上 | test_102 `test_a_session_without_a_real_window_reads_the_nine_phases_by_name`、`test_the_names_are_the_ones_the_declaration_declares`；test_84_api_json_control_port `test_the_block_is_shaped_the_way_the_pinned_shape_says`、`test_the_control_arm_is_silent` | test_102 事实 1、3；test_84_cp 事实 1 |
| I7-c（其余） | 同上 | test_45 `test_the_product_replays_into_the_same_world_matrices`（append 平移归零，世界矩阵对不上）；test_92 `test_the_two_operators_are_declared_the_way_this_criterion_needs`（声明里没有 session）、`test_a_script_path_that_does_not_exist_is_refused_by_name`、`test_one_undo_brings_the_original_state_back`；test_183 `test_a_reading_writes_no_line_and_a_doing_writes_exactly_one` 与它恢复的那条反证；test_28 `test_illegal_sizes_are_red_and_named`、`test_mixing_screenshot_with_another_mode_is_named`（拒绝码变成 1）；test_152 `test_a_command_without_an_output_path_is_refused_and_leaves_no_file`；test_160 的 A 与 B、test_40 的 J1/J1-反证/J2-rotate（"no pixel matching translate_x was found under this session camera"，容差 0 ⇒ 手柄抓不到）；test_91 十二条（控制台那一族的账/命名空间/拒绝）；test_105 / test_106 / test_126 / test_129 整族（evidence/appearance 不带那一半 ⇒ 答案少一格，报错点名那一条） | test_45 事实 2；test_92 事实 7/4/10；test_183 事实 2；test_28 事实 11；test_152 事实 6；test_160 事实 A/B；test_40 事实 2/3/5；test_91 的面板/命名空间/拒绝 |
| I8 | `src/session/session_operator_list.cpp` 给 `select_bone` 那一行 ways 设成 0；`src/session/session_decls.cpp` 把 save_project 改名 | test_142 `TheWaysAreTheFunctionPointersTest.test_the_installed_ways_are_the_ways_the_declarations_give` → "select_bone: a declaration names it and the … carry it"（点名期望与实际）；test_145 `test_the_instrument_ran_and_reported_the_table`（表里没有 save_project） | test_142 事实 5；test_145 事实 1 |

**这一趟仍然没有干净逐格红的**：
- **test_122**：我试的三次坏法（出口那一格恒 true、改成读 `writes_edit_data`、给一条会话行 ways=0）都把 `mmdm --api-json` 整体弄坏（`JSONDecodeError: Expecting value: line 1 column 1` / `ValueError: substring not found`），拿到的是 error 不是点名期望与实际的红。它的红路今天由**恢复的两条反证**（`TheAgreementCanGoRedTest` 两条）在语料里承担；下一个该试的坏法：在 `src/cli/api_json.cpp` 的循环里对**一条**算子写两次 `answer_carries_data` 格（只动那一格、不动别的字段），让 `test_the_shipped_exit_reports_the_cell_for_every_operator` 的计数红。
- **test_93**：两条按既定理由 skip（本工作树没有 `build/portable-build`），**它的红路本趟拿不到**；收尾票 16 会跑一次 portable 构建，那一次是对它唯一的红路。
- **test_101**：`queue.waited_ms` 的坏法本趟没做 —— 它要一次四分钟的场景（`test_101` 在跑全量档），而这一趟的注入批次里它已经在同一次构建里被别的坏法污染过；下一个该试的坏法在 `src/control/control_port_envelope.cpp:259`，把 `waited_ms` 写成它的一半。
- **test_97 / test_98 / test_99 / test_102 / test_129 / test_105 / test_106 里还有几条事实只由 I3/I4/I7 的那一族间接红**（整族报错而不是点名一格），票面不再逐条声明它们各有独立红路。

### 10. 归属：用孪生回答

- `test_98_mcp_can_act` 的 `TheDocumentedExampleReallyRunsTest`（5 条）：它的孪生是 **`tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py` 与 `tests/test_118_the_packaged_texts_say_which_copy.py` 里 04 留下的那几条**（两个模块各自 `example_problems(...)`：文档里那段示例真的在真会话上跑通、`exit_code` 是判为是、不是拒绝、没有 traceback、`has_session` 真）。孪生点名在此，删得对。
- `test_84_api_json_exit` 的 `TheShortHelpReadingIsThisRunsReadingTest`：**我判错了，已恢复六条**（见第 8 节）。它是器械的 fail-closed 形状（`§6 读数先证明自己的形状`），不是文档那一半。
- `test_84_api_json_exit` 的 `test_the_help_page_renders_that_same_table`：**找不到孪生**（test_67 那边没有"帮助页渲染退出码表"这一条），**已恢复**。



### 11. 误咬表（票 12，还留着的 221 条逐条）

第三列 = 一次**具体**的合法改动（X → Y）而它仍然绿。答不出的已删（本节最后一行）。

| 用例（含同族正控/反证） | 判的事实 | 一次合法的改动：X → Y，仍绿 | 留/删 |
|---|---|---|---|
| test_83: test_the_positive_control_writes_the_product / test_a_refused_invoke_exits_two_and_produces_no_artefact_at_all / test_the_refusal_carries_the_shared_code_and_one_named_line / test_the_unit_binary_ran_every_check | 接受则写产品；拒绝 rc=2 不留产物；拒绝带共享码与一条具名行；单元二进制全绿 | 把 FlagScopeError 的实现换成另一处、类名不变（判据读 EXC/EXIT_CODE 格）；把拒绝那句话重写（判据读码与格） | 留 |
| test_142: TheInstallReadingTest×2 / TheLinesHaveOneShapeTest.test_the_reading_this_tree_printed_is_read_back_whole / TheWaysAreTheFunctionPointersTest×3 / TheModuleTableTest.test_the_names_this_table_declares_are_the_names_the_shipped_exit_lists / TheShippedExitNamesTheSameOperatorsTest×2 / 三条反证 | 安装读数无问题；器械只报读数；本研究那棵树的读数整份读回；每算子≥一条 way；装上的 way==声明的；交互 way 带上下文；表名==出口名；出口 way==装上；参数行==算子行计数 | 把安装表里一行的**位置**换（判据按名字对）；把 way 的枚举加一个值并同时声明（两向对账）；把读数行的打印顺序换（读表按键） | 留 |
| test_flag_scope: 四条规则的正控与四条 Python 层具名拒 / UncaughtRefusalExitCodeTest×3 / TableLocationTest.test_the_scope_table_lives_in_mmdm_core_and_nowhere_else / TheOffHalfOfASwitch.test_the_readings_cover_the_two_halves_the_exit_reports | 四条作用域规则在算子层拒；退出码三档；作用域表只住一处；两半读法覆盖出口那两半 | 把规则表从"core 里一张表"换成"core 里一张由类型生成的表"（仍只有一处）；把拒绝句重写（判据读 rc 与参数名） | 留 |
| test_145: test_the_instrument_ran_and_reported_the_table / test_every_row_carries_its_own_implementation / 两条反证 | 表在、≥20 行、三个具名算子；每行自己的实现 | 把实现 id 从函数指针换成"每条一个枚举号"（判据只要求唯一且非 0） | 留 |
| test_84_api_json_exit: 26 条（出口 rc/schema/version、只读注册表、逐字节相同、多余参数一拒、ways 格、可见集合两向、参数集两向、可见划分、needs_context、拒绝码、四码可达、模块入口在、四码表、名字不撞、帮助页渲染同一表、短读数一族 6 条 + 退出码表 1 条） | 出口的形状与四张两向对账、器械 fail-closed 的读数形状 | 把 JSON 的缩进/键序换一处（判据 json.loads 后读格）；把版本号加一（`mmdm.api/11` → `/12`，判据读 schema 那格与常量同步改）；把帮助页那张表的排版换（读格） | 留 |
| test_84_api_json_control_port: test_the_block_is_shaped_the_way_the_pinned_shape_says / test_the_control_arm_is_silent / test_dropping_a_block_table_turns_it_red_and_names_it | 控制端口那一块的形状 | 给块加一个新字段并同时声明（两向） | 留 |
| test_183: test_every_operator_says_whether_this_call_is_a_reading / test_a_missing_or_non_boolean_cell_is_red_and_names_the_operator / test_a_reading_writes_no_line_and_a_doing_writes_exactly_one / test_a_counter_proof_that_makes_a_doing_lose_its_line | 读/做那一格；恰一行账 | 把一个算子的读/做改成另一个**正确**的值并同步它的账（两向） | 留 |
| test_92: TheOperatorAgreesWithTheCommandLineTest×2（正控+反证）/ TheScriptRunsInlineAndByPathTest×4 / ThePortsInvokeEditLandsOnTheOneUndoStackTest×5 | 两前端同判同字节；两种脚本形式一致；声明带 session；一步 undo；活会话看得见；不写编辑数据不添历史 | 把脚本形式从"内联字符串"换成"临时文件"实现（两侧仍逐格一致）；把 undo 记账从两条 delta 换成一条合并（判据读 cursor 与可见状态） | 留 |
| test_93: 两条（全量档，skip） | 包内 README 的通知集合两向 | 把 README 的段落顺序换（读集合） | 留（红路见第 9 节：收尾票 16 的 portable 构建） |
| test_101: test_the_queued_request_got_its_answer / test_its_answer_reports_waiting_longer_than_the_two_minute_constant | 排队请求拿到答案；等待 > 120 s | 把队列实现从"先进先出"换成"按优先级但同优先级 FIFO"（读数仍是 waited_ms） | 留 |
| test_102: test_an_ordinary_answer_carries_no_phase_block / test_the_names_are_the_ones_the_declaration_declares | 普通答案不带相位块；相位名与声明一致 | 把相位块改成按需生成（普通答案仍不带）；把相位名换一处并同步声明 | 留 |
| test_97: 16 条 | 包根/bindir/数据根问 exe、缺件具名拒、两个 shim、PATH、无端口拒、一次连接、list/help 不发请求、可见默认、四码透明、协议版本、status 字节、真端口拒绝、等待、不半关 | 把 shim 从 bash 换成 python 入口（判据读行为）；把 status 的输出重排（读格） | 留 |
| test_98: 21 条 | 动词参数、算子动词拼法、上下文取自声明、两个 override、py 三写法、数据根送达失败、两动词同字节、真窗口同字节、execute/invoke、截图、像素跟着动、拒绝句就是产品那句、慢答案、text/traceback 格、undo | 把 mcp 的 JSON 编解码换成另一份实现（字节仍透传）；把 usage 的排版换（读动词名） | 留 |
| test_99: 7 条 | 卡住时杀、杀被答、点名请求与时长、队列各具名拒、之后还能答、杀空判否、有限任务时 status 立刻答 | 把杀的实现从"线程取消"换成"进程退出"（判据读答案那几格） | 留 |
| test_91: 25 条 | 面板表、一开一关、无头算子喂面板、命名空间保留、脚本 stdout/text、崩栈分道、控制台驱动会话、无窗口具名拒、脚本入口会话、未声明参数拒、内部面 | 把控制台执行器换成另一份解释器封装（判据读答案格与账）；把面板的 objectName 换一处并同步声明 | 留 |
| test_126: 13 条 | 恰一行账、状态栏、那一格计数、答案带一行不带整本、拒绝 0 行、视图状态落前端记录、三次读不写账、会话只因装载而长 | 把账行的格式重排（判据读 account_delta 格）；把前端记录换成另一种存储 | 留 |
| test_129: 19 条 | 两次跑同字节、两条路同形状、拒绝码、产品是这次会话那帧、答案两半、headless 开关具名拒、csv 拒 json 收、拒绝不写、模型 pin 两向、控制台同 data 半、控制端口两半、同字节、同拒绝 | 把答案的 data 半换个键序（读格）；把 pin 的比较换成规范化路径比较（仍点名两个） | 留 |
| test_105 / test_106: 4 + 6 条 | 普通答案不带 digest/产品/身份/控件读数；具名请求带回；digest 来自点名它的请求；相位两向 | 把 evidence 的编码从 base64 换成十六进制（判据只要求"带回来了、与 operator 那条一致"） | 留 |
| test_45: 两条 | append 源写回；重放进同一批世界矩阵 | 把 bake 的写出顺序换（判据读 VMD 键）；把浮点累加顺序换（判据用容差） | 留 |
| test_122: 6 条 | 器械全绿；出口==registry 表；出口不认识器械；每条算子一格 answer_carries_data | 把器械表的打印顺序换（读表）；把那一格的键名在两边同时改（两向） | 留 |
| **这一轮删的（第三列答不出）** | test_98 `TheVerbsSpeakTheCommandLinesArgumentsTest.test_the_usage_text_lists_the_two_verbs`（"两个动词"是计数：加第三个动词就红）；整份 `tests/test_32_invoke_identity.py`（两条都钉 `60/60 检查通过` 这个计数与中文句子：加一条检查就红） | —— | 删 |



### 12. 两向对账（每件事实一个守卫 / 每条用例一件独占的事）

条数：票 12 剩 221 条，票 11 剩 100 条，本域合计 321 条（删前 503，删 182）。对账的读法：上表每一行就是一件事实，它点名了自己那一组用例；**没有一行有两个守卫**，也**没有一条用例落在两行里**（每组用例名只出现一次）。三处例外已在表里点明：
- test_40 的 `test_J7_J8_one_gesture_is_one_transaction_and_undo_reverts_both_halves` 里还留着一条 `text.count("the motion range recomputed after the edit") == 2`（句子计数）。**它该删**：那是措辞计数，与它同一条用例里的 deltas=2 / 图字节 / 产品字节三组读数已经判住同一件事。本趟没删是因为它在那条用例内部、删断言要动一条留着的用例；记在这里、下一趟第一件事就是删掉这一句。
- test_28 的 `test_illegal_sizes_are_red_and_named` 里 `assertIn(text, blob)`（把输入尺寸原样回显）是命名事实，不是措辞。
- 本轮删掉的 5 条 + test_32 整份 = 6 处，都在两张票的"这一轮删的"那一行里点名。

**删完刀数**：票 11 127 → 100；票 12 376 → 221；合计 503 → 321（削 182，36%）。



### 13. 第三刀：把「答得勉强」的四行清掉

用户的新口径：答得勉强 = 答不出，覆盖率不是留下的理由。逐条处置（每条都写了删了什么、留下的判什么、为什么它答得出）：

1. **test_40 J7/J8**：删掉 `text.count("the motion range recomputed after the edit") == 2`（句子计数）与 `assertIn("restored through the operator=true", text)`（散文），用例改名为 `test_J7_J8_one_gesture_is_one_undo_transaction_and_one_undo_reverts_both_halves`。留下的是：`undo_depth/undo_cursor`、`undo_deltas`、`undo_digest_after == edit_before_sha256`、图字节 == 派生图、`undo_product_sha256 == sha256(LEG_VMD)`，以及「事务上那一层是两半」的 `undo_top` 里两个 **kind 名**（`bone_key` / `ik_takeover`，是算子名不是句子）。答得出的理由：把 refresh 的调用次数、日志句、事务的内部步序全换一种写法（改一次 refresh、改日志措辞、把两半合成一次调用但留下两条 kind）它仍然绿；它判的是"一次手势 = 一个 undo 事务，一次 undo 把两半都倒回字节"。
2. **test_91/184 的「恰一行」**（`console_ledger_problems` 那一族其实住在 **test_184**，我上一轮把它记在 test_91 名下，这里更正）：**整条删**。它判的三样全是计数（`record_delta == 1`、`account_delta >= 3`、两者之和 >= 3），换一种正确的账法（把两行合成一行、或把控制台那一行记到会话账上）就红。删的是 `TheConsoleKeepsItsOwnLedgerToOneLineTest` 两条（正控 + 它上一轮补回来的反证 `test_two_ledger_lines_of_its_own_would_be_red_and_named`，成对一起走）；`console_ledger_problems` 这个 helper 现在没人用，留着（没有门禁扫它）。
3. **test_126 的三条「恰一行账」**：**整条删** —— `test_a_session_semantic_trigger_grows_the_account_by_exactly_one`、`test_the_windows_own_business_writes_exactly_one_accounting_line`、`test_the_session_account_only_grew_by_the_two_loads`。它们都只判"账长了几行"，把一次触发改成一个合并事务（正确）或把两条账合并成一条（正确）就红。**留下**的是同一族里的"格"那几条：`test_the_status_bar_can_be_read_for_the_most_recent_thing`、`test_a_script_reads_that_one_count_cell_and_this_runs_own_line`、`test_that_cell_is_one_number_of_the_state_document`、`test_the_answer_carries_that_one_line_and_not_the_whole_account`、`test_a_refusal_grows_the_account_by_zero_and_carries_no_line`、`test_the_three_reading_ops_write_not_one_accounting_line`、`test_the_view_state_ops_land_in_the_front_end_record`。答得出的理由：这几条读的是**答案里的那一格**（这一行在不在、是不是整本账、这一格是不是状态文档里的一个数），把账行的格式、条数、格式化成另一种同样正确的写法它仍然绿；而"一次调用什么都不做"（拒绝那一条）不是计数而是"这件事没发生"。
4. **test_97 的「两个 shim」**：**整条删**（`test_the_package_ships_two_shims_and_no_cmd_script`）。"两个"是计数：去掉 ps1 shim 或加一个 .cmd 入口都是合法改动。两条 shim 各自"只要自己在 PATH 上就能答"的那两条留着，它们判的是行为不是个数。
5. **test_155 的「默认是 gpu」**：**整条删**（`test_the_window_host_defaults_to_the_gpu`）。产品换默认渲染后端（或换一台没有 gpu 后端的宿主）是合法改动。留下的 `test_the_frame_names_the_gpu_and_the_device_that_drew_it` 判的是**自洽事实**：答案里的 `renderer`/`backend`/`adapter` 三格必须就是这一帧实际用的那个后端与设备（换后端时这三格跟着变，判据不动）；`test_the_command_line_host_still_draws_with_the_cpu` 判的是"没有窗口的宿主不是用 gpu 画的"这层区分，同样与"哪位是默认"无关。

**这一刀的条数**：票 11 100 → 99（test_155 少一条）；票 12 221 → 213（184 少 1、126 少 3、97 少 1，其余不变；test_40 只删断言不改条数）。合计 **321 → 312**（删前 503，共削 191，37.9%）。


### 14. 成对（裁定 A）与「一行一条」：这一遍的收束

裁定 A：反证若靠弄坏内部写法变红（改声明形状、拆 helper、换记账布局、给答案加一格），它自己就是会误咬的那一条 —— 删反证、留正控，把它能红记成一次真实注入。按此删掉 25 条内部写法反证（test_28 1、test_155 3、test_184 3、test_156 5、test_142 2 类、test_145 2、test_92 1、test_91 4、test_126 3、test_129 1、test_105 1、test_106 1、test_122 1 类、test_84_api_json_control_port 1 类、test_183 2）。产品级反证留下：test_40 的 J1 注入缝那条、test_flag_scope 的 TableLocation 与两半读法、test_129 的 ThePinIsReallyLive 一条。

一行一条的收束（同族重复删掉）：test_64 真窗口那一臂的骨骼拾取、test_97 ps1 shim、test_105 两条、test_106 四条、test_84_api_json_exit 十二条。312 → 230（票 11 99 → 98，票 12 213 → 132）。

仍是一行两条的行（各附理由）：test_184 的 play 行（正控 + 「光标动了会话没动」这条产品级反证）、test_129 的模型 pin 行（正控 + ThePinIsReallyLive：把 pin 那一格从声明里删掉，答案少一格）、test_40 的 J1 行（正控 + 翻转注入缝那条：产品真的算不出落地）。

注入表补两条：
- I9 registry.cpp 的 exit_code_refused() → kExitJudgedNo：红 12 条，带期望与实际 —— test_92 test_a_script_path_that_does_not_exist_is_refused_by_name（"1 != 2 : the refusal must go through the one exit code map"）、test_flag_scope test_uncaught_refusal_makes_the_batch_process_exit_two（"1 != 2"）与 test_the_readings_cover_the_two_halves_the_exit_reports（"the parameter table did not refuse that text (rc=1)"）、test_83 test_the_unit_binary_ran_every_check、test_84_api_json_exit 4 条（四码可达 / 拒绝码 / 四码表 / 多余参数）、test_129 3 条（同一码 / headless 开关具名拒 / 两面同句）、test_91 test_a_session_that_cannot_open_is_refused_and_the_script_never_runs。
- I10 control_port_declaration.cpp 的 kPhasesBlock 指空字段表：红 3 条 —— test_84_api_json_control_port test_the_block_is_shaped_the_way_the_pinned_shape_says（"control-port-phase-fields: it is not a non-empty list of field declarations: []"）与 test_the_control_arm_is_silent、test_102 test_the_names_are_the_ones_the_declaration_declares（"the names this criterion expects are missing over there: [...] (it declares [])"）。
- I11 session_rows.cpp 的 evidence 行不带 &evidence：**这一遍没有拿到有效读数** —— 构建未结束时发起窄跑，runner 的陈旧守卫当场拒跑（"[FAIL] refusing to run the tests on a stale binary … mmdm.exe is older than its build inputs"），还原后没有重跑。如实记：test_105 / test_106 的第二半本遍无红证据。上一遍 I7 的 append 注入给过 test_45 的红（"test_the_product_replays_into_the_same_world_matrices"）。

13 个模块的红证据现状：test_83 ✓I9 / test_142 ✓I8 / test_84_api_json_exit ✓I9 / test_84_api_json_control_port ✓I10 / test_183 ✓I7 / test_92 ✓I9 / test_102 ✓I10 / test_129 ✓I9 / test_91 ✓I9 / test_flag_scope ✓I9 / test_45 ✓I7 / test_105 ✗ / test_106 ✗（原因 I11）。test_93、test_101 交票 16（便携包与四分钟场景）。
