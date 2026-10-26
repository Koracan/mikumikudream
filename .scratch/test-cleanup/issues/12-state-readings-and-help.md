# 12: 状态表、读数、帮助：删两向对账与清单数

**What to build:** 按 `audit-03-remaining.md` §2 与 §3 的候选改下列模块；留的不要动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc12`（branch `test-cleanup/12-readings`）
**Files:** `tests/test_123_session_state_shape.py`、`tests/test_125_the_readings_are_their_own_operators.py`、`tests/test_122_operator_answer_carries_data.py`、`tests/test_88_viewport_entries.py`、`tests/test_83_operator_declarations.py`、`tests/test_67_help_is_visible.py`、`tests/test_87_gui_entries.py`、`tests/test_141_the_command_line_declares_its_answers.py`。其它 `tests/*`、`src/` 禁止改。
**Depends on:** 无

- §2.1 test_123：删格序（missing/extra 留）与谓词自检；§2.2 test_125：删"恰好五个"、timing 配对自检、state 家族同义反复，改手抄 `per_reading` 为从声明表取族；§2.3 test_122：`stdout.count('"data"')` 改成解析 JSON。
- §3.1 test_83：删 `"refusing"`、把 `"60/60 检查通过"` 改成数 `decl` 行、拒绝消息只点名缺的参数；§3.2 test_67：删判据自己的 `"not the same copy"`；§3.3 test_87：删短读数报告措辞、布局前提改成声明表参数数；§3.4 test_88：`assertEqual(sorted(...), ["backend"])` 改成 `assertIn("backend", ...)`；§3.5 test_141：删 `"does not render the parameter"`。
- 每处删/改都按票面"拦的真事"保留 rc、具名格、值；删的覆盖写进票的 Readings。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_123*|test_125*|test_122*|test_88*|test_83*|test_67*|test_87*|test_141_the_command_line*' -j 2` 绿。
- [ ] 至少两条改写反证：加第六个读数仍绿；`data` 换成嵌套对象仍绿。
- [ ] 只改上述文件；没有新测试文件；`## Readings` 写清删掉的覆盖与绿色读数。
- [ ] 提交到分支，回报 branch + sha。
