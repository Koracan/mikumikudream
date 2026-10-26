# 03: 视口/时间视图的读法容忍新增格，删掉散文与同义反复

**What to build:** 按 `audit-03.md` §2.3 的第 1、2、3、4、12、16、18、19、21、22、24 条改 `tests/test_62_viewport_timeline_binding.py`。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc03`（branch `test-cleanup/03-viewport-parser`）
**Files:** 只改 `tests/test_62_viewport_timeline_binding.py`。`account_declaration_support.py`、`gui_entries_support.py`、其它 `tests/*` 一律不动。
**Depends on:** 无（helper 的删除归 07）

- `STEP` / `VIEWPORT` / `TIME_VIEW` 与 `_line_map`：改成按具名 `key=value` 取已知格、忽略未知格；产品合法加一格不再让整个模块红。`message` / `state` 这种带空格的尾巴仍按原来的边界取。
- 删 `help_versus_declaration_problems` 与 `test_the_help_reports_exactly_the_parameters_the_entry_declares`（帮助渲染与器械读同一份 `entry.params`）。
- 删 `account_line_of_a_step` 与 `accounting_line_problems` 的调用/import；保留 `assert_viewport_and_timeline_invariant` 的其它契约。
- 删 `words=` 参数与 `step["message"]` 的散文断言（播放、越界帧、离屏账、真窗口）。
- 删真窗口的 `"really uploaded"` 切句、`assertNotRegex(..., HEX64)`、整行 `[OK] gui viewport: ...`；改成解析 `backend` 这一格的值。
- `BATCH_IDENTITY`：改成解析具名域、容忍新增；要判的身份值与计数不变。
- `assertIn("bones=206", state)` 改成解析 `state_fields["bones"] == "206"`。

**Acceptance:**
- [ ] `mise run build` 后 `mise run test --no-build --pattern 'test_62*' -j 2` 绿。
- [ ] 三条反证：给一份 `[VIEWPORT]` 读数加 `culled=0` → 解析仍绿；缺 `session_frame` → 红；`backend=Vulkan` → 红。
- [ ] 删掉的散文面写清：哪一面覆盖没了、重新立的条件。
- [ ] 只改上述文件；没有新测试文件。
- [ ] 提交到分支，回报 branch + sha + 原始读数。
