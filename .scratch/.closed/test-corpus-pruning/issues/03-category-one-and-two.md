# 03: 类目一与二：冻结臂、旧录制 pin 与"已删"的断言

**What to build:** 删掉"新旧对照"的两样——冻结的旧二进制臂、旧录制产物的逐字节 sha256 pin；以及"旧东西已删"的断言（"这个名字再也没有出现""那两个文件已经不在了"）。留下外部参照物（真 MikuMikuDance 采集、mmd_tools 回放、SDEF 锚点）与独立的 Python 镜像：那是"期望值不许由被测实现自己造"的那一半。

**Blocked by:** 02.

**Status:** done

- [x] 冻结臂与旧录制 pin 的用例消失；两份整模块删掉（旧面已删、窗口方言已删）
- [x] 外部参照物的行为判据与 Python 镜像仍在，且每一条仍能注入坏法变红一次（红里点名判什么 / 期望什么 / 实际拿到什么）
- [x] "旧物已删"那一扫只剩"陌生名字被拒绝"这一产品行为，不再有"这个名字不许出现在帮助 / 文档里"的措辞断言
- [x] 削过的模块各留一行 docstring（原来判什么、为什么删、什么条件下该重新立）；整份删的不留
- [x] 快档绿，贴一次读数路径

## Comments

落账：分支 `pr/prune-03` 提交 `328788b4` + 解冲突提交 `a4b2e0b7`（已合入 main 的 `6b06e202`），随后把 main `c5bf468e` 再合一次，得到 `c9228e09`。快档 3244 → 3048 例 / 217 模块（与 04、05 合起来算），整份删 `test_131` / `test_187`；最终三份读数在 `5993c03a` 上（只比 c9228e09 多票面），fast 整档绿（`20261023T141318Z-fast-j4`，head=5993c03a、dirty=no、3048 例）。

### 03 实施：冻结臂、旧录制 pin 与旧面断言

**落账**：分支 `pr/prune-03`，提交见本票面所在提交（基于 main `13e5a7d8`）。产品代码一个字节没动，只动 `tests/` 与本票面。

**实测计数（与 02 盘点的 122 / 49 对不上，原因见下）**

- 删除 36 例 / 14 模块；整份删 2 个模块（`test_131` 8 例、`test_187` 9 例）；改写若干断言（不改变用例数）见分模块表。
- 类目一：删 1 例（`test_129.TheHeadlessPathIsUnchangedTest.test_it_still_writes_the_recorded_bytes`），改写 5 模块的旧 pin/旧读法：`test_09`、`test_11`、`test_17`、`test_40`、`test_129`。另有 8 例冻结臂已在基线前的 `1b3758b5`（test_184 2 例）与 `5ee39d68`（test_186 6 例）删掉；它们不属于本票的 diff，但本票复核了那两笔。
- 类目二：删 35 例 / 13 模块：`test_131` 8、`test_187` 9、`test_141_the_counter_proofs_are_arithmetic` 4、`test_59` 3、`test_60` 2、`test_61` 2、`test_63` 1、`test_73` 1、`test_84_api_json_exit` 1、`test_84_skill_pointers` 1、`test_92_window_follows_the_port` 1、`test_125` 1、`test_188` 1。

**与 122 / 49 的差异（逐条核过实现，不是漏扫）**

- `122 / 16` 是关键词召回集：所有出现 `old / frozen / baseline / sha256 / previous / golden` 的用例，含大量输入与参照物 pin。按本票口径逐条看实现后，只有 `test_129` 那一条“期望值就是上一版产物字节”的用例整条只剩旧读法；其余旧 pin 嵌在仍成立的行为用例里，改写为同跑自报/同跑两臂相等（`test_09/11/17/40`，见下）。冻结臂本身已在基线前删除：`git show 1b3758b5` 删 test_184/test_186 的 `BASELINE_ENV`、`baseline_candidates()`、旧二进制比对；`5ee39d68` 删 test_186 最后两条冻结豁免。
- 保留下来的 64-hex pin 全部是输入/外部参照物或同版两条路，不是旧实现读法：真 MMD / MMDBridge 采集（`test_13/14/19/48/58`、`test_c3_append_translate`）、mmd_tools 回放（`test_24`）、`assets/mmd-authored` 的相机输入（`test_04c/23/24`）、Miku/lamb 资产输入（`test_43/50/80`）、vendor 归档与 Python pin（`test_02_*`）、以及 `test_55` 的同文件第二实现算术。它们若被删，按票面要求逐条按误咬轴判，本票判留。
- `49 / 24` 是名字口径召回：把“旧名字被按名拒绝”（rc=2/3、点名旧名、什么都没做）也算了进去。那一族正是 issue 要求留下的“陌生名字被拒绝”的产品行为，本票一条没删；只删“旧名字/旧文件/旧文案**不许出现**”的一次性验收，以及 ticket 号迁移的一次性验收。这就是 35 比 49 少的原因。

**8 条 scan 判留项的逐条去向（1A）**

| scan 行 | 用例 | 去向 |
| --- | --- | --- |
| 152 | `test_131...test_the_console_and_the_control_port_agree` | H4 删。原来判 console 与 control port 跑同一份脚本都到 DONE；今天没有一条跨前端等价判据。`test_124` 的模块 docstring 留了这一行，并点名各前端自己的答案读数在 `test_124.TheControlPortAnswersWithBothHalvesTest` 与 `test_129`。 |
| 155 | `test_131...test_the_mcp_front_end_has_only_the_two_verbs_left` | 由 `test_98_mcp_can_act.TheVerbsSpeakTheCommandLinesArgumentsTest.test_the_usage_text_lists_the_two_verbs`（保留并改写：只判 op/py 在动词表里）与同模块 `test_the_shot_shortcut_is_gone_and_the_screenshot_goes_through_py`（shot/session 返回 rc=3、no such entry）守。 |
| 246 | `test_187...test_the_scan_says_what_it_saw` | H4 删；`test_59` 模块 docstring 留一行。原来判 `check_window_dialect.py` 自报扫描面；源码级扫描没有产品读数可替代。 |
| 247 | `test_187...test_this_tree_is_clean` | H4 删；同上。原来判扫描器在这一棵树上 0 problem(s)；今天没有产品面能自报“源码方言已清”。 |
| 248 | `test_187...test_a_call_that_hands_op_to_the_probe_is_named_with_its_file_and_line` | H4 删；`test_59` docstring 留一行。产品侧只剩 `--op` 被按名拒绝（`test_59.FailurePathsTest.test_the_retired_dialect_is_refused_by_name` / `test_87`），source file:line 没有替代。 |
| 249 | `test_187...test_a_call_that_hands_the_removed_entry_name_in_is_named_with_its_file_and_line` | H4 删；`test_59` docstring 留一行。产品侧只剩旧入口名被按名拒绝（`test_188.TheRemovedEntryNameIsNotAnEntryTest.test_the_removed_entry_name_is_no_entry_any_more`）。 |
| 250 | `test_187...test_a_dialect_symbol_left_in_the_source_is_named_with_its_file_and_line` | H4 删；`test_59` docstring 留一行。源码符号表这一层今天没有判据；要重新立先有产品/器械自报的扫描结论。 |
| 251 | `test_187...test_an_exemption_that_covers_nothing_is_red` | H4 删；`test_59` docstring 留一行。原来判扫描器的空豁免；工具随模块退场，空豁免这一层没有产品面。 |

**分模块（删 / 换形）**

- `test_09_oracle`：删 0；删 `BASELINE_SHA256` 与 `chain-hang.dump_bones.jsonl` 的 pin，保留“这跑读到的 ours 就是 BASELINE 当前字节”。
- `test_11_cli_closure`：删 0；删 `CLOSURE_VMD_SHA256/BYTES`，改判脚本自报 sha/bytes 与盘上产物一致、task 入口真的落产物。
- `test_17_undo`：删 0；删 `PENDULUM_EDIT_DIGEST_AFTER_TICKET_17`，改判同一次 run 的 edit_before/edit_after 相等。
- `test_40_ik_graph_from_model`：删 0；删 `MIKU_GRAPH_BYTES/SHA256` 与 `constraints=10 links=47` 字面格，保留图与 PMX 声明逐条相等。
- `test_129_one_name_two_paths`：删 1（旧录制产物 sha/bytes/samples pin）；`test_a_second_run...` 改写为同一跑两次相同输入字节相等。
- `test_131_the_old_face_is_deleted`：整份删 8 例。
- `test_187_the_window_dialect_is_gone`：整份删 9 例。
- `test_141_the_counter_proofs_are_arithmetic`：删 4 例（四个旧面 helper 的单元用例），helper 也随 test_131 删掉；本模块只剩三条计时算术判据。
- `test_59_window_wiring`：删 3 例（旧 ticket 后缀、属性面板旧占位文案、帮助页旧 flag 缺席）；另删两处“旧文案/旧输入不在”的断言，保留 `--op` / 旧窗口 flag 的具名拒绝。
- `test_60_file_actions`：删 2 例（action ledger 只动 ticket 号、ticket 05 已做完）。
- `test_61_outliner_and_properties`：删 2 例（同上，action ledger 迁移与 export ticket）。
- `test_63_export_baked_vmd`：删 1 例（action ledger 迁移）；入口参数两向对账留下并改名去掉 removed_name 那一半。
- `test_73_vmd_physics_byte`：删 1 例（旧 warning code 不再出现）；第 63 字节与其它 warning 的反证留下。
- `test_84_api_json_exit`：删 1 例（旧 schema 号不在字节里）；本版 schema 与 ways 格两向对账留下。
- `test_84_skill_pointers`：本票原删 1 例（旧 session 段不再被 skill 指向）；合并 main 后整份文件已由票 04 删除，本票这 1 例随之作废。
- `test_92_window_follows_the_port`：删 1 例（旧 busy 拒绝句不在答案里）；队列真的等待与反证留下。
- `test_98_mcp_can_act`：删 0；用法动词那条只留 op/py 正控，去掉 session/shot 缺席断言。
- `test_125_the_readings_are_their_own_operators`：删 1 例（旧 face_note 单元格已空）。
- `test_188_the_probe_is_the_python_entry`：删 1 例（旧入口名不在 --help 清单）；具名拒绝留下。
- `test_28_gui_screenshot`：删 0；帮助第一段只留四个当前入口，删旧 flag 缺席的断言。
- `test_108` / `test_118`：本票只删了文档缺席断言（不改用例数）；合并 main 后票 04 已删整族文档用例，本票这两处改写作废，以 main 为准。
- `test_15_packaged_acceptance_extended`：删 0；help 只留 operator kind 正控，删旧 session kind 缺席。
- `test_97_mcp_skeleton`：删 0；state help 只留 kind 与 --api-json 的两向相等，删旧 session kind 缺席。
- `test_186` / `test_87` / `test_64`：帮助/拒绝只留 --script 正控，删旧 --op 缺席；旧输入仍按名拒绝。合并 main 后 `test_87` 的那条正控已被票 05 整条删除，本票在该条的改写作废；`test_186` / `test_64` 保留。
- `test_124_session_actions_are_operators`：只加 docstring，记 152 的 H4 去向。
- `window_ledger`：删 test_131 的冷启预算与理由行；顺手修 test_184 那条已经过时的“旧二进制另一臂”理由，改为同跑算术反证。

**名单、工具与预算**

- `run_all_collect.py` 三张登记字典没有点名 `test_131` / `test_187`，无需改；这两个模块也没有 `SELF-TEST-MODULE` / `FULL_TIER_ONLY` 自声明。
- `window_ledger.WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 的 test_131 两条已删；test_187 从未进表。
- 孤儿工具：`tools/check_window_dialect.py` 随 test_187 退场后没有读者；本票不删，点名留给票 16 清扫。

**保留的参照物与误咬**

- 真 MMD / MMDBridge 采集（`assets/oracle` 与 `test_13/14/19/48/58`、`test_c3_append_translate`）、mmd_tools 回放（`test_24`）、SDEF 锚点（`test_14`）、独立 Python 镜像（`test_24` 的 mmd_tools 字节、`test_55` 的同文件第二实现、`test_42` 的对照）都留着；没有因为“参照物不是标准”整族删。
- 留下的 64-hex pin 是上述输入/外部参照物；删的只是上一版产物字节。每一次“合法改动仍绿”的问法写在各模块 docstring。

**验收**

- 删前快档：`build/test-results/20261023T121019Z-fast-j4.txt`，`counts: cases=3244 ... => green`，`221 modules`。
- 删后快档：`build/test-results/20261023T122712Z-fast-j4.txt`，`counts: cases=3213 passed=3213 failed=0 errored=0 skipped=0 unknown=0 => green`；`[INFO] 3213 cases (tier=fast; 219 modules)`。
- 全量档：基线 `3684 / 239`，删后 `3648 / 237`（`mise run test --tier full --list` 实测：`[INFO] 3648 cases (tier=full; 237 modules)`）；全量档受影响模块窄跑 `build/test-results/20261023T123551Z-pattern-j4.txt`，`counts: cases=170 passed=170 failed=0 ... => green`。
- 自检档：基线 `451 / 29`，删后 `451 / 29`；`build/test-results/20261023T124214Z-self-test-j4.txt`，`counts: cases=451 passed=451 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 注入表（实施时逐条跑，故障从 `tests/_inject_*.py` 临时副本还原，副本删掉，不用 `git checkout --`）：

| 模块 | 副本里的坏法 | 红的原始要点（判什么 / 期望 / 实际） | 覆盖 |
| --- | --- | --- | --- |
| `test_11` | `sha256_file` 改成返回 64 个 0 | 脚本自报 sha：期望 `sha256=000…`，实际 `sha256=3af5b276…` | `ExampleScriptTest.test_script_runs_end_to_end_and_names_every_step`；同模块 task 入口/CLI-only 两条的 pin 也一并换形 |
| `test_129` | 第二次 run 的 `--end` 改成 19 | 同输入两次字节：`d7dcf2d2…` != `fb581b83…` | `TheHeadlessPathIsUnchangedTest.test_two_runs_with_the_same_input_write_the_same_bytes` |
| `test_40` | Miku 那跑改用 `NO_IK_MODEL` | 期望派生成功，实际 rc=1：`this model has no enabled IK at all` | `DeriveOperatorTest.test_full_character_model_derives_all_ten_chains` |
| `test_17` | 在 `timeline_dump` 后把 `edit_after_sha256` 改成 `not-the-same` | 期望 after == before，实际 `not-the-same` != `63cca757…` | `EditDigestCoverageTest.test_the_graph_slot_is_named_and_a_scrub_records_no_edit` |
| `test_09` | 把答案里 `inputs.ours.sha256` 改成 `not-the-baseline` | 期望真实 BASELINE 的 `c927da2f…`，实际 `not-the-baseline` | `H2CompareTest.test_real_dump_as_ours_fails_until_physics_lands` |
| `test_59` | 把旧 `--op` 拒绝的期望 rc 从 2 改成 0 | 期望 rc=0，实际 rc=2（`the retired --op input was not refused`） | `FailurePathsTest.test_the_retired_dialect_is_refused_by_name` |
| `test_64` | 期望拒绝里出现 `--nope` | 期望 `--nope`，实际 `requires --script` | `FailurePathTest.test_the_shot_without_a_script_is_refused_by_name` |
| `test_87` | 作废：main 票 05 已删该用例；本票在该条的旧输入缺席删除随 main 一起 | — | 合并后不再有这条判据 |
| `test_186` | 期望帮助里出现 `--nope <value>` | 期望 `--nope <value>`，实际 `--script <value>` | `TheEntryHelpFollowsTheInputTest.test_the_help_declares_the_one_input` |
| `test_188` | 旧入口名拒绝的期望 rc 从 2 改成 0 | 期望 rc=0，实际 rc=2（`no entry named 'window_probe'`） | `TheRemovedEntryNameIsNotAnEntryTest.test_the_removed_entry_name_is_no_entry_any_more` |
| `test_98` | 用法动词期望 `py` 改成 `nope` | 期望 `nope`，实际动词表 `['help','kill','list','op','py','request','status']` | `TheVerbsSpeakTheCommandLinesArgumentsTest.test_the_usage_text_lists_the_two_verbs` |
| `test_28` | 第一段帮助期望 `screenshot` 改成 `screenshot_nope` | 期望 `screenshot_nope`，实际列出 `screenshot` | `HelpPinsTest.test_the_first_stage_lists_the_entries` |
| `test_63` | export 账目期望 `account=1` 改成 0 | 期望 `'1'`，实际 `'0'` | `ContractTest.test_the_export_action_is_wired_and_logs_exactly_one_line` |
| `test_84_api_json_exit` | 期望 schema 改成 `mmdm.api/10` | 期望 `mmdm.api/11`，实际 `mmdm.api/10` | `TheWayCellsAndTheNewNumberArriveTogetherTest.test_the_shape_it_reports_is_the_new_number` |
| `test_92` | 把 frozen 队列计数的 0 改成好读数（`waited_ms=1`、`waited_polls=MIN_WIRE_TICKS_WHILE_QUEUED`） | 期望 `problems` 非空，实际 `[]`（`after freezing the wire counters the queueing criterion is still green`） | `TheBusyWindowDoesNotFreezeThePortTest.test_a_counter_that_only_moves_when_the_window_is_free_is_red` |
| `test_125` | 把 `assertTrue(wanted, …)` 改成 `assertTrue(False, …)` | 期望该 reading 有声明格，实际 `the reading state owns no declared cell` | `TheReadingsAnswerThroughTheOperatorFaceTest.test_each_reading_answers_with_exactly_its_own_family` |
| `test_108` | 作废：main 票 04 已删整族文档用例 | — | 合并后不再有这条判据 |
| `test_118` | 作废：main 票 04 已删整族文档用例 | — | 合并后不再有这条判据 |
| `test_97` | help 答复的 name 期望 `nope` | 期望 `nope`，实际 `bake` | `NoLiveWindowTest.test_list_and_help_work_without_a_live_window_and_send_not_a_single_request` |
| `test_60` | smoke 期望 `key widgets=14/14` | 期望 `14/14`，实际 `15/15` | `ContractTest.test_the_smoke_test_contract_is_untouched` |
| `test_61` | 期望 `mmdm_nope` | 期望 `mmdm_nope`，实际 `mmdm_outliner_tree` | `ContractTest.test_the_panel_widgets_live_inside_the_existing_ones` |
| `test_65` | 期望 view item command `toggle_nope` | 期望 `toggle_nope`，实际 `toggle_physics` | `TheSwitchIsVisibleTest.test_the_view_item_is_named_and_checkable` |
| `test_73` | 期望 warning code `vmd.nope` | 期望 `vmd.nope`，实际 `['vmd.bone_name_not_cp932', 'vmd.bone_tracks_not_in_model']` | `ThePerFileWarningIsGoneTest.test_the_other_vmd_warnings_still_fire` |
| `test_15` | help kind 期望 `nope` | 期望 `nope`，实际 `['operator']` | `TheAgentDrivesThatWindowThroughTheShimTest.test_the_index_answers_without_the_window` |
| `test_131` / `test_187` | 整份删，无留下事实 | — | 按 spec 不写 docstring；由本清单兜底 |
| `test_141_the_counter_proofs` | 只删 4 条旧面单元用例，未改剩下 3 条计时算术 | — | 剩下三臂自己的反证仍在（`test_a_half_recorded_as_zero_puts_that_money_back…` 等） |
| `test_124` / `test_141_the_command_line` | 只改 docstring / 注释里的去向，无判据改动 | — | 不新增事实 |
| `window_ledger` | 只删 test_131 预算/理由并修 test_184 过时理由 | — | 自检档 451 绿（`test_run_all_cold_start_budget` 覆盖） |
### 合并 main 的冲突逐文件解法定表

main 的 567f0313 带来票 04/05/06 的删除（之后 main 又到 c5bf468e，多出票 05 的 rework；第二次合并无冲突）；以下是 15 个冲突文件的解法。原则是两边的删除都留，不回贴任何一边已经删掉的判据。

| 文件 | main 那一侧改了什么 | 本票那一侧改了什么 | 留下的形状 | 作废 |
| --- | --- | --- | --- | --- |
| test_09_oracle.py | 票 05 删 1 条英文句子断言，并写“削过（票 05）”docstring | 删 synthetic BASELINE 的 sha pin，写“旧录制 pin”docstring | 两份 docstring 合成一段；BASELINE pin 仍删；main 删掉的句子断言不回贴 | 无 |
| test_11_cli_closure.py | 票 05 删 1 条英文句子断言 | 删 CLOSURE_VMD_SHA256/BYTES，改判同跑自报 sha/bytes | 两份 docstring 合成一段；旧 pin 仍删；main 的句子删除保留 | 无 |
| test_40_ik_graph_from_model.py | 票 05 删 1 条整条用例 | 删 MIKU_GRAPH_BYTES/SHA256 与字面计数 | 两份 docstring 合成一段；图对 PMX 的判据留；main 的整条删除保留 | 无 |
| test_129_one_name_two_paths.py | 票 05 删 test_the_exit_reports_this_row_in_exactly_one_block | 本票只删了该用例里的旧 session 缺席断言，仍保留用例 | 采用 main 的整条删除；本票在该用例里的改写不再存在 | 是（该用例的旧 session 缺席删除） |
| test_59_window_wiring.py | 票 05 删 5 条句子断言、1 条整条用例；冲突处保留 test_no_display_label_keeps_the_fossil_ticket_suffix | 本票删 3 条旧物已删用例，其中一条正是它 | 两份 docstring 合成一段；采用本票的删除（main 没有删它），main 的句子删除保留 | 无 |
| test_61_outliner_and_properties.py | 票 05 删 2 条句子断言；冲突处保留 test_the_export_ticket_has_its_own_judgement_now | 本票删 2 条 ticket 迁移用例，其中一条正是它 | 两份 docstring 合成一段；采用本票的删除，main 的句子删除保留 | 无 |
| test_64_window_input_parity.py | 票 05 删 3 条句子断言 | 删“拒绝里没有旧 --op”的缺席断言 | 两份 docstring 合成一段；两边删除都留；--script 正控留 | 无 |
| test_65_physics_in_the_window.py | 票 05 删 2 条句子断言 | 删“显示文本不带旧票后缀”的缺席断言 | 两份 docstring 合成一段；两边删除都留；view item 的 command 正控留 | 无 |
| test_73_vmd_physics_byte.py | 票 05 删 1 条句子断言、1 条整条用例 | 删旧 warning code 缺席用例 | 两份 docstring 合成一段；第 63 字节与其它 warning 反证留；两边删除都留 | 无 |
| test_84_api_json_exit.py | 票 04 删文档族三条判据，docstring 以“机读出口自己”为准 | 删旧 schema 号 mmdm.api/10 缺席用例 | 采用 main docstring；本票只保留非文档的旧 schema 删除；文档族以 main 为准 | 无 |
| test_87_gui_entries.py | 票 05 删 1 条句子断言、2 条整条用例，冲突处删 test_the_owning_internal_entry_documents_its_one_input | 本票在该用例里删旧 --op 缺席断言并保留用例 | 采用 main 的整条删除；本票在该用例里的改写不再存在；其它 --op 缺席删除保留 | 是（该用例的旧输入缺席删除） |
| test_15_packaged_acceptance_extended.py | 票 04 删文档族，docstring 以“包内验收的其余各面”为准 | 删 help 的旧 session kind 缺席断言 | 采用 main docstring；本票只保留非文档的 session kind 删除；文档族以 main 为准 | 无 |
| test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py | 票 04 整族删文档判据（冲突处两边方法都删） | 本票只把 module example 用例改成去掉已删 section 缺席断言 | 整个文件采用 main（git checkout --theirs）；本票的 reshape 不存在 | 是（module example reshape） |
| test_118_the_packaged_texts_say_which_copy.py | 票 04 整族删文档判据（冲突处两边方法都删） | 本票只把 preview example 用例改成去掉已删 script 缺席断言 | 整个文件采用 main（git checkout --theirs）；本票的 reshape 不存在 | 是（preview example reshape） |
| test_84_skill_pointers.py | 票 04 整份删 | 本票删 1 条旧 session 段缺席用例 | 整份保持删除（git rm）；本票那 1 例随文件一起消失 | 是（整文件删除覆盖） |

合并后的新读数（fast / full 窄跑 / self-test）见本节末尾；本票原来的 36 例删除计数是相对 13e5a7d8 的，不含 main 上票 04/05/06 的删除。

**合并后读数（都在 5993c03a 上，dirty=no；该提交只比 c9228e09 多票面）**

- 快档：`build/test-results/20261023T141318Z-fast-j4.txt`，header `head=5993c03a / dirty=no / verdict=green / collected=3048 cases (tier=fast; 217 modules)`，`counts: cases=3048 passed=3048 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 全量档窄跑（test_15 / 60 / 61 / 63 / 65）：`build/test-results/20261023T142839Z-pattern-j4.txt`，header `head=5993c03a / dirty=no / verdict=green / collected=163 cases (tier=pattern; 5 modules)`，`counts: cases=163 passed=163 failed=0 errored=0 skipped=0 unknown=0 => green`。
- 自检档：`build/test-results/20261023T142307Z-self-test-j4.txt`，header `head=5993c03a / dirty=no / verdict=green / collected=442 cases (tier=self-test; 29 modules)`，`counts: cases=442 passed=442 failed=0 errored=0 skipped=0 unknown=0 => green`。

合并把 main 上票 04/05/06 的删除也带进来，所以全树快档从本票原来的 3213 变成 3048，自检从 451 变成 442；本票自己的 36 例删除仍在，只是其中 test_84_skill_pointers 那 1 例随整文件删除一起消失。
