# 15c: 散文 needle 第三批（§5.2）

**What to build:** 按 `audit-03-remaining.md` §5.2，只改下列模块里点到的 needle：默认删；needle 里带具体值的改判那个值。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc15c`（branch `test-cleanup/15c-needles`）
**Files:** `tests/test_37_refuse_ik_solved_keys.py`、`tests/test_40_ik_grab_gui.py`、`tests/test_40_ik_graph_from_model.py`、`tests/test_48_ingest_witnesses.py`、`tests/test_60_file_actions.py`、`tests/test_63_export_baked_vmd.py`、`tests/test_68_export_progress.py`、`tests/test_75_preroll.py`、`tests/test_80_asset_policy.py`、`tests/test_84_api_json_documents.py`、`tests/test_84b_packaged_api_doc.py`、`tests/test_97_mcp_skeleton.py`、`tests/test_99_mcp_kill.py`、`tests/test_flag_scope_sinks_into_operators.py`。其它文件禁止改。
**Depends on:** 无

- 只做 §5.2 表里这些模块的 `删` / `改`；`test_40_ik_grab_gui` 的 `"0 taken over frame(s)"` 改成读 `taken_over` 计数；`test_84` 的 `"2 TAB separated fields"` 改判两个字段名。
- 不删 rc / status / 具名格 / 注入标记。

**Acceptance:**
- [ ] `mise run build` 后按文件 pattern 跑绿（-j 2；可分两趟）。
- [ ] 至少一条改写反证（taken_over 计数或字段名）。
- [ ] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
