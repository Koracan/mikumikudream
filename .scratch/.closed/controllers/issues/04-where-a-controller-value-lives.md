# 04: 控制器的值与它的名字，一处来源

**What to build:** 控制器按名字被寻址，值只住一处：名字同时是形变骨 → 那根骨的键；否则 → 控制器自己那一份。
控制器的值能进动作、能存进工程、能随工程往返，折叠那一侧读得到它。

**Blocked by:** 02

**Status:** resolved

- [x] 给一个非骨控制器写一帧的值，存工程、读回来，值相同
- [x] 同一份动作里，骨型控制器的值只有一份来源：它的值在骨键里，控制器那一份里没有它
- [x] 「这个名字是不是一根骨」只有一处判定，读数报得出答案
- [x] 动作存→读往返逐字节稳定
- [x] 一个既不是骨、也不在动作里的名字被当成控制器来问时，答案说「不存在」，不静默造一个空壳

## Comments

### 做了什么

数据形状选 **(a)**：动作（`Motion`）里自己带控制器轨道，捕获位置也在轨道上。

```
ControllerKeyframe { frame, position[xyz], rotation[xyzw] }
ControllerTrack    { name, parent_bone, rest[xyz], keyframes[] }
Motion::controller_tracks                 // 新的那一份
Motion::empty() / Motion::controller_keyframe_count()  // 都算上控制器轨道
```

字段语义（05/06/07 照这个做）：

- `parent_bone`：生成时链根骨的**父骨**的名字（空 = 世界：根骨之上没有骨）。控制器跟着这根骨走。
- `rest`：生成那一刻控制器位置捕获在 **parent_bone 的空间里**，即 `rest = inverse(parent_world) * world_rest`。
- 一条键的 `position` / `rotation` 是**相对 rest 的偏移**，与骨键同义（骨键的 translation 也是相对骨静置的）。
  一帧的世界位置 = `parent_world(frame) * (rest + position)`；世界旋转 = `parent_rotation(frame) * rotation`。
  这个解在 `eval/motion_sampler.h` 的 `controller_in_world(track, value, parent_world)`：父骨这一帧的世界变换
  由调用方给（求值结果），库不自己推世界。
- 一帧没有键时读什么：与键表同一套擀键语义——最近一对键之间**位置线性插值、旋转 slerp**，两头取最近的那个键；
  轨道在但一个键都没有 = 零偏移 + 单位旋转（也就是停在捕获位置）。控制器键没有贝塞尔曲线（VMD 默认曲线就是线性，
  这一版不给控制器曲线，票面记下这条）。
- 控制器键**不把动作的帧区间撑长**：写入与 `motion_set_key` 同一条规矩（帧在 `[0, motion.max_frame]` 内，越界按名拒绝）。
  `timeline_edit.cpp` 的 `true_max_key_frame` 不读控制器轨道（那张票的边界），所以往区间外写由票 05/07 自己先扩区间。

工程文件：`mmdm.project/2` **不升版**，`motion` 里新增可选成员 `controller_tracks`（轨道 `name` / `parent_bone` /
`rest` / `keys`，键 `frame` / `position` / `rotation`；CJK 名字走既有的 `name`/`name_hex` 载体）。
**缺席 = 空**：加这一格之前写下的 /2 工程读进来就是没有控制器。这里说的「旧版读入」只指**同一份 /2 之内**的缺席兼容；
旧二进制读到新成员按既有的 `refuse_unknown` 规则按名拒绝（`the field 'project.scene.models[0].motion.controller_tracks'
is not recognised ...`），这条既有行为没有改。

API（05/06/07 用）：

- `ControllerPlace locate_controller(skeleton, motion, name)` —— **「这个名字是不是一根骨」只有这一处**：
  先问 `skeleton.find(name)`（是骨 → `Bone`），否则问动作里有没有同名控制器轨道（→ `Controller`），
  都没有 → `Missing`。所有读者（读数、写入、后面的折叠/行模型）都走它。
- `ControllerReading read_controller_value(model, name, frame)` —— 一处读取：`place`、`has_key`（这一帧有没有它自己的键，
  也就是「这一帧由控制器驱动」）、`value`/`rotation`（住处的值）、`shadowed`（名字是骨、动作里又有一条同名控制器轨道：
  两处来源，读的是骨键那一份）、`parent_bone`、`rest`。
- `ControllerEditOutcome set_controller_value(ctx, name, frame, has_position, position, has_rotation, rotation)`：
  骨型 → 走 `apply_bone_key_edit`（与 `motion_set_key` 同一份骨键写入：IK 守门、歧义拒绝、退化旋转拒绝都在），
  写成功后**丢掉同名的那条控制器轨道**并把这事报在答案里（`shadowed_dropped`）；
  非骨 → 写它自己轨道里那一帧的键（有键就换给出的分量，没键缺的分量取采样值）；
  两个都没给 / 帧越界 / 同一帧两条键 / 退化旋转 → 按名拒绝；
  `Missing` → 按名拒绝，**写入点都不碰**（不造空壳）。

会话面（新增两行，均**可见**——脚本用户要有；票 08 别把它们收进内部）：

- NamedReading `controller_value(name, frame)`：`name` 为空或 None 时答案就是 `missing`（没点名就没有东西答）；
  `frame` 为空或 None = 会话当前显示帧。答案那十格见下。
- Action `set_controller_value(name, frame, position, rotation)`：`position`/`rotation` 是 x,y,z / x,y,z,w 列表，
  可只给一个（缺的分量取那一帧的采样值；已有键上只换给出的分量）。两个都不给 → 按名拒绝。

会话声明表的插入位置（给 08 合并用）：`controller_value` 插在读数那一组的最后一行 `ik_graph` 之后、`new_project`
之前；`set_controller_value` 插在动作组里 `keypose` 之后、`undo` 之前。

答案那十格（新加一格 timing `WhenTheControllerValueIsNamed`，只在点名这条读数时出现）：

| 格 | 含义 |
|---|---|
| `controller_kind` | `bone` / `controller` / `missing` |
| `controller_name` | 这一问的名字（原样回显） |
| `controller_frame` | 这一答说的是哪一帧 |
| `controller_key` | 这一帧有没有这个控制器自己的键（「这一帧由控制器驱动」= 它） |
| `controller_value` | 住处的值 [x,y,z]：骨型 = 骨键的 translation；非骨 = 相对 rest 的偏移（父骨空间） |
| `controller_rotation` | 同上，[x,y,z,w] |
| `controller_parent` | 非骨：rest 活在哪根父骨的空间里（空 = 世界）；骨型/缺失为空 |
| `controller_rest` | 非骨：捕获位置；骨型/缺失为 [0,0,0] |
| `controller_shadowed` | 名字是骨、动作里又有一条同名控制器轨道（两处来源；读的是骨键那一份） |
| `controller_motion_empty` | 这份动作是不是空的（控制器键也算键）——`Motion::empty()` 的那一格 |

拒绝词（逐字，判据里按名字点它）：

- 缺名字：`set_controller_value: refusing to write '<name>': it is not a bone of this model and the motion holds no
  controller track under that name - a write never creates a controller (an empty shell nobody named is exactly what
  this refuses), so nothing was written and the write point was not even touched`
- 库那一层（写入者自己）：`... A write never creates a controller track -- an empty shell nobody named is exactly what
  this refuses; nothing was written`
- 两个分量都没给：`set_controller_value: refusing: name the position and/or the rotation to write -- a call that names
  neither would write no value at all ...`

### 在哪被判

`tests/test_241_controller_value_lives_in_one_place.py`（15 条，全绿）。四组：

- `AValueWrittenToAControllerComesBackFromTheProjectTest`：非骨控制器写一帧 → 存工程 → 换一个会话读回来，
  `kind/name/frame/key/value/rotation/parent/rest` 逐格相同；同一份工程写两次字节相同；存下来的工程里值在它自己
  那条轨道上。
- `ABoneControllerHasOneSourceTest`：手写一份「骨名 + 同名控制器轨道」的两处来源现场（`controller_shadowed=true`），
  往那根骨写值之后：读数是 `bone`、`shadowed=false`、工程里没有那条同名控制器轨道、值只在骨键里、
  另一条控制器轨道一个字节没动。
- `AnUnknownNameIsNotAControllerTest`：`missing`；问它前后工程字节相同（没长出空轨道）；写它退出码非零、拒词点名、
  工程字节相同。
- `AnOnlyControllerMotionIsNotEmptyTest`：整份动作只有控制器键 → `controller_motion_empty=false`（这条就是
  「只写了控制器键的动作不被当成空动作」那条判据）；一个键都没有的动作 → 正控 `true`。

先红后绿（原始输出摘录）：

1. 实现之前（旧 exe）：`15 errored`，例：
   `... the field 'project.scene.models[0].motion.controller_tracks' is not recognised: the level below motion cannot
   HOLD an unknown member ...`
2. 实现之后：`passed 15, failed 0, errored 0`。
3. 反证 A（`shadowed_dropped = false`：同名控制器轨道留着 = 值出现两份）：
   `test_the_saved_motion_holds_no_controller_track_for_a_bone_name: AssertionError: '左手首' unexpectedly found in
   ['arm.ik.target', '左手首'] : the motion holds a controller track for '左手首' in addition to that bone's own key:
   that is the same value in two places` → 14 passed / 1 failed。
4. 反证 B（`Missing` 时静默造一条空轨道 + 会话那层的前置拒绝一起去掉）：`test_a_write_under_an_unknown_name_is_refused_by_name:
   AssertionError: 0 == 0 : writing a value under the unknown name '肘の控制器' was accepted` → 14/1。
   只注进库里那一层不够：会话那层在碰写入点之前就先按名拒绝了（这一条记在下面「留了什么」里）。
5. 反证 C（`Motion::empty()` 不算控制器轨道）：`test_a_motion_whose_only_keys_are_controller_keys_is_not_empty:
   AssertionError: True is not False : this motion's only edit data is a controller key, so it is NOT an empty motion`
   → 14/1。三次注入都从副本还原，还原后 15/15。

相邻判据也跑过：`test_122`、`test_123`、`test_125`、`test_145`、`test_20_project_file`、`test_193`、
`test_237`、`test_40*`、`test_41*` 共 84 条全绿。收尾整档快档（真跑一次，跑在提交之后的树上）：
`mise run test --no-build -j 7` -> `counts: cases=1710 passed=1710 failed=0 errored=0 skipped=0 unknown=0 => green`
（`build/test-results/20261026T192735Z-fast-j7.txt`，elapsed=226.6s，`dirty=no`、`@07081455`、exe stale=no）。

### 判不了什么

- 「值只住一处」判的是**产品写出来的动作**：读数说 `shadowed` 只是把现场报出来；一条手写的工程若同时带骨键与
  同名控制器轨道，读侧仍然读骨键那一份（不是 refuse，也不是猜）。判据里那份两处来源的现场就是这么造出来的。
- 世界位置没有进读数那十格（读数不推世界）：世界位置由 `controller_in_world` 在调用方给出父骨世界变换时解出。
  这一批的票（03/06/07）本来就有求值结果，所以不给读数加一次「读一次推一帧世界」的副作用。
- 控制器键的**撤销**：骨型那一半走 `apply_bone_key_edit` + `EditGesture`，撤销一次回得去；
  非骨那一半没有 delta 种（`EditDeltaKind` 只有 BoneKey / IkGraph），空事务不压栈，所以它今天**不是撤销项**。

### 留了什么旧账 / 给后面票的契约

- 非骨控制器写入的撤销项要等 `EditDeltaKind` 长出「控制器键」那一档（票 06「一次拖拽一次撤销」会撞上它）。
  在那之前 `set_controller_value` 的非骨那一半是一次直接写入：`note_edit_data_may_have_changed` 会说脏，
  撤销栈不动。骨型那一半已经是正常的撤销项。
- 控制器键不撑长动作区间（`true_max_key_frame` 不读它）：先扩区间再往区间外写，是票 05/07 的事。
- 一条控制器轨道若被手写进工程、名字恰好又是一根骨：读侧 `bone` 赢（一处判定），写一次骨键就把那条轨道丢掉。
  `refresh_after_edit()` 会按骨键重算 `max_frame`，所以「只有控制器键、帧号又比骨键大」的工程在第一次编辑后区间会缩到骨键那一段。
- 票 08 备注：这两行**可见**，不要随「从模型派生」那一批收进内部；菜单那一行改名与它们无关。
