# 11: 写目标与极向量

**What to build:** `ik_key` 的第二半：`ik_key(chain, frame, goal=x,y,z, pole=x,y,z)`，坐标是世界坐标，由层内换算到那个链自己的家。省略的格保留这一帧现在显示的值，所以"只挪目标"与"只换极向量"各是一次调用。第一次给一条合成链写值时，轨道自己长出来——用户不必先"建控制器"。

**Blocked by:** 09

**Status:** resolved

- [x] 骨型链：写目标之后，那根骨在这一帧的键正是换算出来的值；答复说值住在骨键
- [x] 合成链：第一次写值就长出轨道（没有"先建控制器"这一步），答复说值住在轨道；再写同一帧是替换
- [x] 只给 `goal` 时 `pole` 保持这一帧原来的值；只给 `pole` 时目标不动
- [x] 世界坐标与读数来回一次是同一个点（写进去的世界位置能被 `ik_chains` 或拾取读回同一个点）
- [x] 一次调用是一步撤销；撤销之后轨道若因这次调用才存在则随之消失
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
  按分工由主线加号与渲染。表已读为 `mmdm.api/12`（113 条 / 64 visible），`ik_key` 的 `goal` / `pole` 已由 `--api-json` 报进参数表与 data 声明，包内 PYTHON-API 渲染 0 问题；没有入库的渲染物要改。

## Comments

### 做了什么

- `src/operators/ik_writes.cpp`（改）：`kTheIkKeyCells` 从 `{driven}` 长成 `{driven, goal, pole}`，规则、参数表与读法都还是那一张表；`goal` / `pole` 是三个数的世界坐标。每一格先看这一帧的住处要不要改：骨型目标走 `bone_key_written`（只写平移，键上的曲线与旋转原样留着），控制器目标/极向量走 `a_controller_key_written`（这一帧有键就替换、没有就写新键，键的旋转取这一帧现在显示的那一份；整条轨道不在时按计划里的捕获骨与捕获位置把它长出来）。命名了几格就按同样的顺序落进**同一份编辑数据**，所以一次调用仍是一步撤销；一格都没动就答 `no_op` 并交回原来那份值。答复在 09 的形状上加 `goal` / `goal_home` / `goal_value` 与 `pole` / `pole_home` / `pole_value`：名字、住处（`bone` / `controller` / 空 = 这条链没有极向量）与住处里那份值（骨键的平移 / 控制器键的偏移），`driven` / `switch_bone` 照旧。命名 `pole` 而这条链没有极向量时点名拒绝；`goal` / `pole` 不是三个数时点名拒绝；同一帧同一条控制器有两个键时拒绝而不是替调用者挑一个。
- `src/eval/ik_apply.{h,cpp}`（改）：`IkValuePlace`（`in_a_bone`、名字、捕获骨、捕获位置）与两个方向并排放在 `controller_world_position` 旁边——`ik_value_world()` 是"这个住处这一帧显示的世界点"（骨的头 / 控制器的值按捕获空间搬到世界 / 轨道还不在时答捕获位置），`ik_value_landing_at()` 是它的逆（世界点 -> 骨键平移或控制器偏移）。两个方向共用同一份父骨世界与捕获空间，换算点只有这一处。读的是**文档**这一帧的求值（手势候选是屏幕上那一份，不是文档），`ik_key` 只在命名了 `goal` / `pole` 时才付这一次求值。
- `src/operators/ik_chains_family.cpp`（改）：每条链多答 `goal_world` / `pole_world`——这一帧目标与极向量站在世界的哪一点，用上面那条读法从文档求值里读；没有极向量的链答零点，它空着的 `pole` 名字说明那不是点。数据声明与算子说明一起改。
- 没有动 `MMDM_API_VERSION`，没有碰另一条链的文件。

### 判据在哪

模块 `tests/test_95_ik_key_writes_goal_and_pole.py`，六条用例，一台无窗口宿主、一段脚本一次跑完。样板：`single-leg-ik.pmx` + `ik-toggle-off.vmd` 验骨型链（目标住在那根 IK 骨自己的键里），`arms-without-ik.pmx` + 自己的动作验合成链（目标与极向量住在各自的控制器轨道里，写之前一条轨道都没有）。

- `test_a_bone_goal_lands_in_that_bones_key`：写帧 0 的目标之后，答复的 `goal_home` 是 `bone`、`goal_value` 与 `properties` 读到的目标骨键平移是同一份数（写之前那份数变了），`ik_chains.goal_world` 是写进去的那个点。
- `test_a_generated_goal_grows_its_track_on_the_first_write`：写之前 `controller_value` 说 `kind=missing`；写之后是 `controller` 且 `key=true`，它的 `value` 与答复的 `goal_value` 相同，轨道的 `parent` / `rest` 正是计划里的捕获骨与捕获位置，`ik_chains.goal_keys` 是 `[10]`；同一帧换一个点再写，落盘工程里那条轨道仍然只有帧 10 的一条键（替换而不是第二条记录），值是新点。
- `test_naming_one_value_keeps_the_other`：只写极向量之后 `goal_world` 与写之前逐位相同、`pole_world` 是写进去的点；只写目标之后 `pole_world` 不动、`goal_world` 是写进去的点，答复的 `goal_home` / `pole_home` 都说 `controller`，且 `controller_value` 读到的极向量值与答复的 `pole_value` 相同。
- `test_the_world_point_comes_back_through_the_reading`：骨型链与合成链各写一个点，`ik_chains` 的 `goal_world` 原样读回同一个点；极向量来回一次也是同一个点。
- `test_one_call_is_one_undo_step_and_a_new_track_leaves_with_it`：setup 压一格、写目标压一格（深度 +1）；`undo` 之后 `controller_value` 回到 `missing`、`ik_chains.goal_keys` 为空、`goal_world` 回到写之前那个捕获点、`edit_identity` 与 setup 那一格逐字节相同。
- `test_the_table_declares_the_two_cells`：`--api-json` 里 `ik_key` 的 `chain` / `frame` 必填，`driven` / `goal` / `pole` / `model` 可选，`goal` / `pole` 是三个数的列表；data 声明里有 `driven`、`switch_bone`、`goal`、`goal_home`、`goal_value`、`pole`、`pole_home`、`pole_value` 与 `written` / `no_op`；writes 只有 document。

命令与读数（原样贴 counts 那一行）：

```
$ mise run test --tier fast --pattern 'test_95_*' -j 7
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T083417Z-pattern-j7.txt

$ mise run test --tier fast -j 7
counts: cases=196 passed=196 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T083349Z-fast-j7.txt

$ mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable

$ build/mmdm_gui.exe --api-json   (Qt 在 PATH)
schema mmdm.api/12, 113 条算子 / 64 visible
ik_key params: chain(frame 必填), driven, goal(numbers), pole(numbers), model
$ python tools/api_doc 那一套渲染 api-gui.json：problems 0
```

判据只落在 Python API 接缝：不读 `src/` 文本、不读时钟、不用 sleep、不钉散文句子；骨键的"正是换算出来的值"由答复的 `goal_value` 与 `properties` 两个外部读数对上，"世界坐标来回"由 `ik_chains` 对上，"轨道长出来/替换/随撤销消失"由 `controller_value` 与落盘工程对上。

### 越界与跨票

- 票面允许"能被 `ik_chains` 或拾取读回同一个点"；`pick` 今天不答世界点（它答像素、句柄、深度），所以这条读数加在 `ik_chains` 上（`goal_world` / `pole_world`）。代价是 `ik_chains` 现在为每一份答复求值这一帧一次；按帧缓存，脚本连读同一帧时是命中。若主线认为读数不该付这笔求值，这条读法可以只留在 `ik_key` 的答复里，判据四就改成"写进去的点再写一次是 no_op"。
- 换算读的是**文档**这一帧的求值，不是手势候选：候选是屏幕上还没落键的那一份，写文档时把它折进键里会让人"拖一下再写目标"悄悄改掉别的数。`ik_chains` 同理。
- 合成链第一次写值时，轨道的捕获骨与捕获位置取计划（`ik_chains` 的 `capture_bone` / `goal_rest` / `pole_rest`）；已有轨道时用它自己的捕获，不覆盖。骨型目标只写平移：那根骨键原来的旋转与曲线原样留着。
- 骨型目标的键名上如果另有一条同名控制器轨道（shadowed），这次写只落到骨键里，不替调用者删那条轨道——住处是链的答案，不是这次调用的副作用。
- 重复写同一个世界点：骨型链与已有键的控制器都答 `no_op`（换算对同一个父骨世界是确定的）；轨道上本来没有这一帧的键时，写新键算一次落成，哪怕这一帧显示的值没变。
- 剩余风险：物理写回驱动的骨（`BonePose::has_physics_world`）不服从 `base + anim + append` 那条合成，换算会偏；现实中 IK 目标骨与捕获骨都不是物理骨。模型实例变换非单位且目标骨是根骨时，父骨世界按单位阵处理——这与求解器对根链节的既有约定一致，现实中两条链都不以根骨为家。真实 MMD 的 0x20 / 骨键语义（6.7 第二条）仍需那一次人工核对，现在多了"世界点 → 骨键平移"这一半。ADR 0008 与它 summary 里的"有键=被驱动"在 09 之后已经过期，按 09 报告的口径留给把图搬出编辑数据那一票处置。
- 自己拍的地方：答复里给出住处的值（`goal_value` / `pole_value`），而不只是"住在骨键/轨道"——判据一要求"键正是换算出来的值"，只有把落进去的那个数说出来才能与 `properties` / `controller_value` 对上；`pole_home` 为空表示这条链没有极向量（派生链），此时 `pole` / `pole_value` 是空串与零点。
- 没有动 01-07 / 02 那条链的文件（`digest_family`、`camera_family`、`gesture_writes`、`record_writes`、`key_writes`、`view_writes`、`loaders_family`、`interface_viewport`、`interface_time`、`window`），也没有动 `MMDM_API_VERSION`。
