# 10: 折链读派生、写一步

**What to build:** `collapse_controllers` 改名 `ik_collapse`，并改三件事：读派生出来的链（不再需要工程文件里那段图文本）、把折进去的帧连同 `driven=false` 写进同一步、不再有"折的时候关、下一帧再恢复"的让步与恢复两笔。幂等：折两次与折一次逐字节相同。

**Blocked by:** 08、09（要能按链寻址，也要有写开关的门）

**Status:** resolved

- [x] 名字是 `ik_collapse`；`collapse_controllers` 不再可用
- [x] 折过之后，链上的骨带着解算后的键，那几帧的开关是关，目标键被丢掉
- [x] 一次撤销把那三样（骨键、开关、丢掉的控制器键）一起放回
- [x] 折第二次答复 `no_op`，编辑数据逐字节不变
- [x] 它只需要模型自己的资产与动作，不需要任何"先建图"的调用
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
  按分工由主线加号与渲染。表已读为 `mmdm.api/14`（111 条 / 62 visible），`ik_collapse` 在表里、`collapse_controllers` 不在，包内 PYTHON-API 渲染 0 问题；没有入库的渲染物要改。

## Comments

### 做了什么

- `src/operators/gizmo_collapse.cpp`（改）：折链的输入从文档里那段图（`carried_graph`）换成 `chains_planned_for(asset)` 的计划——模型自己 PMX IK 派生出的约束加上这一层为手臂规划出的约束，按 `IkConstraint` 直接折，所以冷启动（不跑 `build_controllers` / `build_ik_graph`）一样能折。折的每一帧：先把这一帧要替换的那几条链的开关写成关（折进去的链自己的 `ik_switch_bone_name`，加上模型自带 IK 里盖住这次要写的那几根骨的那些），再解链、把解出来的旋转写进骨键，最后丢掉目标控制器在这一帧的键——三样都在同一份 `EditData` 上，所以一次调用仍是一步撤销。不再有"折叠帧关、下一帧恢复"的让步：关只写折叠帧，没有恢复那一笔。重放检查、残差、求解都还是原来那套（写下的键重放不出解算的姿势就整笔不落）。
- `src/operators/gizmo_machine.h`（改）：`ControllerFold` 的读数换名字——`constraints` 变 `chains`（读了几条链）、`ik_switches` / `ik_bones` 变 `switch_records` / `switch_bones`（写了几条开关、写在哪几根骨上）；`controllers_are_collapsed` 的说明改成"链是模型自己的骨架算出来的计划，不必先建"。
- `src/operators/ik_writes.cpp`（改）：算子改名 `ik_collapse`，实现改叫 `chains_folded`；说明不再指导用户去建图，讲清"折进去的帧写关、目标键丢掉、折两次与折一次一样"；data 声明跟着字段换名（每一格都仍然总会出现在答复里）。
- `src/eval/motion_edit.{h,cpp}`（删）：`IkSwitchConcession` / `ik_switch_concession`（"折叠帧关、下一帧恢复"的唯一一份判定）与 `IkSwitchRestore` / `motion_with_ik_switch_restore`（让步的恢复那一半）没有别的调用者了，随本票一起消失；`motion_with_an_ik_key` 这类值门留在核心层。
- 没有动 `MMDM_API_VERSION`，没有碰另一条链的文件。`edit_writes.cpp` 里那句"先把这条链关掉再写"的拒绝语已经是 `ik_key(chain, frame, driven=false)`，不需要跟着改名（那句话本来就不该指 `ik_collapse`：折链不是用户为了写一根骨该跑的步骤）。

### 判据在哪

模块 `tests/test_96_ik_collapse_folds_a_chain.py`，五条用例，一台无窗口宿主、一段脚本一次跑完。样板：`arms-without-ik.pmx` + 自己的动作（合成链，目标与极向量住在各自的控制器轨道里），`single-leg-ik.pmx` + `ik-toggle-off.vmd`（模型自带的骨型链）。

- 名字（判据 1）：脚本里 `collapse_controllers` 与一个从来没有过的名字都答 `unknown operator: <name>`、退出码相同；CLI 里旧名字与从来没有过的命令退出码相同且非零；`--api-json` 里 `ik_collapse` 在、`collapse_controllers` 不在，`writes=["document"]`，参数只有 `model`，data 声明的每一格都在。
- 折进去的帧（判据 2）：冷启动会话里用 `ik_key(goal=...)` 在帧 10 与 20 上写目标（不跑任何建图），折之后答复的 `folded_frames=2`、`driven_frames=2`、`controller_keys_dropped=2`、`switch_bones=[左手首]`、`link_keys>=4`；`ik_chains` 在 10 与 20 上 `driven=false`、`goal_keys=[]`；`controller_value` 的 `key=false`；落盘工程里那条骨在帧 10 上带着键，键的旋转与这一帧的动画旋转逐分量相同、与折之前那一帧的动画旋转不同。
- 解算后的键（判据 2）：答复的 `requested_goal` 就是写进去的世界点（差 <1e-3），`worst_replay` 与 `worst_residual` 都 <1e-3（写下的键重放出来就是解算的姿势），`dump_bones` 里腕的世界位置从作者那一帧的 FK 挪到了解算的姿势（挪了 16.8 个单位，不是零）。
- 一次撤销（判据 3）：setup 压一格、折链压一格（深度 +1）；`undo` 之后 `edit_identity` 与 setup 那一格相同，`ik_chains` 的 `goal_keys` 回到 `[10,20]`、`driven=true`，`controller_value.key=true`，骨键的旋转回到折之前那一份，`dump_bones` 里腕的世界矩阵与折之前逐格相同。
- 幂等（判据 4）：折第二次答 `no_op`（没有 `written`），`edit_identity` 不变，同一个路径再 `save_project` 一次读到的字节与折一次之后逐字节相同。
- 冷启动（判据 5）：整段脚本从 `new_project` + `add_model` + `open_motion` 起步，没有一次 `build_controllers` / `build_ik_graph`；折链的输入就是 `chains_planned_for` 的计划，答复照常落成。
- 骨型链（样板）：`single-leg-ik.pmx` 那条链的目标住在骨键里，没有可折的控制器键，`ik_collapse` 答 `no_op`、目标的骨键与编辑身份都不动。

命令与读数（原样贴 counts 那一行）：

```
$ mise run test --tier fast --pattern 'test_96_*' -j 7
counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T085651Z-pattern-j7.txt

$ mise run test --tier fast -j 7
counts: cases=206 passed=206 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T085729Z-fast-j7.txt

$ mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable

$ build/mmdm_gui.exe --api-json   (Qt 在 PATH)
schema mmdm.api/14，111 条算子 / 62 visible
ik_collapse：writes=["document"]，params=["model"]，data 20 格
$ python tools/api_doc 渲 api-gui.json：problems 0
```

判据只落在 Python API 接缝：不读 `src/` 文本、不读时钟、不钉散文句子；"折进去的帧"由 `ik_chains` / `controller_value` / 落盘工程三个外部读数对上，"一次撤销"由 `edit_identity` 与骨骼转储对上，"幂等"由 `no_op` 与两次落盘的字节对上。

### 越界与跨票

- 折进去的帧写 `driven=false`、没有恢复那一笔：折链把这条控制器轨的键全丢掉之后，这条链在整段动作里再没有目标值，本来就不会再解；那几帧的关记录是"从这里起这条链不再被驱动"的声明，之后用户真要再驱动，用 `ik_key(chain, frame, driven=true)` 打开（MMD 的 IK 记录本来就是按帧记、一直保持到下一条记录，这条语义没有变）。我没有折叠帧与帧之间的区间（原来也只折带键的帧），这些帧本来就是 FK 插值。
- 折链读计划里的 `IkConstraint`（派生半 + 合成半），不再读文档里的图；`derived_graph` / `chain_plans` 这些存储格与 `build_*` 还在，删它们是 13 票的事。图文本那一格现在只剩 `build_*` 与 `ik_graph` 在读。
- 极向量控制器没有轨道时按计划里的捕获位置读（与 `ik_key` 的读法同一份）：冷启动只写过目标的动作，极向量仍然站在它被捕获的地方，折链不会因此拒绝。
- 这次把让步机制整套删了：`IkSwitchConcession` / `ik_switch_concession` 与 `IkSwitchRestore` / `motion_with_ik_switch_restore` 在 `src/` 与 `tests/` 都没有别的调用者（先核过再删）；`motion_with_an_ik_key` / `motion_without_ik_track_named` 是核心层的值门，留着。
- 答复里的 `constraints` 换成 `chains`（读了几条链），`ik_switches` / `ik_bones` 换成 `switch_records` / `switch_bones`：旧名字说的是"让步 + 恢复"那两笔，新语义下没有那一对；`switch_bones` 是这次写了关记录的骨（去看懂"哪条链从哪一帧起不再被驱动"）。
- 剩余风险：冷启动时视图本来没有解过这条链（今天解链那一半只读文档里的图），折链会把计划里的解算烘进键里，所以"画面不动"只在图曾经驱动过这条链时成立；13 票把求值改成读计划之后，两边会是同一份。真实 MMD 的 0x20 记录语义（6.7 第二条）仍需那一次人工核对。ADR 0008 的"有键=被驱动"与 glossary 的对应句子仍按 09 报告的口径留给 13 票。
- 没有动 `MMDM_API_VERSION`；没有碰 05 那条链正在改的文件（`digest_family`、`camera_family`、`gesture_writes`、`record_writes`、`key_writes`、`view_writes`、`loaders_family`、`edit_writes`、`interface_viewport`、`interface_time`、`window`）。
