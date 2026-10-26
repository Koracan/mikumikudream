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
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_126*' -j 2` 绿。
- [ ] 至少两条反证：账长 +1 的切片判据仍能红（doctored `grew`）；视图状态写进会话账仍能红（`record_only_problems`）。
- [ ] 删掉的判据写清覆盖与重新立条件。
- [ ] 只改上述文件；`accounting_line_problems` 本体留给 07。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
