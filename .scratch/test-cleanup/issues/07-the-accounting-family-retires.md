# 07: 删除同义反复的记账判据族与手抄动作名单

**What to build:** 在 01-06 合入之后，删掉 `account_declaration_support.py` 的 `accounting_line_problems` / `declared_a_reading`（确认无其余读者），以及 `test_59_window_wiring.py` 的 `assert_one_accounting_line` 与 `ACCOUNT_LINE` 手抄表；把 `test_59/60/61/63/64/65/66` 里剩下的调用/import 全部摘掉。另删 `test_61/62/64/66` 里四份 `account_line_of_a_step` 拷贝与 `test_66` 的 `THE_LINE_LANDS_IN_THE_RECORD`（`audit-03-remaining.md` §4）。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc07`（branch `test-cleanup/07-accounting-family`）
**Files:** `tests/account_declaration_support.py`、`tests/test_59_window_wiring.py`、`tests/test_60_file_actions.py`、`tests/test_61_the_structure_view_and_properties.py`、`tests/test_63_export_baked_vmd.py`、`tests/test_64_window_input_parity.py`、`tests/test_65_physics_in_the_window.py`、`tests/test_66_viewport_navigation.py`；若 01-06 后仍有余留 import，再动 `tests/test_126...` / `tests/test_62...`。
**Depends on:** 02、03（它们先摘掉自己文件里的调用）

- 产品的 `session_executor.cpp:591 the_one_line_verdict` 用同一个 `a_reading` 判"读零行、做一行"；判据再判一遍是判自己。删 `accounting_line_problems` 与 `declared_a_reading`（确认没有别的读者）。
- `test_59` 的 `ACCOUNT_LINE` 是手抄的动作名单；产品没有"按动作分账"的读数。删表与 `assert_one_accounting_line`；如果某个用例只剩这一条判据，删用例并写清哪一面覆盖没了。
- 四份 `account_line_of_a_step` 是同一份声明的四份拷贝；删到只剩一处（或零处），不要留一份继续同义反复。
- 保留 `record_only_problems` 这类"按族分账"的契约；不要顺手删别的判据。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_59*|test_60*|test_61*|test_63*|test_64*|test_65*|test_66*|test_126*|test_62*' -j 4` 绿。
- [x] `grep -rn "accounting_line_problems\|assert_one_accounting_line\|ACCOUNT_LINE\|account_line_of_a_step\|THE_LINE_LANDS_IN_THE_RECORD" tests --include=*.py` 只剩票/docstring 里的历史说明，或为空。
- [x] 写清删掉的覆盖：读零行/做一行现在只由产品自己的拒绝判；按动作分账不再判。
- [x] 只改上述文件；没有新测试文件。
- [x] 提交到分支，回报 branch + sha + 原始读数。

## Readings

只改了票面 `Files` 的 8 个代码文件（`git diff --stat -- tests`：+16 / −232 行），外加本票；`src/`、其它 `tests/*`、`.scratch/` 的清单未动，没有新测试文件、没有新开关、没有删用例。02、03 合入后 `test_126` / `test_62` 里已无余留调用（grep 只剩 `test_126` docstring 里票 02 那句历史说明），所以这两个模块没动。

### 改了什么

- `tests/account_declaration_support.py`：删 `accounting_line_problems`、`declared_a_reading`，以及只为前者服务的 `the_command_of`。确认无其余读者：改前 grep 全仓（`tests/`、`tools/`、`mise-tasks/`）只有 `test_59/61/64/66` 这四个本票要动的模块 import 它们；改后这两个名字在代码里零命中，只剩本票几条 docstring 里的历史说明。留下 `the_operator_face`（`test_59` 的算子表、`test_91`、`test_211` 在读）与 `record_only_problems`（`test_126` 的按族契约）。模块 docstring 改成它今天真正管的两件事。
- `tests/test_59_window_wiring.py`：删 `ACCOUNT_LINE`（31 条动作 → 会话账行数 + 一句理由）、`assert_one_accounting_line`、`account_line_of`（只为合计 `[ACTION-COUNT] account_lines` 服务）与随之无读者的 `the_operator_of`；import 只剩 `the_operator_face`。触发那条用例保留"恰好一行"（会话账 + 前台记录 = 1）与 `[ACTION-COUNT]` 的 `actions`/`ops` 两条计数，删掉 `account == ACCOUNT_LINE[name]` 与"逐步合计 == `account_lines`"（同一次跑里产品自己累计的同一条计数器，同一份源）。用例名去掉 `_where_it_belongs`（那一半不再判）。`TheRowLandsOnTheOperator…` 那条删掉 `assert_one_accounting_line(account=0)` 的调用，退出码/状态/命令/state 那几格仍在。
- `tests/test_60_file_actions.py`：删 `assert_one_accounting_line` 的 import 与 7 处调用（每个文件入口"写了几行账、落在会话账还是前台记录"）。各用例的判据都还在（rc、`status`、`state` 那几格与 `model`/`bones`/`end`、对话框四格、与 `--project-load` 的逐格对账），没有一条只剩这条判决，因此没有用例被删。
- `tests/test_61_the_structure_view_and_properties.py`、`tests/test_64_window_input_parity.py`：删 `account_line_of_a_step` 拷贝、`accounting_line_problems` 调用与 import；`assert_op_invariant` / `assert_window_input_invariant` 的 `account_delta=` 参数没人用，一起删。保留"一次调用恰好一行账"的契约数。
- `tests/test_66_viewport_navigation.py`：删 `THE_LINE_LANDS_IN_THE_RECORD`、`account_line_of_a_step` 与 `assert_view_navigation_invariant` 里那三行（本模块没有"恰好一行"那条契约数，按票不补写新的）。
- `tests/test_63_export_baked_vmd.py`、`tests/test_65_physics_in_the_window.py`：这两个模块只 import 了 `assert_one_accounting_line`、从没调用过（改前就是），把名字从 import 里摘掉；其余一字未动。
- 五个模块（59/60/61/64/66）的 docstring 各加一行 tombstone：删了什么、什么条件下可以重新立。63/65 只动了 import，没有加。

### 删了什么覆盖，重新立的条件

1. 读一次零行账、做一次恰好一行，对着产品自己那条 `a_reading` 声明判（`accounting_line_problems` 与四份 `account_line_of_a_step`）。产品 `src/gui/session_executor.cpp:592 the_one_line_verdict` 拿同一份 `a_reading` 当场把违规调用判成"does not say it ran"，两侧同一份源，判据再判一遍是判自己，不会红。这一面覆盖没了：一次调用欠几行账不再由测试判。重新立的条件：产品把"这一次调用是读还是做"报成 `[STEP]` 上的具名格（而不是要测试去读 `--api-json` 的声明面），或产品不再结构保证这条。
2. 按动作分账（`ACCOUNT_LINE` 那张 31 条动作 → 会话账行数的手抄表）。产品没有"按动作分账"的读数：合法新增一个菜单项就 KeyError，合法把某个动作改成落前台记录就红。这一面覆盖没了：菜单动作落哪一侧不再判。重新立的条件：产品自报这一行落在哪一侧（例如 `[STEP]` 多一格），那时按那一格判，不再抄名单。
3. "这一行落在会话账还是前台记录"（`test_59/60/61/64/66` 里断言 `account_delta == wanted` 的那一半，包括 `test_60` 手写的 `account=1`/`account=0`）。产品判词只约束总行数（`own_lines == 1` 或 `own_lines == 0 && landed == 1`），不问落在哪一侧，所以这一面不是同义反复；但它今天靠手抄或按声明推，换一种同样正确的接线就红，按 §0.3 同族删。留下的：一次调用落且只落一行（`test_59` 触发那条、`test_61`/`test_64` 的不变量），以及 `test_126` 里按族的 `record_only_problems`（视图那一族不写会话账）。重新立的条件同上：产品自报这一行落在哪一侧。
4. `test_66` 的 `THE_LINE_LANDS_IN_THE_RECORD = ("move_camera",)`（相机手势落前台记录）。判的是"另一个合法的'做'也落前台记录就红"，同上一条；test_66 自此不再判会话账。
5. `test_59` 的"逐步合计 == `[ACTION-COUNT] account_lines`"。两侧是同一次跑里产品自己累计的同一条计数器，同一份源。

判不了那一面、也不补写新判据的那些，条件都写在上面：一条是"读/做"的声明面要进 `[STEP]`，一条是"这一行落在哪一侧"要由产品自报。

### 绿读数

`mise run build`（`[OK] build\mmdm.exe`）之后，同一份 exe `exe-sha256=782e14cdaa715d7b4e936b1ba354386c04a3e49cc7f4a692fd0e5c2fde5260cb`（`stale=no`，branch `test-cleanup/07-accounting-family`，树上一次提交 `1897b06d`，`dirty=yes`）连跑三趟：

| 读数 | 结论 |
|---|---|
| `build/test-results/20261026T140003Z-pattern-j4.txt` | `counts: cases=130 passed=130 failed=0 errored=0 skipped=0 unknown=0 => green` |
| `build/test-results/20261026T140111Z-pattern-j4.txt` | 同上，green |
| `build/test-results/20261026T140219Z-pattern-j4.txt` | 同上，green |

第一趟的 `[RUN]` 与各模块（窗口冷启读数与预算都没变）：

```
[RUN] tier=pattern jobs=4 elapsed=52.5s cases=130 pass=130 fail=0 error=0 skip=0 unknown=0
[MODULE] module=test_126_the_account_and_the_front_end_record cases=5 blocks=1 window_cold_starts=3 window_cold_start_budget=4
[MODULE] module=test_59_window_wiring cases=15 blocks=1 window_cold_starts=24 window_cold_start_budget=26
[MODULE] module=test_60_file_actions cases=14 blocks=1 window_cold_starts=13 window_cold_start_budget=20
[MODULE] module=test_60_sha256_single_implementation cases=5 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_61_recorded_bytes_eol cases=3 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_61_the_structure_view_and_properties cases=9 blocks=1 window_cold_starts=8 window_cold_start_budget=22
[MODULE] module=test_62_viewport_timeline_binding cases=14 blocks=1 window_cold_starts=15 window_cold_start_budget=25
[MODULE] module=test_63_export_baked_vmd cases=9 blocks=1 window_cold_starts=4 window_cold_start_budget=21
[MODULE] module=test_64_window_input_parity cases=14 blocks=1 window_cold_starts=10 window_cold_start_budget=18
[MODULE] module=test_65_physics_in_the_window cases=14 blocks=1 window_cold_starts=17 window_cold_start_budget=35
[MODULE] module=test_66_viewport_navigation cases=28 blocks=1 window_cold_starts=16 window_cold_start_budget=23
```

用例数 130 与改前一致：逐个模块数 `^    def test_`，工作树与 `HEAD` 相同（15/14/5/3/9/14/9/14/14/28/5）。没有删用例，删的都是断言与 helper。本票只删不立，因此没有新的反证要交；留下的"恰好一行"是改前就在的契约数，不动。

### 未决问题

- `tests/window_ledger.py:84` 给 `test_126` 那 4 次窗口预算写的理由里还有"the expected number of accounting lines is read off that declaration instead of a hand-copied verb list"。票 02 之后那个模块已经不再读声明面，这句理由过期了（预算 4 仍是上界，实测 `window_cold_starts=3`，不影响读数）。该文件不在本票 `Files` 里，没动，留给收尾票。
- `tests/account_declaration_support.py` 里 `capped()` 与 `the_two_faces_that_must_differ()` 在本仓没有读者（改前就没有，不在本票根因里），没顺手删。
- `test_61` / `test_66` 里 `help_versus_declaration_problems` 与 `A_PARAMETER_ROW`（帮助与声明两向对账，`audit-03-remaining.md` §4.2 第 2 条）是另一件根因，本票没动：本票射程是 accounting 一族。test_62 已经在票 03 里删掉自己那份。
