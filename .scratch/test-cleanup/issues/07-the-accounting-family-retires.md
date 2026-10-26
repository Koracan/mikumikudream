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
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_59*|test_60*|test_61*|test_63*|test_64*|test_65*|test_66*|test_126*|test_62*' -j 4` 绿。
- [ ] `grep -rn "accounting_line_problems\|assert_one_accounting_line\|ACCOUNT_LINE\|account_line_of_a_step\|THE_LINE_LANDS_IN_THE_RECORD" tests --include=*.py` 只剩票/docstring 里的历史说明，或为空。
- [ ] 写清删掉的覆盖：读零行/做一行现在只由产品自己的拒绝判；按动作分账不再判。
- [ ] 只改上述文件；没有新测试文件。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
