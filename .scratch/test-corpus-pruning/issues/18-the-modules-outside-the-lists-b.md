# 18: 清单外的模块，过一遍新哲学（B 组）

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

- `tests/test_117_the_real_time_criteria_and_their_anchors.py`
- `tests/test_11_cli_closure.py`
- `tests/test_121_the_digest_operator.py`
- `tests/test_125_the_readings_are_their_own_operators.py`
- `tests/test_132_typed_operator_parameters.py`
- `tests/test_141_the_fixture_the_judgment_assumes.py`
- `tests/test_150_the_view_state_names_are_operators.py`
- `tests/test_153_the_session_frame_and_its_device.py`
- `tests/test_154_the_display_switches_are_operators.py`
- `tests/test_158_the_source_read_audit.py`
- `tests/test_186_the_probe_takes_a_script.py`
- `tests/test_24_camera_interp_byte_order.py`
- `tests/test_29_tda_miku_full_character.py`
- `tests/test_35_inserted_curve_rule.py`
- `tests/test_62_viewport_timeline_binding.py`
- `tests/test_71_environment_boundary.py`
- `tests/test_77_rewind_and_the_layer.py`
- `tests/test_84_api_json_documents.py`
- `tests/test_92_kill_and_the_control_class.py`
- `tests/test_io_vmd_curve_semantics.py`
- `tests/test_run_all_cold_start_budget.py`
- `tests/test_run_all_foreign_binary.py`
- `tests/test_run_all_lock.py`
- `tests/test_run_all_tiers.py`

## Comments
