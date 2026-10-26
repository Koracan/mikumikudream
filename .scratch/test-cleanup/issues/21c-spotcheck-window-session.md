# 21c: 抽读出来的窗口 / 会话 / 控制口（D/E）

**What to build:** 按 `.scratch/test-cleanup/audit-03-spotcheck.md` §5、§6 的候选改下列模块；§7 抽读后留的不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc21c`（branch `test-cleanup/21c-spotcheck-c`）
**Files:** `tests/test_113_the_viewport_entries_take_the_preview.py`、`tests/test_153_the_session_frame_and_its_device.py`、`tests/test_195_the_keymap_and_the_window_key.py`、`tests/test_102_command_phases.py`、`tests/test_124_session_actions_are_operators.py`、`tests/test_127_the_answer_says_it_refused.py`、`tests/test_134_the_port_declares_what_this_host_serves.py`、`tests/test_92_limits_and_preferences.py`、`tests/test_98_mcp_can_act.py`、`tests/test_97_mcp_skeleton.py`、`tests/test_141_a_run_keeps_no_window.py`。其它文件禁止改。
**Depends on:** 无

- 删判据自身的报告措辞（test_113 / test_127 / test_92）与 `"renderer"` / `"refusing:"` 这类散文；留值 / 标记 / 退出码。
- 把"有且仅有 / 有序"改成 `assertIn`：test_113 的起点集合、test_102 的 extra 与 PHASE_NAMES、test_134 的 SHARED_OPS 与 INTERFACE_BLOCKS；test_124 的 `"<name>:"` 前缀改成读 `refusal_operator` 格。
- test_195 的同义反复删；test_92 的 `field + "=" in raw` 改成解析 `[PORT]` 行再判键在。
- 留 rc / status / 具名格 / 独立两面。
- 同族扩围（验收前加进来）：`test_97` 与 `test_141` 里那两句 `[FAIL] mmdm-mcp: refusing:` needle 按 `test_98` 的同一处理——留 `[FAIL]` 标记与动词名，删掉 `refusing:` 这段措辞。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_113*|test_153*|test_195*|test_102*|test_124*|test_127*|test_134*|test_92_limits*|test_98*' -j 2` 绿。（4 趟全绿，见读数表）
- [x] 至少两条改写反证（加一条相位 / 一条请求仍绿；删掉名字红）。五处改写各做了一组，见反证表。
- [x] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
- [x] 扩围：`mise run test --no-build --pattern 'test_97*|test_141*' -j 2` 两趟绿（81 条，见读数节）。

## Readings

### 跑法与计数

`mise run build`（rc=0）之后，同一趟 pattern（`--no-build`、`-j 2`），exe-sha256 全程 `3155e4bc8156e758cbb511d47db404056eaa2e58489e826b322c45991e483c52`，树 `c01c5f83`：

| 时刻（结果文件 `build/test-results/<时刻>-pattern-j2.txt`） | 树的状态 | cases | pass | fail | skip |
|---|---|---:|---:|---:|---:|
| `20261026T154024Z` | 改前（这 9 份文件的 HEAD 原文） | 92 | 92 | 0 | 0 |
| `20261026T154516Z` | 改后第 1 趟（55.6 s） | 92 | 92 | 0 | 0 |
| `20261026T154816Z` | 改后第 2 趟 | 92 | 92 | 0 | 0 |
| `20261026T154920Z` | 改后第 3 趟 | 92 | 92 | 0 | 0 |
| `20261026T155243Z` | 提交之后（`b9e25922`，dirty=no） | 92 | 92 | 0 | 0 |

- 改前改后计数完全一致：没有哪一条因为被改写换了 verdict，删掉的断言也没让哪条用例变空（每条仍判 rc / 具名格 / 盘上产物 / 同一跑的另一臂）。
- 落地改动的用例（都 pass）：`test_113` 的 `test_every_face_of_each_run_reads_the_mode_that_run_asked_for` 与 `test_the_refusal_names_the_value_it_got_and_both_legal_names_and_does_nothing`；`test_153` 的 `test_choosing_gpu_is_refused_and_the_cell_stays_where_it_was` 与 `test_gpu_is_a_named_refusal_and_leaves_no_file`；`test_195` 的 `test_the_table_carries_the_three_rows_and_the_menu_carries_the_same_combination`；`test_102` 的 `test_an_ordinary_answer_carries_no_phase_block` 与 `test_the_names_are_the_ones_the_declaration_declares`；`test_124` 的 `test_the_two_window_actions_are_refused_by_name_and_do_nothing`；`test_127` 的两条 `TheCounterProofTest`；`test_134` 的 `test_the_front_end_without_an_interface_layer_reports_one_table` 与 `test_the_second_table_says_which_block_every_request_of_that_layer_answers_with`；`test_92_limits_and_preferences` 的 `test_all_three_limits_are_reported_where_a_client_can_read_them`、`test_the_status_bits_are_there_and_agree_with_the_measured_time`、`test_the_whole_response_arrived_and_is_one_json_object`；`test_98_mcp_can_act` 的 `test_every_verb_that_needs_an_argument_refuses_a_call_with_no_arguments`。
- 前三趟跑在未提交的树上（verdict 行记 dirty=yes，树号仍是 `c01c5f83`），第四趟跑在提交后的树上（`b9e25922`、dirty=no）：字节没变，读数一样。
- 本票只跑了 pattern：快档、全量档、自检档都没跑（票只要求 pattern）。

### 反证

只改捕获读数与它们的副本，产品源码没动。驱动是这一次的一次性脚本 `build/test-tmp/tc21c-ce/driver.py`（不进仓库，`build/` 已被忽略）。"改前"是这一行原来的形状（驱动里按原文重写一遍），"改后"是改写后的判据。"产品那一份"取自 `mmdm --api-json`、`mmdm_gui --api-json`、一次真端口的 `[PORT]` 行，以及两次 `run_operator` 的拒绝。

| 面 | 喂进去的 | 改前 | 改后 |
|---|---|---|---|
| test_102 phases 格 | 真答案多出来的格子 `[phases]` | green | green |
| | 合法地多一格（`phases` + `phases_declared`） | RED（恰好只许多这一格） | green |
| | 相位答案里没有相位块 | RED | RED |
| test_102 声明 vs 答案 | 真声明（九条）与它对的答案 | green | green |
| | 合法地加第十个相位（声明与答案同时加 `viewport_beat_compose`） | RED 两处 | green |
| | 声明里删掉 `edit_digest`（答案仍带） | RED | RED（点名 `edit_digest`） |
| | 答案里删掉 `motion_encode` 的读数（声明仍写） | RED | RED（点名 `motion_encode`） |
| test_134 SHARED_OPS | 命令行那张表原文（六条） | green | green |
| | 合法地多一条请求（`execute`） | RED | green |
| | 同样六条换一次序 | RED | green |
| | 抽掉 `kill` | RED | RED（点名 `kill`） |
| test_134 INTERFACE_BLOCKS | 窗口那张表原文（`widgets` / `window`） | green | green |
| | 合法地多一条界面层请求（`widgets_dump` 借 `widgets` 那一块） | RED | green |
| | 两行换一次序 | RED | green |
| | 抽掉 `window` 那一行 | RED | RED（点名 `(window, window)`） |
| test_113 世界起点 | 两个合法预览各自的起点 | green | green |
| | 两个预览把起点报反了（swap） | green（集合仍相等，这就是旧形状看不见的那一面） | RED（逐个模式点名） |
| | 两个预览报同一个起点 | RED | RED |
| | 合法地加第三个预览（两边一起加） | green | green（按 LEGAL 逐个对自己那一份起点判） |
| test_92 `[PORT]` 行 | 真 `[PORT]` 行 | green | green |
| | 三格限额换一次序 | green | green |
| | `limits=` 里抽掉 `max_request_bytes` | RED | RED（点名 `max_request_bytes`） |
| test_124 拒绝 | 两次真拒绝（`window` / `screenshot`） | green | green |
| | 换一种同样正确的拒绝（动作名在句中而不是前缀） | RED | green |
| | 两句拒绝一模一样（谁都没被点名） | RED | RED（点名两句相同） |

- test_113 那两条"合法改动"的读数要在这一栏里读：第三个预览加进 LEGAL 时 WORLD_START 也会一起长，所以旧的集合比较在那一格本来也是绿的（票面与审计 §5 第 1 行说的"红"在那一格不成立）；旧形状真正看不见的是"两个模式把起点报反"，改后点名到模式。

### 扩围：test_97 / test_141（验收前加进来）

同一趟跑法（`--no-build`、`-j 2`），exe-sha256 仍是 `3155e4bc…`：

| 时刻（结果文件 `build/test-results/<时刻>-pattern-j2.txt`） | 树的状态 | cases | pass | fail | skip |
|---|---|---:|---:|---:|---:|
| `20261026T155642Z` | 扩围第 1 趟 | 81 | 81 | 0 | 0 |
| `20261026T155733Z` | 扩围第 2 趟 | 81 | 81 | 0 | 0 |
| `20261026T160009Z` | 提交之后（`2c93f75e`，dirty=no） | 81 | 81 | 0 | 0 |

- 前两趟跑在未提交的树上（dirty=yes），第三趟跑在提交后的树上（`2c93f75e`、dirty=no）：读数一样。
- 收尾把两份 pattern 合成一趟（11 个模块、173 条）再跑一次：`20261026T160201Z`，`f77da525`（dirty=no），173/173 绿。
- 两句 needle 都住在已有的一条 subTest 臂里：用例数不因改写而变（没有新增用例，也没有空转的臂）。
- 反证（驱动 `build/test-tmp/tc21c-ce/driver2.py`，只读 shim 的 stderr 与它的副本）：

| 面 | 喂进去的 | 改前 | 改后 |
|---|---|---|---|
| test_97 缺 exe | 真拒绝（包里没有 mmdm.exe） | green | green |
| | 同一句去掉 `[FAIL]` 标记 | RED | RED |
| test_141 kill | 真拒绝（`kill now`） | green | green |
| | 同一句去掉 `refusing:` | RED | green |
| | 同一句去掉 `[FAIL]` 标记 | RED | RED |
| | 拒绝不点名词（`too many arguments`） | green（旧 needle 只看程序名与 `refusing:`，看不见动词） | RED（点名缺的那个动词） |

### 删掉了哪一面覆盖，重新立的条件

1. `test_113` `L271-273` / `L278-280` / `L320-322` / `L324-325`：删掉的是"红的理由行里要含那两个合法的预览名 / 含被抹掉的那个值 / 含 `exit_code`"——判的是判据自己那份报告的措辞。"喂另一臂的读数必须红"仍由同一条的 `assertTrue` 判，"拒绝少点一个合法值必须红"由逐值 `assertTrue` 判。重新立的条件：产品把拒绝或读数漂移的原因报成答案里的 code 格，那时判那一格的名字与值。
2. `test_113` `L262-263` `assertEqual(sorted(starts), sorted(WORLD_START.values()))`：改掉的是"起点集合恰好等于这两个值"。改成由 `LEGAL` 逐模式对自己那一份起点判 + 两两不同（不数个数）。
3. `test_153` `L423-425` 与 `L571` `assertIn("renderer", ...)`：删掉的是"那句拒绝里含 renderer 这个词"。请求里那个值（`gpu`）、退出码 2、那一格没被挪动、没落文件都留下；"这些动作需要一个真窗口 / 这一版只带 cpu"由算子表的 `context_requirements` 那一族（`test_146` / `test_134`）判。重新立的条件：产品把"缺的是哪一类渲染器"报成一格读数。
4. `test_195` `L267-270`（`with_a_menu_shortcut` / `the_two_readers_agree` 都等于 `count`）：同义反复——`count` 就是表长，那两个计数器由同一份表算出。逐行的 `menu_shortcut` 与 `same_combination` 留给上面那条循环。重新立的条件：那两个计数器不再由同一份表算出（各自独立来源）。
5. `test_124` `L174-175` `assertIn("window", answer.get("refusal"))`：删掉的是"拒绝里含 window 这个词"。`refused` / `exit_code 2` / 没有 `data` 格 / 状态未动 / 账户未动都留下。重新立的条件：答案里出现一格说"缺的是哪一样"。
6. `test_127` `L411-415` 与 `L430-434`：删掉的是"红的理由行里含 `refused` / `exit_code` 这两个词"。"折叠掉那一格必须红"与"把判定伪造成拒绝必须红"由同一条的 `assertTrue` 判。重新立的条件：产品把格子名作为读数报出来。
7. `test_92` `L467-468`：删掉的是按判据自己消息里的 `state=` / `complete=` / `deferred=` 过滤——消息一改口径，这条就变成空转。同一件真事（快请求与长任务那一跑的 status 三格一致）改成拿两臂的 `status` 格直接比，覆盖没丢。
8. `test_92` `L543-544`：删掉的是"红的理由行里含 `PREMISE_NOT_MET`"；"两轮读数落在同一 tick 时红的理由行里含 `PREMISE_NOT_MET`"由 `assertTrue(same_round, ...)` 判。重新立的条件：那条前提变成产品答案里的一格。
9. `test_98` `L389` `[FAIL] mmdm-mcp: refusing:`：把整句 needle 换成两个值——`[FAIL]` 这个标记（`docs/build` 的格式）与拒绝身上那个动词名（`op` / `py` / `request`）。`refusing:` 与程序名的排布是措辞，不判。
10. `test_97` `L343`：留 `[FAIL]` 这个标记；这一臂的拒绝点名的是缺的那一件（`mmdm.exe` 与它试过的位置，同一条里已有两句判），不点名动词，所以没有第二个值可留。`test_141` `L605`：同一句 needle 换成 `[FAIL]` + 动词名 `kill`——后者是真值，产品今天就在拒绝里点名它。重新立的条件：shim 把拒绝的种类（缺件 / 参数不对 / 找不到端口）报成一格。

### 与票面的出入

1. 票面写"`test_124` 的 `<name>:` 前缀改成读 `refusal_operator` 格"，但产品今天没有这一格（全仓 `refusal_operator` 零命中；`run_operator` 的答案里 `op` 是请求名不是被请求的算子名）。产品源码禁止改，所以"拒绝点名了它拒的是哪个动作"改成两臂之差：两个被拒的动作给的是同形拒绝、只有动作名不同，所以两句完全相同就说明谁都没被点名。这一条仍能被产品级改动打红（拒绝里不带动作名）。
2. 票面把 `test_92` `L467` 归在"删"里；实际做成改写（两臂的 `status` 格直接比），因为同一件真事能用产品自报的三格重判，删了会丢"快请求也报 finished / true / false"这一面。
3. `test_113` 那张表的第二行见反证节：票面与审计说的"第三个合法预览会红"在旧形状里并不成立（`WORLD_START` 会跟着一起长）。
4. `test_92` 的 `[PORT]` 解析要求 `limits=` 那一格仍是 `key=value` 空格分隔（`stdout_line` 与本模块另几处读数都按这个形制读）。审计里举的 `limits.max_request_bytes: 1048576` 那种渲染会红——它换的是整条 `[PORT]` 行的形制，不只是这一格。

### 注释的理由

- 没有新增注释。改动只加了各模块 docstring 里的票 21c tombstone（删了什么 / 重新立的条件），沿用本仓清理票的写法；`test_113` 两处旧注释里的"并点名"三个字随删掉的断言一起去掉。

### 未决

1. 本票只跑了 pattern：主 pattern 4 趟、扩围 pattern 2 趟（外加提交后一趟），没有快档 / 全量档 / 自检档读数。

