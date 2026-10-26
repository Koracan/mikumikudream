# 02: 账本只判那一格的行为，不数格、不扫账行文本

**What to build:** 按 `audit-03.md` §2.2 的第 4、6、8、10、12 条改 `tests/test_126_the_account_and_the_front_end_record.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc02`（branch `test-cleanup/02-account-ledger`）
**Files:** 只改 `tests/test_126_the_account_and_the_front_end_record.py`。`account_declaration_support.py`、`test_59`、其它 `tests/*` 一律不动。
**Depends on:** 无（helper 的删除归 07）

- `test_the_status_bar_can_be_read_for_the_most_recent_thing`：保留"三格在"和"格名在声明表里"；删掉与同一步 `state=` 的逐格值对账（状态行是 `state_text` 过滤后的同一份字符串）。
- 删 `test_that_cell_is_one_number_of_the_state_document`（"名字含 account 的格恰好一格"是清单数）。
- `slice_problems`：保留 `len(lines) == grew`；删 `front_label_problems` 与 `FRONT_LABELS` 扫账行文本。
- `host_face_column_problems`：删 `accounting_line_problems` 的调用与 import；保留 `record_only_problems`。
- 删 `test_the_three_reading_ops_write_not_one_accounting_line`（同义反复 + 谓词自检 + 措辞）。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_126*' -j 2` 绿。
- [x] 至少两条反证：账长 +1 的切片判据仍能红（doctored `grew`）；视图状态写进会话账仍能红（`record_only_problems`）。
- [x] 删掉的判据写清覆盖与重新立条件。
- [x] 只改上述文件；`accounting_line_problems` 本体留给 07。
- [x] 提交到分支，回报 branch + sha + 原始读数。

## Readings

只改了 `tests/test_126_the_account_and_the_front_end_record.py`；`account_declaration_support.py`、`test_59`、`src/` 与其它 `tests/*` 未动，没有新测试文件、没有新开关。`accounting_line_problems` 本体留给 07。

### 改了什么

- `test_the_status_bar_can_be_read_for_the_most_recent_thing`：删掉 `state = self.rows[acting]["state_fields"]` 与 `elif cells[name] != state.get(name)` 那一支；留下"三格在"与"格名在声明表里"。
- 删 `test_that_cell_is_one_number_of_the_state_document`，连同只为它服务的 `cls.document` 记账。
- `slice_problems`：保留 `len(lines) == grew`；删 `FRONT_LABELS` 与 `front_label_problems`；`command` 参数没人读，一起删。
- `host_face_column_problems`：删 `accounting_line_problems` 的调用与 import，只留 `record_only_problems`；`face=` 没人用，删。
- 删 `test_the_three_reading_ops_write_not_one_accounting_line`：同义反复的账行判据、谓词自检（doctored 一行造红）与 `"declared a reading"` 措辞检查一起走。它里面 `record_only_problems` 那一半（读数不写会话账）不是同义反复，并进留下的那一条用例，改名 `test_the_view_state_and_the_readings_stay_off_the_session_account`：两类族各判一次，`BOOKKEEPING_READING_OPS` 因此仍有读者。
- 顺手删掉本模块没有读者的东西：`read()`、`view_cell_problems()`、`operators_from_the_exit()`、`VIEW_STATE_ACTIONS` / `VIEW_STATE_BRANCHES` / `VIEW_STATE_INPUT` / `VIEW_STATE_METHODS`、`COUNT_ROW`，以及 `readings` / `rows` / `document` / `operators` 四处没人读的类属性与四个没用到的 import（`assert_one_accounting_line`、`declaration_reading_text`、`the_operator_face`、`the_two_faces_that_must_differ`）。

### 删了什么覆盖，重新立的条件

1. 状态行这三格的值与同一步 `state=` 的同名格对账。两侧是同一份字符串（状态行是 `session().state_text()` 过滤出来的那一句，`[STEP] state=` 也是它），产品换一种同样正确的写法仍一致，不会红。留下的那两件事是"这三格在状态行上"（本条）与"值随动作变化"（`test_210` 判 undo_depth / undo_cursor / candidate_poses 的 0→1）。重新立的条件：状态行与 `state=` 各由一条独立渲染路径产出（不再是同一份字符串）。
2. 状态文档里"名字含 account 的格恰好只有 `account_lines`"。这是清单数：产品合法多声明一格 `account_capacity` 就红。要判的那件事是 `account_lines` 这一格"做一次 +1、读一次不动、被拒不动"，它留在 `test_a_script_reads_that_one_count_cell_and_this_runs_own_line` 与另外两条用例里。重新立的条件：产品把账的容量或切分声明成多格、且这几格之间有可判的关系时，判关系，不判个数。
3. 账行正文里不出现 `app-session` / `console` / `python` / `script_entry` / `control_port`。这是散文片段判断：账行里合法出现一个叫 `python` 的路径或命令就红；而且"谁在问"产品自己有 `surface` 格。重新立的条件：账行带一个具名格说"谁在问"（例如 `surface=`），那时判那一格的值。
4. `accounting_line_problems` 一族（读一次零行账、做一次恰好一行，对着产品的 `a_reading` 判）。产品 `session_executor.cpp:591 the_one_line_verdict` 拿同一份 `a_reading` 当场拒绝违规，判据再判一遍是判自己，不会红；产品换一种同样正确的实现也仍旧绿。重新立的条件：产品不再结构保证这条，或者这族读数改成"按动作"而不是"按声明面"。这一族里"读数不写会话账"那一面（`record_only_problems`）不是同义反复，已保留在上面那条用例里。
5. 同一条用例里的谓词自检与 `"declared a reading"` 措辞：判的是本模块自己的判定函数坏没坏，以及产品某一句错误措辞。重新立的条件：产品把"这条算子被声明成读"写进具名格时，判那一格。

### 绿读数

`mise run build` 之后 `mise run test --no-build --pattern 'test_126*' -j 2`，隔离跑三趟：

| 读数 | 结论 |
|---|---|
| `build/test-results/20261026T134556Z-pattern-j2.txt` | `counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green` |
| `build/test-results/20261026T134654Z-pattern-j2.txt` | 同上，green |
| `build/test-results/20261026T134708Z-pattern-j2.txt` | 同上，green |

改后的 5 条用例（改前 7 条，删掉两条）：

```
TheAccountThroughTheControlPortTest.test_a_refusal_grows_the_account_by_zero_and_carries_no_line
TheAccountThroughTheControlPortTest.test_a_script_reads_that_one_count_cell_and_this_runs_own_line
TheAccountThroughTheControlPortTest.test_the_answer_carries_that_one_line_and_not_the_whole_account
TheHostFaceIsNamedAndStaysOffTheSessionAccountTest.test_the_view_state_and_the_readings_stay_off_the_session_account
TheTwoAccountsTest.test_the_status_bar_can_be_read_for_the_most_recent_thing
```

第三趟的原话（`20261026T134708Z-pattern-j2.txt`）：

```
[INFO] tier=pattern jobs=1 (asked for 2, there are only 1 blocks to hand out, in 1 modules) pattern=test_126*.py elapsed=5.6s perf=0
[MODULE] module=test_126_the_account_and_the_front_end_record cases=5 blocks=1 window_cold_starts=3 window_cold_start_budget=4
[T126-status] 5 cell(s) on the status line; the product's session-state declaration names 44
[T126] the host face: 33 row(s) in the declaration table, 60 operator(s) in this version, 23 cell(s) in the state document this run printed; this run's account/record lines=('2', '12')
[RESULT] passed 5, failed 0, errored 0, skipped 0, unknown 0
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

### 红读数

两个反证都做在捕获读数的副本上（脚本 `build/tc02-proof/proof.py`，`build/` 不入库）：先跑本模块自己的两段捕获（`run_probe` 的逐调用读数，加上控制口那一次 `set_frame` 的答案），落成 `build/tc02-proof/capture.json`；再复制成 `doctored.json` 改坏，拿留下的那两个判定函数问它。产品源码与盘上的捕获都没动。

1. 账长 +1 的切片判据仍能红（doctored `grew`：账从 3 长到 4 的那一跑改成"长到 5"，答案里仍是那一行）：

```
PROOF 1 green (the account grew by 1 and the answer carries one line): 0 problem(s) []
PROOF 3 red (the doctored account grew by 2, the answer still carries one line): 1 problem(s)
    the answer carries 1 line(s) while the session account grew by 2: the cell is not this run's slice of the account
```

判什么：答案的 `log` 长度 == 这一步会话账的增长；期望：1 == 2；实际：答案只带 1 行。

2. 视图状态写进会话账仍能红（`record_only_problems`：把 `move_camera orbit` 那一行的 `account_delta` 从 0 改成 1）：

```
PROOF 2 green (the six view-state calls leave the session account at 0): 0 problem(s) []
PROOF 4 red (one view-state call wrote one line into the SESSION ACCOUNT): 1 problem(s)
    move_camera dx=40 dy=-20 gesture=orbit: this call is view state and it wrote 1 line(s) to the SESSION ACCOUNT (the session account is what the session records about itself; this family does not act on the session, so its line belongs to the FRONT-END RECORD and the SESSION ACCOUNT stays at 0): [STEP] window op 2 move_camera ... account_delta=0 account_lines=2 record_delta=1 record_lines=1 upload=...
```

判什么：这一族只该动前台记录，会话账 0 行；期望：0；实际：1 行；红里点名那一条调用与它的 `[STEP]` 原文。

### 还原

`PROOF` 跑完删掉 `doctored.json`；`capture.json` 的 sha256 前后一致（`dc1fe5c7babffead2a1ed11acbccd9ef98511aca40f2b48473b42183eaa79775`）。`git status` 只有 `tests/test_126_the_account_and_the_front_end_record.py` 一处改动。

### 未决问题

- `tests/window_ledger.py:84` 那一行仍写着"the expected number of accounting lines is read off that declaration instead of a hand-copied verb list"。本模块已经不读那份声明了：删掉的 `the_operator_face()` 连带少了一次 `--api-json`，改后读数 `window_cold_starts=3`，预算 4 仍够。这一行按票面不在本票射程内（只许改 `test_126`），留给 07 或收尾票一起改。
- 本票只做隔离三趟，没有跑快档：改动只落在一个模块上，没有别的模块 import 它。
