# 20: 收掉这一族留下的死代码

**What to build:** 删掉这一波确认无读者的死代码：`tests/account_declaration_support.py` 的 `capped()` / `the_two_faces_that_must_differ()`；`tests/test_62_viewport_timeline_binding.py` 的 `actions` 家族、`hashlib` / `FIXTURE_BONES`（确认无读者）。`BATCH_NUMBERS` 仍被 test_177/178 用，留。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc20`（branch `test-cleanup/20-dead-code`）
**Files:** `tests/account_declaration_support.py`、`tests/test_62_viewport_timeline_binding.py`。其它文件禁止改。
**Depends on:** 无

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_62*|test_126*|test_177*|test_178*|test_181*' -j 2` 绿。
- [ ] `grep` 证明被删名字在 tests 里零读者（docstring 历史除外）。
- [ ] 只改上述文件；提交并回报 branch + sha。
