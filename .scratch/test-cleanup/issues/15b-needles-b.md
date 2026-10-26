# 15b: 散文 needle 第二批（§5.2）

**What to build:** 按 `audit-03-remaining.md` §5.2，只改下列模块里点到的 needle：默认删；needle 里带具体值的改判那个值。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc15b`（branch `test-cleanup/15b-needles`）
**Files:** `tests/test_186_the_probe_takes_a_script.py`、`tests/test_18_keyframing_loop.py`、`tests/test_190_the_row_model_reads_the_disk.py`、`tests/test_191_the_structure_view_selects_only.py`、`tests/test_19_vertex_oracle_samples.py`、`tests/test_28_clean_ik_truth_ingest.py`、`tests/test_20_project_file.py`、`tests/test_232_a_spec_writes_the_first_sample.py`、`tests/test_235_the_channel_discipline_moves_to_authoring_time.py`、`tests/test_27_invalid_params_exit_code.py`、`tests/test_13_gui_shell.py`、`tests/test_28_gui_screenshot.py`、`tests/test_29_tda_miku_full_character.py`、`tests/test_42_ik_chain_matches_real_mmd.py`、`tests/test_43_near_reach_motion.py`。其它文件禁止改。
**Depends on:** 无

- 只做 §5.2 表里这些模块的 `删` / `改`；`test_29` / `test_42` / `test_43` 的见证判词删，rc/具名格留；`test_235` 的 `"3 spec(s) read from"` 改判 spec 计数。
- 不删 rc / status / 具名格 / 注入标记。

**Acceptance:**
- [ ] `mise run build` 后按文件 pattern 跑绿（-j 2；可分两趟）。
- [ ] 至少一条改写反证（spec 计数或具名格）。
- [ ] 只改上述文件；`## Readings` 写清删掉的覆盖与读数；提交并回报 branch + sha。
