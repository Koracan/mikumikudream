# 20: 清单外的模块，过一遍新哲学（D 组）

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

- `tests/test_03_inspect.py`
- `tests/test_04_crt_app_local.py`
- `tests/test_05_profile.py`
- `tests/test_109_the_cost_stops_growing_with_the_project_size.py`
- `tests/test_111_one_world_machinery_two_policies.py`
- `tests/test_119_nothing_replays_unless_named_in_real_time.py`
- `tests/test_134_the_port_declares_what_this_host_serves.py`
- `tests/test_143_the_operator_api_is_a_leaf.py`
- `tests/test_144_the_cursor_parks_on_the_old_frame_or_the_named_one.py`
- `tests/test_151_the_render_core_is_the_only_way_to_draw.py`
- `tests/test_160_the_viewport_takes_the_pointer_and_the_gizmo_keys.py`
- `tests/test_161_the_menu_turns_the_display_switches.py`
- `tests/test_27_collect_semantics.py`
- `tests/test_33_write_back.py`
- `tests/test_72_joint_limit_guard.py`
- `tests/test_73_mode2_angular_guard.py`
- `tests/test_77_audit_text.py`
- `tests/test_no_machine_local_paths_in_tests.py`
- `tests/test_run_all_blocks.py`
- `tests/test_run_all_perf.py`
- `tests/test_run_all_stall.py`
- `tests/test_sha256_guard_runs_in_self_test.py`
- `tests/test_tools_mise_clean.py`
- `tests/test_tools_mise_test.py`

## Comments
