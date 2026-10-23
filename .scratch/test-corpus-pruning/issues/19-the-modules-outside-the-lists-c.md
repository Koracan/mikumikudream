# 19: 清单外的模块，过一遍新哲学（C 组）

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

- `tests/test_01_cli.py`
- `tests/test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.py`
- `tests/test_118_the_packaged_texts_say_which_copy.py`
- `tests/test_127_the_answer_says_it_refused.py`
- `tests/test_12_key_order.py`
- `tests/test_146_the_window_paths_are_whitelisted.py`
- `tests/test_159_the_source_tree_is_formatted.py`
- `tests/test_171_the_ambient_and_the_substitute_ramp.py`
- `tests/test_172_the_bone_report_is_built_when_asked.py`
- `tests/test_179_the_one_beat_occupancy_bench_item.py`
- `tests/test_188_the_probe_is_the_python_entry.py`
- `tests/test_36_session_honesty.py`
- `tests/test_48_ingest_witnesses.py`
- `tests/test_55_fixture_shape.py`
- `tests/test_77_step_inputs_one_source.py`
- `tests/test_84b_packaged_api_doc.py`
- `tests/test_readings_report.py`
- `tests/test_readings_report_writers.py`
- `tests/test_run_all_bench_machine_face.py`
- `tests/test_run_all_not_judged.py`
- `tests/test_run_all_prestage.py`
- `tests/test_run_all_result_file_header.py`
- `tests/test_run_all_stale_guard.py`
- `tests/test_scratch_files_have_one_root.py`

## Comments
