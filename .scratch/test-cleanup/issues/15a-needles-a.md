# 15a: 散文 needle 第一批（§5.2）

**What to build:** 按 `audit-03-remaining.md` §5.2，只改下列模块里点到的 needle：默认删；needle 里带具体值的改判那个值。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc15a`（branch `test-cleanup/15a-needles`）
**Files:** `tests/test_04c_camera.py`、`tests/test_05_instance_transform.py`、`tests/test_08_h2.py`、`tests/test_08b_fk_to_ik_snapshot.py`、`tests/test_107_nothing_replays_unless_someone_names_it.py`、`tests/test_11_cli_closure.py`、`tests/test_11_rest_vs_pose.py`、`tests/test_130_quit_with_save_prompt.py`、`tests/test_133_the_first_windowless_host.py`、`tests/test_141_a_run_keeps_no_window.py`、`tests/test_141_the_flag_matrix_of_the_plain_commands.py`、`tests/test_15_timeline.py`、`tests/test_16_selection.py`、`tests/test_178_the_camera_move_does_not_skin.py`、`tests/test_17_undo.py`。其它文件禁止改。
**Depends on:** 无

- 只做 §5.2 表里这些模块的 `删` / `改`；§5.2 里这些模块的 `留`（`test_c3_append_translate` 的值）不在本票。
- 删的是措辞 / 判据自己的话；改写的是带值的 needle（如 `"0 camera keyframes"`、`"[driver] operator=... ok=True"`、`"[FAIL] question ..."`、`"skin count"/"batch digest"`）——改成读具名格或值。
- 不删 rc / status / 具名格 / 注入标记。

**Acceptance:**
- [ ] `mise run build` 后按文件 pattern 跑绿（-j 2；可分两趟）。
- [ ] 至少两条改写反证（计数 / 两格名）；删的行在票里逐条列出。
- [ ] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
