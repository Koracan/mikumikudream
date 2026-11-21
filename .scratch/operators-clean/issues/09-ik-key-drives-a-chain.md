# 09: 开关一条链的 IK

**What to build:** 新算子 `ik_key` 的第一半：`ik_key(chain, frame, driven=true|false)` —— 写这一帧这条链的 IK 开关，这就是"接管这一帧"的意思。`ik_takeover` 随之消失（它今天只被脚本调到，那个"交互入口"的说法是过期的；机器里没有别的调用者，`takeover_subject_of` 更是今天就没有人用）。

**Blocked by:** 08（链要能被名字寻址）

**Status:** resolved

- [x] 一条没开 IK 的链，在某一帧写 `driven=true` 之后，答复与 `ik_chains` 都说这一帧驱动
- [x] 同一帧再写 `driven=true` 得到 `no_op`，编辑数据逐字节不变，撤销不动
- [x] 写 `driven=false` 之后这一帧不再被驱动；导出预览与实时预览下行为一致
- [x] 一次调用是一步撤销；撤销之后开关回到写之前
- [x] `ik_takeover` 从表里消失，调它得到"没有这个名字"
- [x] 只写开关不动任何骨键：写完之后那根骨的键与写之前逐字节相同
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染
  版本号按分工由主线在合并时加一（两条链并行，避免撞号）；表已重读为 `mmdm.api/9`（120 条算子 / 65 visible），包内 PYTHON-API 由 `--api-json` 渲染 0 问题。没有入库的渲染物要改。

## Comments

### 做了什么

- `src/operators/ik_writes.cpp`（改）：`ik_takeover` 的实现、答复写入器与注册一起删（`frame_taken_over` / `write_takeover_data`）。新增 `ik_key`：`chain` / `frame` 必填，`driven` 可选，`model` 可选。写了 `driven` 就写这条链这一帧的 IK 轨；没写就保留这一帧现在显示的值。要写的状态与这一帧已显示的状态相同，答复 `no_op`，交回同一份编辑数据（不落成、不压撤销格）。参数表按"至多可写的格列在一张表里、调用至少命名其中一格"来写：`kTheIkKeyCells`、它的规则与答复都读这张表，11 票加 `goal` / `pole` 时只往这张表和读/写那一半里加，不翻参数表。答复的格：`model` / `model_name` / `chain` / `constraint` / `frame` / `driven`（这一帧现在显示的状态）/ `switch_bone` / `written` 或 `no_op`。
- `src/eval/ik_chains.{h,cpp}`（改）：`ik_resolve_chain()` 与 `ik_chains_of()` 并排——先按 `chains[].name` 精确匹配，一个名字命中多条链时用 `chains[].constraint` 消歧；一个都不命中或仍然打平时点名拒绝并列出可说的名字。`ik_switch_bone_name(const IkConstraint &)` 是"这条链的开关记在哪根骨上"的唯一一处：派生链是 IK 骨（`goal_bone_name`），合成链是末端骨（`end_name`，也就是计划里那个 wrist）。`ik_chains_of()` 的派生半改读它，于是读、写、求解读的是同一个名字。
- `src/eval/ik_apply.cpp`（改）：票面点出的风险在这里解决。原来那段 `a_switch_can_be_off` 只在末端骨本身带 PMX IK 时才读 IK 轨，合成的链于是永远算开；现在解 source=kController 的每一条约束都读"这条链的开关骨"在动作 IK 轨上的记录（`ik_switches_at` 是唯一读法，没有记录就是开），关着就记 `switched_off` 并跳过这一条。开关只有一个来源：ik 轨；没有第二个"有键=被驱动"的判据。`ik_apply.h` 的那句注释随之改写。
- `src/operators/derived_store.{h,cpp}`（改）：新自由函数 `chains_planned_for(const ModelAsset &)`——派生存储那一格的唯一读门：命中就给计划，没有就现场算并放进格子里，带 `hit` / `builds` 与算不出来的理由。`ik_chains` 与 `ik_key` 都走它，两份答复不会各说一套拒绝语。
- `src/operators/ik_chains_family.cpp`（改）：改用 `chains_planned_for()`，行为与 `hit` / `builds` 逐格不变；读数的其余部分一个字节没动。
- `src/operators/gizmo_machine.h` / `src/operators/gizmo_takeover.cpp`（删声明 / 删文件）：`TakeoverSubject` / `TakeoverRequest` / `TakeoverStep`、`takeover_subject_of()`、`frame_is_taken_over()` 全删。核过调用者：`takeover_subject_of` 今天没有任何调用者（票面说的死码），`frame_is_taken_over` 只有 `ik_takeover` 一个调用者；`src/gui` 的手势路径一处都没调它们，所以没有活的调用者要改道。
- `src/eval/ik_takeover.{h,cpp}`（删）、`src/eval/motion_edit.h`（去掉那个 include）：整个 `ik_takeover_resolve_subject` / `ik_takeover_ik_off_message` 随算子一起消失。
- `src/operators/ik_writes.h`（新）/ `src/operators/gesture_writes.h` / `src/operators/families.cpp` / `src/gui/operator_table.cpp`（改）：注册钩子改名 `register_takeover_writes()` -> `register_ik_writes()`，两张注册清单各改一行；`gesture_writes.h` 里那句"two rules ... one frame taken over"随之改成"three write doors"。
- `src/operators/edit_writes.cpp`（改）：拒绝语里指向 `build_ik_graph + ik_takeover + collapse_controllers` 的三步流程删掉，改成"用 `ik_key(chain, frame, driven=false)` 把这条链这一帧的 IK 关掉，再写这个键"。
- `docs/glossary/scene-editing.md`（改一句）："接管不另记账——…就是…有没有那个控制器的键"这一句在 09 之后是反的，改成"一条链在某一帧驱不驱动，账记在动作自己的 IK 轨里；那条轨上没有记录就是开"。

### 判据在哪

模块 `tests/test_92_the_switch_drives_a_chain.py`，六条用例，一台无窗口宿主，一段脚本一次跑完（两条资产：`single-leg-ik.pmx` + `ik-toggle-off.vmd` 验自带链的开关与撤销/骨键，`arms-without-ik.pmx` + 自己的动作 + `build_controllers` + `set_controller_value` 验合成链的"关得掉"）：

- `test_a_chain_that_was_off_is_driven_after_the_write`：帧 0 上那份动作把这条腿 IK 关着（`ik_chains.driven=false`）；写 `driven=true` 之后答复说 `driven=true` / `written=true`，同一帧的 `ik_chains` 也说 `driven=true`。
- `test_writing_the_same_state_again_is_a_no_op`：再写一次得到 `no_op`（没有 `written`），`state.edit_identity` 逐字节不变，`undo_depth` / `undo_cursor` 不动，紧跟的 `push_checkpoint` 说不成一格，落盘工程的骨键与 IK 段还是那一份。
- `test_switching_the_switch_off_stops_the_solve_in_both_previews`：合成链开着时 `derived_store.ik_half` 是 `solved=1 / switched_off=0`；写 `driven=false` 之后 `solved=0 / switched_off=1`，`ik_chains` 说不驱动；再开回来又解。`export` 与 `real-time` 两种预览各跑一遍，四个计数逐格相同。
- `test_one_call_is_one_undo_step`：先压一格"setup"再写开关再压一格"switch"（深度 +1），`undo` 之后 `ik_chains.driven` 回到 false，`edit_identity` 与写之前那一格逐字节相同。
- `test_only_the_switch_moved_not_one_bone_key`：写前写后各存一份工程，`scene.models[0].motion.bone_tracks` 两个 JSON 逐字节相同，而 `ik_tracks` 不同。
- `test_the_takeover_name_is_gone`：`--api-json` 的表里没有 `ik_takeover`、有 `ik_key`；Python 侧调它得到的拒绝与"一个从不存在的名字"是同一类、同一个退出码（表里声明的 `UnknownOperator` 那一条）；命令行里 `mmdm ik_takeover` 与 `mmdm a_name_no_build_ever_had` 同一个退出码（都是"没有这个名字"），而仍然活着的 `mmdm ik_key` 才是 3（"这个名字是算子，不是命令行动作"）。

命令与读数（原样贴 counts 那一行）：

```
$ mise run test --tier fast --pattern 'test_92_*' -j 7
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T080655Z-pattern-j7.txt

$ mise run test --tier fast -j 7
counts: cases=180 passed=180 failed=0 errored=0 skipped=0 unknown=0 => green
读数文件：build/test-results/20261121T080633Z-fast-j7.txt

$ mise run lint
[lint] 65 backend call(s) under src/gui/qml, all of them callable

$ build/mmdm_gui.exe --api-json   (Qt 在 PATH)
schema mmdm.api/9, 120 条算子 / 65 visible, ik_key 在、ik_takeover 不在
$ python tools/api_doc.py 那一套渲染 api-gui.json：problems 0
```

判据只在 Python API 接缝上：不读 `src/` 文本、不读时钟、不用 sleep、不钉散文句子、不钉链有几条；"骨键逐字节相同"读的是 `save_project` 落盘的那一段，不是实现里的字段。

### 越界与跨票

- 我碰了 `src/operators/gesture_writes.h`：它属于 01-07 那条链的文件清单。只删了一行 `register_takeover_writes()` 声明、改了一句注释（"five write doors … two rules" -> "three write doors"）。不改的话会留下一个没有定义的声明和一段说"one frame taken over"的散文，正是票面要求删掉的东西；另一条链的工作树当时没有改过这个文件，冲突面是两行。若合并时撞上，取"删掉 takeover 那两行、保留他们的改动"。
- `edit_writes.cpp` 也有一行被另一条链动过（`motion_set_camera_key` 那一块），我改的是 287 行附近另一处的拒绝语，两处不相邻。
- ADR 0008（`docs/adr/0008-controllers-the-graph-and-takeover.md`）与它的 summary 行还在讲"转换只建约束，动过的帧才改由 IK 驱动""有键=被驱动"。09 之后那条判据没有了；ADR 是决定记录，按 `docs/agents/domain.md` 的做法把它点名留在这里，不在本票里静默改写（13 号票把图搬出编辑数据时应当一并处置它）。
- 退出码 3 的口径：这个构建里"没有这个名字"在 Python 侧是 `UnknownOperator` 那一类（表里声明的退出码是 2），3 只出现在"这个名字是算子、不是命令行动作"那条路上。判据因此把"被删的名字与一个从不存在的名字分不开"作为主语，并用 `mmdm ik_key` 的 3 把那条路也钉住；如果主线要的是字面上的 3，那是 CLI 的 `no_such_command` 与 `an_operator_is_not_a_command` 两条路的语义问题，不在这张票里改。
- 自己拍的地方：开关骨沿用 08 的定义（派生=IK 骨，合成=末端骨/wrist），求解与写入都读它；`ik_key` 的 `frame` 允许写到动作现有末帧之外（与骨键同一档 `frame_refused`，键写下去就把动作的跨度顶出去），没有照 `ik_takeover` 那样拒绝超过 `max_frame` 的帧；`ik_key` 的答复不重复目标的键表（那是 `ik_chains` 的读数），只答这一帧的开关与它住在哪；`driven` 只是"这一帧这条链"的状态，不碰任何骨键（判据六）。
- 剩余风险：合成链的开关写在 wrist 的 IK 轨上（MMD 对非 IK 骨的 0x20 记录是否原样对待，属于 6.7 第二条要在真实 MMD 上验的那一次，不在这张票）；`ik_resolve_chain` 只认名字/约束名、不认下标（08 定的寻址就是名字），脚本要列名字得先读一次 `ik_chains`；`chains_planned_for()` 仍是按资产身份缓存，13 号票把图搬走之后它应当是唯一的链来源。
- 没有动 `MMDM_API_VERSION`；没有碰 01-07 清单里的其余文件（`digest_family` / `camera_family` / `gesture_writes.cpp` / `record_writes` / `view_writes` / `loaders_family` / `interface_viewport` / `interface_time`）。
