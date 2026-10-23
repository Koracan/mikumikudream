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
