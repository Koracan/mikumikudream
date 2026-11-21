# 12: 链的目标与开关是行

**What to build:** 行模型为每条链出两行（目标、开关），于是 `select_key`、`keypose`、`delete_key` 按行工作，用户不必学第三套删除与落键的算子。删掉某一帧的键：开关回落到 on（这一帧没有开关记录就是这个意思），目标回落到相邻键的插值。

**Blocked by:** 11

**Status:** resolved

- [x] `row_model` 里能看见每条链的两个行，带稳定的行标识与它带键的帧
- [x] `select_key` 能选中链行上的键；`keypose` 能用候选把链行的键落到这一帧
- [x] `delete_key` 删掉链行一个键之后，`ik_chains` 说这一帧不再带键；开关行回落为 on
- [x] 一次 `delete_key` 涉及多行（骨、morph、链）仍是一步撤销
- [x] IK 没有自己的删除门：表里没有专为 IK 而存在的删键算子
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
  按分工由主线加号与渲染。本票没有增删可见算子（行是数据，不是门），表仍读为 `mmdm.api/14`（111 条 / 62 visible），`row_model` 的说明已改，包内 PYTHON-API 渲染 0 问题；没有入库的渲染物要改。

## Comments

### 做了什么

- `src/session/row_model.{h,cpp}`（改）：`RowKind` 里原来那一档 `Ik`（每根带 PMX IK 的骨一行）换成两档 `IkGoal` / `IkSwitch`，身份拼法 `ik_goal:<chain>` / `ik_switch:<chain>`（`<chain>` 是计划里那条链的位置，模型前缀照旧 `model:1/...`）。两条链行的名字：目标行是链的名字，开关行是那条开关所在的骨。行模型的两份装配（会话层按需算计划、算子层读派生存储里那一格）都换成"每条链两行"，目标行的键帧取那根骨或那条控制器轨道的帧，开关行取那根骨 ik 轨的帧；`ik_rows` 现在是链行数（每条链两行）。
- `src/operators/row_model.{h,cpp}`（改）：新增 `chain_row_of(edit, identity)`——把一条链行的身份解回"哪条链、哪一格、调它时该说哪个名字"（两条链同名时说约束的名字），行模型与两个键的门读的是同一份计划。`row_model` 的说明从"一根 IK 骨一行"改成"每条链两行"。
- `src/operators/key_writes.cpp`（改）：`keypose` 认键集里的链行——目标行用这一帧（含候选）显示的世界点走 `ik_key(goal=...)`，开关行走 `ik_key(driven=true)`（"这一帧驱不驱动"只有一个门）；链行也算"有行选中"，所以只选了链行的键也能落。`delete_key` 的三条行分支照旧先判后写：目标行按它的家删骨键或控制器轨道上那一帧的键，开关行删 ik 轨上那一帧的记录（于是回落到 on），仍是一份 `EditData` 一次落笔。`ik_key_written` 在 `edit_writes_internal.h` 里有了声明（原先只在匿名命名空间里），链行与直接调用走同一个写门，不在 keypose 里再写一遍开关或目标。
- `src/operators/view_writes.cpp`（改）：`select_row` 认链行——开关行选中那根开关骨，目标行选中它的家（骨型是那根骨、合成型是那条控制器），链行算"模型里的对象"（可加选/扩展）；说明与拒绝语跟着改。
- `src/gui/structure_view.cpp`（改）：两处"骨或 ik 行"的判定收成"骨行"（链行不是骨，Shift 扩展不该跨过去）；行模型与时间视图按行身份画，链行走 `RowClass::Ik` 那一档，没有为它们写特例。
- `tests/test_90_the_chains_are_the_reading.py`（改）：行模型现在也读链计划那一格，所以 `ik_chains` 的第一次调用可能已经命中；判据改成"第二次命中、两次之间不再算一次、这一格至少算过一次"。

### 判据在哪

模块 `tests/test_100_ik_chain_rows_carry_keys.py`，六条用例，一台无窗口宿主、一段脚本一次跑完。样板：`arms-without-ik.pmx` + 自己的动作（四条链：两条模型自带的骨型、两条合成的控制器型），`single-leg-ik.pmx` + `ik-toggle-off.vmd`（骨型链的键与候选）。

- 行（判据 1）：`row_model` 里 `ik_goal:*` / `ik_switch:*` 两类都在，四条链八行（`ik_rows=8`），每条都在 level 1、父行是 `model:0`；`left_arm_ik` 的目标行带帧 10 的键、开关行的名字是 `左手首`；骨型链的目标行带那根骨在帧 0 的键、开关行带它 ik 轨在帧 0 的记录。同一段还查了表：`delete_key` 在，名字里同时含 "ik" 与 "delete" 的算子一个也没有。
- 选中（判据 2）：`select_key(row="ik_goal:2", frame=10)` 落成（`keys=1`），同一行在帧 25 上按"这一行没有键"被拒。
- 落键（判据 2）：骨型链上先选目标骨、`edit_pose(phase="preview", component="px")` 举一个候选，`select_key` 选中目标行的帧 0，`keypose(frame=0)` 之后那根骨的键平移 x 正好是候选的那个数，`ik_chains.goal_world` 跟着挪，答复的 rows 里有 `ik_goal` 那一行。
- 删键（判据 3）：`delete_key` 删掉合成链目标行帧 10 的键之后 `ik_chains.goal_keys` 不再含 10、`controller_value.key=false`；撤销把键与读数一起放回。开关行：`ik_key(driven=false)` 之后删掉那一帧的记录，`driven` 回到 true；`keypose` 在开关行上把这一帧钉成 on，`driven` 也是 true。
- 一步撤销（判据 4）：同一帧上骨键、morph 键、链目标键各一，三行一起选中、一次 `delete_key` 答复三行（bone / morph / ik_goal），撤销游标只前进一格，一次 `undo` 把三样都放回（`edit_identity` 与删之前相同）。
- 判据 5 的"没有 IK 删除门"：表里没有专为 IK 存在的删键算子（上面的 ik+delete 交集为空），删除只由 `delete_key` 按行做。

命令与读数（原样贴 counts 那一行）：

```
$ mise run test --tier fast --pattern 'test_100_*' -j 7
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T093832Z-pattern-j7.txt

$ mise run test --tier fast -j 7
counts: cases=212 passed=212 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T093652Z-fast-j7.txt

$ mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable

$ build/mmdm_gui.exe --api-json   (Qt 在 PATH)
schema mmdm.api/14，111 条算子 / 62 visible
$ python tools/api_doc 渲 api-gui.json：problems 0
```

判据只落在 Python API 接缝：不读 `src/` 文本、不读时钟、不钉散文句子；"带键的帧"由行模型的 `key_frames` 与 `ik_chains` / `controller_value` 对上，"一步撤销"由 `undo_cursor` 与 `edit_identity` 对上。

### 越界与跨票

- 链行的身份用"计划里那条链的位置"（派生半在前、合成半在后），这是资产的一个纯函数，同一个资产上稳定；它不是名字（两条链可以同名），也不是骨号。行身份只在视图里活着（选择与键集），写的时候 `chain_row_of` 当场把它解回链并挑名字（同名时说约束的名字），所以计划顺序真变了也只是那一份旧选择对不上，不会把键写到别的链上。
- 两条链行都由计划拼出来：算子层读派生存储那一格（与 `ik_chains` 同一格，所以 `ik_chains` 第一次调用可能已经被行模型算过），会话层的装配按需调同一个纯函数 `ik_plan_chains`。代价是行模型（以及一次 `select_row`）现在会为一个资产算一次链计划；那一格本来就按资产缓存。
- `keypose` 怎么知道"选了链行"：选择里没有链这一档（骨、morph、控制器、相机各一档），所以链行从**键集**里读——用户在时间视图点中那一行的键，Return 就落那一行。开关行没有候选（开关不是姿势），所以 Return 把它钉成 on；要写成关仍走 `ik_key(driven=false)` 或折链。
- 删除三条分支都走已有的门：骨键走 `bone_key_written`，控制器键走 `a_controller_key_written`，开关走 `an_ik_switch_written`——没有为链行新开写门，也没有把三样拆成三步。
- 一条合成链的目标同时还有"控制器组"里 `controller:N` 那一行（同一份值两个行）：本票没有动控制器组；从链的目标行删得掉，从控制器行仍然按"普通控制器轨没有删除门"被拒（那是 13 票删 `set_controller_value` 时的口径）。
- `row_model` 的 `ik_rows` 语义从"IK 骨行数"变成"链行数（每条链两行）"；字段名没有改，说明改了。
- 剩余风险：结构视图与时间视图没有为链行写特例，但这里是 Linux/无窗口环境，Qt 那一侧只核了代码路径（`rows_model` 按 `row_class_of` 画、`time_view` 不按 kind 分支、结构视图的两处 `RowKind::Ik` 已收成骨行），没有真跑界面。目标行的 Return 只写目标的平移（骨型链的目标是一个点），骨行仍然写整份姿势。真实 MMD 的 0x20 / 骨键语义仍待人工核对；ADR 0008 的"有键=被驱动"仍按 09 的口径留给 13 票。
- 没有动 `MMDM_API_VERSION`；没有碰 Qt 相关文件（`tools/verify_qt.py`、`mise-tasks/fetch_qt.py`、`.dsh/qt` 下任何东西）。
