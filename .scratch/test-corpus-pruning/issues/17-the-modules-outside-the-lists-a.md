# 17: 清单外的模块，过一遍新哲学（A 组）

**What to build:** 第四刀只覆盖了票 07~15 点名的模块。这一票把**清单外**的那批模块（本组 24 个，合计约 310 条用例）按同一把尺子过一遍：误咬表四列、每行一条正控、答不出就删、产品级反证才留。

**Blocked by:** 07~15.

**Status:** ready-for-agent

- [ ] 每个模块给出「它拦哪 N 件真实会出错的事」清单，N 远小于今天的用例数
- [ ] 每条留下的用例有一行四列判词（用例 / 事实 / 一次合法的改动 X→Y 而它仍绿 / 留删）；答不出的已删
- [ ] 每个事实只留一条正控；内部写法的反证删掉，产品级反证可留一条
- [ ] 每条留下的正控有一次真实注入的红（票面写坏法位置与红输出要点）；做不到的逐条写明理由交票 16
- [ ] 削过的模块各留一行 docstring；整份删的不留（若整份删：清 window_ledger 冷启预算、三张登记字典、模块自声明与 import 它的地方）
- [ ] 快档整档绿（dirty=no），动过自检档模块的跑自检档；贴读数路径

本组模块：

- `tests/test_03_h2_window.py`
- `tests/test_107_nothing_replays_unless_someone_names_it.py`
- `tests/test_112_the_mode_is_a_session_cell.py`
- `tests/test_124_session_actions_are_operators.py`
- `tests/test_141_the_counter_proofs_are_arithmetic.py`
- `tests/test_147_the_capability_list_names_operators.py`
- `tests/test_157_the_pre_commit_hook_judges_the_comments.py`
- `tests/test_175_the_batch_shares_the_asset_geometry.py`
- `tests/test_18_interp_curve_attribution.py`
- `tests/test_23_report_flag_scope.py`
- `tests/test_27_invalid_params_exit_code.py`
- `tests/test_30_internal_ik.py`
- `tests/test_39_append_fixture_shape.py`
- `tests/test_40_ik_graph_from_model.py`
- `tests/test_40_ik_takeover_invoke.py`
- `tests/test_74_mmd_tools_replay.py`
- `tests/test_77_implicit_ground.py`
- `tests/test_77_probe_world_and_identity.py`
- `tests/test_89_session_source_group.py`
- `tests/test_92_control_port.py`
- `tests/test_run_all_parallel.py`
- `tests/test_run_all_result_file.py`
- `tests/test_run_all_subtree.py`
- `tests/test_tools_mise_build.py`

## Comments
