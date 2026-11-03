# 02: 有会话孪生的那几条退场，只留会话那一半

**What to build:** 四条与命令行绑定的算子退场（把动作折成纯 FK、从动作经链派生约束图、从模型派生约束图、读镜头动作的参数），另有五条「同名两半」的只保留会话那一半：写/删一个骨键、接管控制器、导出身份那一帧的骨骼、把一个会话帧画成 PNG。

**Blocked by:** None (can start immediately).

**Status:** resolved

- [x] 机读出口里没有那四个只在命令行成立的名字；五个两半的名字仍在，且每个名字只有一条实现
- [x] 会话侧那五条算子的行为与今天逐字节相同（既有判据里判会话那一侧的那些）
- [x] 同名两半共用的参数声明不再保留只属于退场那一半的参数；留下的参数表与会话侧一致
- [x] 退场那一半的警告词（「两半在这条名字手上不一致」之类）整族删除
- [x] 断言「这条名字能执行」的那些判据按 spec 的粒度删掉，点名「两半」的那几条一并删除

## Comments

### 做了什么

退场的那四个名字（以 `--api-json` 实测为准，票面与 spec 写的数字与代码不符）：

- `collapse`（把动作折成纯 FK）、`fk_to_ik`（从动作经链派生约束图）、`ik_graph_from_model`（从模型派生约束图）、`camera_dump`（读镜头动作的参数）。四个算子的实现文件整份删除，它们的**能力**留在库里（`eval/ik_derive`、`ik_constraint_graph`、时间线的折叠与相机采样、会话的 `build_ik_graph` 都还在跑）。

只保留会话那一半的五个名字：「两半」在代码里是两种形态，都落到单一半：

- `dump_bones`、`render_frame` 是同名两条声明（无头那一半在 `eval/`、`render/`，会话那一半在会话表里）：删掉无头那一半的实现文件，会话那一半的参数表收成 `model`(pin)/`output`/`format` 与 `output`/`device`。
- `motion_set_key`、`motion_delete_key`、`ik_takeover` 是同一条声明里带两个函数指针：删掉 `execute` 那一半（含它的 `run_*_execute`、`--model/--motion/--output/--bindings/--frames/--goal` 等只属于它的参数与措辞），参数表只剩会话侧的 `bone/frame/translation/rotation`、`bone/frame`、`frame/chain`。

注册期那族警告词整段删除（`src/registration/registration.cpp`）：`same_params` 与「the declarations under this name disagree on the parameter table / on the one-line summary / on what interactive context it needs」、「two declarations under this name both carry the headless way（或 the interactive way）」、「both declare rules of the way / of the context」、「this declaration says … and carries an implementation for …」、「combining the declarations gives … (a half was lost on the way into the registry)」。合成机制本身没拆（同名分组、取并、一半 Internal 整条 Internal 都还在），留给 09。退场那一半的规则 `dump_bones_flag_scope_error`（只在 execute 路上成立的 `--substeps` 判词）随它一起删。

袖珍改动：会话侧两句提到退场那一半的措辞改了口（`dump_bones` 的 `--format` 拒绝不再说「那是无头那一半的另一种形状」；`ik_takeover` 没有约束图时那句不再叫人跑 `ik_graph_from_model / fk_to_ik`，改成 `build_ik_graph`），`render_frame` 的 summary 与两个参数说明不再说「两条路」，`dump_bones` 的 summary 与参数说明改成会话侧那一份。没有既有判据钉过这三句（钉过它们的 test_129 整份退场）。

### 量到的前后数字

- `./build/mmdm.exe --api-json` 的算子数：**76 → 72**（票面写 74、spec 写 84，都以代码为准；差的那几条是这两张票之前就有的）。
- 报两条路（`execute` + `invoke`）的名字：**5 → 0**。四条退场的名字在出口里整个消失；剩下的五条各只剩一条实现，`ways` 只有 `invoke`。
- 五条剩下的参数表（实测）：`dump_bones` model/output/format（9→3）、`render_frame` output/device（10→2）、`motion_set_key` bone/frame/translation/rotation（7→4）、`motion_delete_key` bone/frame（5→2）、`ik_takeover` frame/chain（8→2）。
- 出口的其余四栏（schema、version、exit_codes、python_module、control_port）逐字节未动。
- `dump_bones` 的 `visible` 由 false 变 true：它今天靠「一半 Internal 整条 Internal」被压成内部条目，现在只剩会话那一行，而那一行自己声明的是 Visible（09 删掉合成规则之后也是这个结果）。

### 判据

整份删（22 份判据，主题就是退场的那一半或「两半一致」）：`test_03_start_frame_semantics`、`test_04c_camera`、`test_08b_fk_to_ik_snapshot`、`test_10_whole_motion_fold`、`test_11_cli_closure`、`test_19_fold_integration`、`test_25_interleaved_tracks`、`test_32_invoke_identity.cpp`（+ 它那个 exe 目标与 `motion_edit_invoke_identity_test` 的链接图/自检表条目）、`test_32_motion_edit`、`test_33_write_back`、`test_35_inserted_curve_rule`、`test_37_refuse_ik_solved_keys`、`test_40_ik_derive_fold`、`test_40_ik_graph_from_model`、`test_40_ik_takeover_invoke`、`test_40_ik_grab_gui`、`test_41_fold_agrees_with_the_session`、`test_83_operator_declarations`、`test_129_one_name_two_paths`（「一个名字两条路」整份）、`test_152_one_command_one_png`、`test_245_the_fold_writes_the_models_own_ik_switch`、`test_flag_scope_sinks_into_operators`。

改写（主题是留下来的那一侧，只把退场那一半的那几条切掉）：`test_153_the_session_frame_and_its_device`（切掉「并集表 + 会话路拒绝无头参数 + 命令行三个显示开关」那一节）、`test_154_the_display_switches_are_operators`（切掉 headless 那六个臂与 `render_frame` 那张期望表）、`test_156_the_window_shows_the_grid_the_axes_and_the_handles`（切掉「窗口那一份与一条命令那一份画在同一处」那一条）。

连带（不为留住判据）：`test_152` 的那些量图尺子（`floor_grey` / `hue_counts` / `colours_of` / `fixture` / `run_cli` 与三个下界）搬到新的支持模块 `tests/png_reading_support.py`，五个窗口像素判据改为从它 import；`test_255` 自带它需要的 VMD 写入器（原在退场的 `test_08b` 里）；`tests/run_all_graph.py`、`tests/test_85_link_determinism_flag.py`、`tests/window_ledger.py` 里那几行随文件一起删。`tests/test_142_operators_install.py` 那一类装配清单对账不用改：它读的是器械自报的安装表与出口，两边都跟着产品走，实测仍绿。

### 验收跑的命令与读数

- `mise run build`：通过（`[OK] build/mmdm.exe`）。
- `./build/mmdm.exe --api-json`：上面那组前后读数。
- `mise run test --tier fast --no-build -j 4 --pattern 'test_153*|test_154*|test_156*|test_196*|test_274*|test_run_all_skip_path*|test_84_api_json_exit*|test_84_api_json_control_port*|test_142*|test_255*'`：passed 64 / failed 0 / errored 0（改到的那几份）。
- `mise run test --tier fast --no-build -j 4`（整趟）：`counts: cases=2196 passed=2070 failed=53 errored=67 skipped=6 unknown=0 => not green`。这 43 个模块里没有一个的主题是这九条名字：它们都是把 `dump_bones --end`、`motion_set_key --model`、`ik_graph_from_model`、`camera_dump`（或 `render_frame` 的无头臂）当**器械**用，去判求值 / 物理 / 工程 / 会话读数的题。按 spec 的边界，这批属于 04 的第三条（「剩下的判据一条都不依赖已退场的名字」）与 11（命令行不再按名字跑算子），本票没动它们；点名清单见最终回报。

### 与票文的偏差

- 票面说这族警告词住在 `src/operators/registry.cpp`，实测在 `src/registration/registration.cpp`（registry.cpp 里没有这类措辞）；按代码改的。
- 票面把五条描述成四项（「写/删一个骨键」是一条描述两半），代码里确实是五个名字：`motion_set_key`、`motion_delete_key`、`ik_takeover`、`dump_bones`、`render_frame`。
- 两条会话侧拒绝的措辞改了（见上），为的是不再点名叫人去跑已经不在的名字；没有任何既有判据钉过它们。
