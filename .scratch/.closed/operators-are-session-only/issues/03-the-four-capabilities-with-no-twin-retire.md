# 03: 没有孪生的四项能力退场（Alembic 导出、模型内容清单、manifest 校验、节拍算术读数）

**What to build:** 四件只在命令行成立、会话侧没有对应物的事不再作为产品功能提供：把网格写成 Alembic、把模型内容列成清单、读/校验/比对 manifest、算出节拍时钟的日程读数。它们各自的判据与下游工具一起退场，Alembic 与 Imath 的 vendored 树连同它们的字节钉也从依赖里退场。

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] 机读出口里没有这四个名字，也没有它们的自检同伴（写网格自检那条）
- [x] 依赖表里不再有 Alembic 与 Imath；第三方校验脚本里对应的两条参考源与字节钉一并删除
- [x] 围着 manifest 校验写的那份端到端工具整份删除；两个拿模型内容清单取骨名的基准脚本改到不取骨名也能跑
- [x] 库里留着的 manifest 读写仍被导出使用（退场的是入口，不是数据格式）
- [x] 判据：涉及这四项的文件按 spec 的粒度整份删；没有为它们留下外壳

## Comments

三条提交（外加认领与这一条）：

- `export: the alembic export retires with its vendored trees`（`5f1ceff8`）：`src/export/` 整目录（含它自己的 CMakeLists）、`third_party/alembic`、`third_party/imath`、`tools/verify_alembic_vendor.py`、`mise-tasks/blender_abc_check.py`、`tests/blender/abc_check.py` 整份删除；依赖表与字节钉在 `tools/vendor_refs.py`、`mise-tasks/fetch_vendor_refs.py`（三步 → 两步，退出码 0/1/5/2/3）、`tests/test_02_vendor_verify.py`、`tests/test_tools_mise_clean.py`、`licenses/.gitattributes`、`cmake/mmdm_common.cmake`、`THIRD_PARTY_NOTICES`（两节整删、其后各节重编号）、`docs/adr/0005-mit-and-binary-release.md`、`docs/build/compiler-cache.md`、`mise-tasks/clean.py`、`docs/build/vendor-refs.md`。`docs/build/vendor-refs.md` 没动机制正文：pin 只写在校验脚本里那一段、`<vendor 根>` 的解析顺序、上游 HEAD 漂了不算 pin 不符，三处逐字未改；少的是 alembic/imath 那两条参考源行，加上同一句里数脚本个数的两处（三个→两个、rc 2/3/4→2/3）与取回清单里的一行。
- `export: no user facing line names the retired export`（`7dd12a34`）：`physics_selftest` 的 `--profile` 那三句把 `export_abc` 当成"要真 profile 就去用它"的去处之一，退场后那句话会指向不存在的入口，删掉那一个名字（其余三个去处留给票 01/04 自己收）。
- `operators: the model listing, the manifest tools and the beat readings retire`（`8ee9ba35`）：`src/io/inspect_operator.cpp`、`src/io/operator_list.*`、`src/report/{compose,h1,h2,paths,report_operator,operator_list}.*`、`src/session/beat_schedule_operator.cpp`、`tools/verify_manifest_e2e.py` 整份删除；`src/core/flag_scope.*` 里 report 那一条旗标作用域（枚举、表、find_flag、mode_invocation、modes_text、is_mode_selector）跟着没了；`src/report/CMakeLists.txt` 只剩 manifest / digest / json_reader 与 `mmdm_register_module(report)`。库里的 manifest 读写仍在被用（`src/bake/bake_operator.cpp`、`src/render/frame_image.cpp`、会话的时间线文件），退场的只是入口。
- `benchmarks: the key-count items take the bone count from the session`（`861ff09d`）：两个基准脚本不再取骨名——骨数从会话自己的 `state` 读数来，轨道用合成的 `bone.NNNN`；尺子仍是"每根骨一条轨"，实测 206 轨，键数 15038 / 30076 / 60152 与原来逐字相同。`tests/test_109` 是它们的孪生判据，同一条路改。

机读读数（`build/mmdm.exe --api-json`，schema `mmdm.api/20`）：退场前 76 条算子，退场后 71 条；`export_abc`、`abc_selftest`、`inspect`、`report`、`beat_schedule` 五条都不在。票面写的 84 与实测不符（那是按 spec 估的条数），以实测为准；schema 号、`ways` / `writes edit data` / `a reading` 三格、CLI 上的 bake 都没动。

判据按 spec 的粒度整份删，没有为它们留外壳。删掉的 38 份文件、各自判的主题、杀死它的退场名字、以及为什么「十来行改写」不成立：

| 文件 | 它判的主题 | 杀死它的退场名字/路径 | 为什么「十来行改写」不成立 |
|---|---|---|---|
| `test_03_h2_window.py` | H2 报告写出的窗口读数 | report --artifacts/--h2-mode | 整份都在读那份报告产物，没有第二条读数给得出同一格子 |
| `test_03_inspect.py` | 模型内容清单本身（骨/顶点/材质的身份） | inspect --format json | 清单退场后这些身份没有出口 |
| `test_03_motion.py` | 动作的轨数与键数 | inspect 的 motion 段 | 轨/键数是清单的格子，会话侧只在 row_model 里给有键的帧，不给轨表 |
| `test_04_eval.py` | 求值缝的世界矩阵与警告码 | inspect（骨名）与 report（警告码文本） | 两条来源一起退场；文件里还有 8 个世界矩阵比对 helper 被别的模块 import |
| `test_05_instance_transform.py` | 实例变换与刚体 | inspect（刚体表、静止姿势） | 刚体表只在清单里；state 不给刚体 |
| `test_06_bake.py` | bake 产物与物理账 | inspect（骨名）+ report --verify | bake 入口在票 01 退场，而它又是 8 个世界矩阵/动作解析 helper 的唯一实现（test_45 也 import 它） |
| `test_08_e2e.py` | 端到端（写 abc + 报告比对） | export_abc + report --compose | 两个载体都已退场 |
| `test_08_h1.py` | H1 报告 | report | 整份围着 H1 的产物 |
| `test_08_h2.py` | H2 报告 | report | 整份围着 H2 的产物 |
| `test_08_manifest.py` | manifest 的读/校验/比对 | report --verify/--compose | 被校验的入口退场；库里的 manifest 读写仍被 bake/render 用，但那是数据格式不是判据 |
| `test_141_the_fixture_the_judgment_assumes.py` | 判据假定的那份样机清单 | 从 test_19 取的 inspect 文本 | 它判的就是清单文本的形状 |
| `test_17_undo.py` | 撤销（名字/父/静止位置） | inspect 文本 | 父与静止位置只在清单里；row_model 只给 identity/kind/level/有键的帧 |
| `test_193_the_ik_graph_comes_from_the_model.py` | IK 图来自模型 | inspect 的 IK 段 | IK 链的 target/links 只在清单里 |
| `test_19_ik_grab_key_space.py` | IK 抓取与键空间 | inspect 文本（骨骼行） | 整份靠清单文本；它的 3 个 helper 还被 38/141 用 |
| `test_236_a_model_whose_arms_carry_no_ik.py` | 没有 IK 的臂 | inspect + 严格清单解析器 | 判的是清单里 IK 段的有无 |
| `test_23_report_flag_scope.py` | report 的旗标作用域 | report 的 --h1-mode/--artifacts | 算子退场，作用域一起没了 |
| `test_240_two_bone_ik_with_a_pole.py` | 两骨 IK 与极向量 | inspect（静止位置） | 静止位置只在清单里 |
| `test_242_generate_controllers_from_names_and_hierarchy.py` | 按名字与层级生成控制器 | inspect（父/静止/IK） | 三样都只在清单里 |
| `test_246_the_menu_row_builds_controllers.py` | 菜单行生成控制器 | inspect（骨表） | 骨表的父子与种类只在清单里 |
| `test_263_the_time_view_stops_rebuilding_its_cells_every_beat.py` | 时间视图的格子不每拍重建 | inspect（骨名） | 它要的那几根骨的名字只在清单里 |
| `test_266_the_counts_take_over_from_the_stopwatch.py` | 计数取代秒表 | inspect（骨名） | 同上 |
| `test_29_tda_miku_full_character.py` | 真 Miku 的全身结构 | inspect 文本（身份行） | 身份行是清单的脸；dump_bones 在票 04 也退场 |
| `test_33_write_back.py` | 写回 | inspect 读骨表 | 骨表只在清单里 |
| `test_348_the_switch_still_decides.py` | 开关仍作数 | inspect（根骨名） | 根骨名与层级只在清单里 |
| `test_353_the_internal_ik_caches_its_hierarchy.py` | 内部 IK 缓存层级 | inspect 文本（index/name/parent）+ IK 图文本 | 两种文本都退场 |
| `test_354_the_frozen_hierarchy_goes_red.py` | 冻结层级转红 | import test_353 | 它假定的那份层级来源随 test_353 一起没了 |
| `test_363_the_report_is_built_when_asked.py` | 报告按需构建 | report | 整份围着报告 |
| `test_364_the_eager_report_goes_red.py` | 主动报告转红 | import test_363 | 随 test_363 |
| `test_37_refuse_ik_solved_keys.py` | 拒绝 IK 解过的键 | inspect 文本（append_parent） | append 关系只在清单里 |
| `test_38_append_translation_key_space.py` | append 平移的键空间 | import test_19 + inspect 文本 | 随 test_19 |
| `test_40_ik_graph_from_model.py` | 从模型取 IK 图 | inspect + ik_graph_from_model | IK 链只在清单里 |
| `test_41_fold_agrees_with_the_session.py` | fold 与会话一致 | inspect 文本 + fk_to_ik | 要的那份骨表文本退场 |
| `test_45_append_source_written_back.py` | 写回来源 | import test_06_bake | 它只借 test_06_bake 的 8 个 helper，那些 helper 随清单一起没了 |
| `test_73_vmd_physics_byte.py` | VMD 物理字节 | inspect 的警告码 + bake | 警告码文本由清单给，bake 在票 01 退场 |
| `test_07_abc.py` | 写网格自检 | abc_selftest | 自检同伴随导出一起退场 |
| `test_07_export_abc.py` | Alembic 导出 | export_abc | 导出退场 |
| `test_141_the_flag_matrix_of_the_plain_commands.py` | 朴素命令的旗标矩阵 | export_abc（矩阵里那一格） | 矩阵点名 export_abc，其余几格在票 01/04 也退场 |
| `test_77_step_inputs_one_source.py` | 步进输入只有一个来源 | export_abc + timeline_dump | 两个载体都已退场 |

改写（改的都是已有的会话读数或测试侧已有的字节解析器，没有为省判据新开读数端口、也没有加产品开关）：

- `tests/test_311/312/313`：骨名不再由 `inspect` 读，改由样机自己的 `.pmx` 字节（`tests/fixture_bytes.py` 是测试侧唯一的样机解析器）。`test_312` 要的"哪根骨"因此仍是产品写进文件的那份真名字（`頭`），不是本模块写的字面量。
- `tests/test_330`、`tests/test_332`：`the_asset()` 从 `row_model` + `state` 读（行数、骨名、有键的帧），不再用 `--api-json` 拼一份清单。
- `tests/test_84_api_json_exit`、`tests/test_141_the_command_line_declares_its_answers`：反证"这一页丢了最后一条参数行"的切法从"砍最后一行"改成"砍在最后一条参数行之前"。原来那一刀只在 `report` 是参数最多的那条算子时成立（它的页尾正好是参数行），`report` 退场后参数最多的是 `physics_probe`，页尾还有一行注，砍最后一行就砍不掉参数行。
- `tests/test_15_timeline`、`test_75_preroll`、`test_29_silent_flags`、`test_flag_scope_sinks_into_operators`、`test_122_operator_answer_carries_data`、`test_01_cli`、`test_27_invalid_params_exit_code`、`test_32_invoke_identity`：只摘掉退场名字那一格或那一条用例，主题留着。
- `tests/test_39`、`test_50`、`test_c3c5_collect_assets`、`test_255`：删掉只服务于清单读数/报告读数的死 helper 与它们的断言。
- `tests/window_ledger.py`：五份删掉的模块在窗口预算与宿主分布两张表里的 10 条一并删除（不是改预算数）。

Alembic 的检索点：本分支基线 `997cd520` 里 `third_party/alembic`、`third_party/imath` 与 `src/export/` 都还在，要整棵取回就从那里取。重新取回所需的 upstream 地址与 pin 判断记在主检出的 `.scratch/operators-are-session-only/alembic-reference.md`（那份记录本身在提交 `4722d61e` 里）。

验收读数：

    mise run build                                  -> [OK] ...\build\mmdm.exe
    build\mmdm.exe --api-json                       -> rc=0, schema mmdm.api/20, 71 条算子, 五个名字 absent
    mise run test --tier fast -j 4                  -> cases=2077 passed=2071 failed=0 errored=0 skipped=6 unknown=0 => green
                                                       [RESULT] passed 2071, failed 0, errored 0, skipped 6, unknown 0
                                                       (build/test-results/20261101T155006Z-fast-j4.txt, dirty=no: HEAD 7dd12a34 那一趟)
    py benchmarks/run_bench.py --_item cost_vs_project_size:read_only_command_slope
                                                    -> rc=0, "the fixed point on the geometry axis: ... (206 bones)",
                                                       三档 15038 / 30076 / 60152 键
    py benchmarks/run_bench.py --_item one_beat_occupancy:one_beat_occupancy
                                                    -> rc=0, 两臂 206 轨 x 73 / 7192 键, 1481552 键那一臂

快档用例数：基线 2379（`build/test-results/20261101T135206Z-fast-j8.txt`）→ 2077，少 302 条，全部来自上面删掉的 38 份判据文件（没有一条判据被跳过或降级成注释）。

边界外、要别人接的：

- `tools/api_doc_prose.md` 里还有一句把 `abc_selftest` 当参数例子，包装文档的字节比对因此要在措辞那一票里重新落一遍；本票没动它。
- `tools/saba_harness/fidelity.py` 仍 `import test_04_eval`（手工工具，不在快档射程）；那份判据已随本票退场，那个工具要改到别的样机来源。
- `tests/test_312` 的 `guest_names(scale)` 现在只用默认规模那一份：两份样机同一族骨名，规模只影响顶点数。
