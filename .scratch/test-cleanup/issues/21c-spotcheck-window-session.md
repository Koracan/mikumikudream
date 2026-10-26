# 21c: 抽读出来的窗口 / 会话 / 控制口（D/E）

**What to build:** 按 `.scratch/test-cleanup/audit-03-spotcheck.md` §5、§6 的候选改下列模块；§7 抽读后留的不动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc21c`（branch `test-cleanup/21c-spotcheck-c`）
**Files:** `tests/test_113_the_viewport_entries_take_the_preview.py`、`tests/test_153_the_session_frame_and_its_device.py`、`tests/test_195_the_keymap_and_the_window_key.py`、`tests/test_102_command_phases.py`、`tests/test_124_session_actions_are_operators.py`、`tests/test_127_the_answer_says_it_refused.py`、`tests/test_134_the_port_declares_what_this_host_serves.py`、`tests/test_92_limits_and_preferences.py`、`tests/test_98_mcp_can_act.py`。其它文件禁止改。
**Depends on:** 无

- 删判据自身的报告措辞（test_113 / test_127 / test_92）与 `"renderer"` / `"refusing:"` 这类散文；留值 / 标记 / 退出码。
- 把"有且仅有 / 有序"改成 `assertIn`：test_113 的起点集合、test_102 的 extra 与 PHASE_NAMES、test_134 的 SHARED_OPS 与 INTERFACE_BLOCKS；test_124 的 `"<name>:"` 前缀改成读 `refusal_operator` 格。
- test_195 的同义反复删；test_92 的 `field + "=" in raw` 改成解析 `[PORT]` 行再判键在。
- 留 rc / status / 具名格 / 独立两面。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_113*|test_153*|test_195*|test_102*|test_124*|test_127*|test_134*|test_92_limits*|test_98*' -j 2` 绿。
- [ ] 至少两条改写反证（加一条相位 / 一条请求仍绿；删掉名字红）。
- [ ] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
