# 07c2 报告：要手势的五条搬进算子层

分支 `stageii/07c2-the-gesture-writes`，基线 `cca39cf3`。六个提交，一次一个概念：

- `c3530dcb` 三条数值写：`edit_pose`、`edit_camera`、`edit_morph`。
- `3ac9fdda` 机器已经带着的两条规则：`ik_takeover`、`collapse_controllers`。
- `edc624b6` 器械：`probe_the_edit_writes` 搬进自己那一份（主文件回到 1500 行以内）。
- `527f3b3c` 器械：第十五个探针 `probe_the_gesture_writes`。
- `8bdcf456` 五条共用一个族头，参数说明只拼一次；键本来就一样时答案照实说。
- 这一笔：本文件、`progress.md` 的进度表、`spec.md` 的两行。

射程只做接线：门 → 机器（或写门）→ 答案。判定一处都没有重写，五条所有拒绝文案都照旧树，参数表逐字照 `--api-json`。

## 一、五条的写面（按旧树实际写了几份值）

| 算子 | 返回类型 | 写面 | 依据（旧树） |
| --- | --- | --- | --- |
| `edit_pose` | `AnswerWith<EditData, View>` | 编辑数据 + 视图 | `operators/edit_actions.cpp:519` 落笔先把候选交还（`clear_gesture_override`），`:631` 预览写候选 |
| `edit_camera` | `AnswerWith<EditData, View>` | 编辑数据 + 视图 | 同文件 `:410` 落笔清候选，`:376` 预览写候选 |
| `edit_morph` | `AnswerWith<EditData, View>` | 编辑数据 + 视图 | `operators/session_actions.cpp:235` 落笔清候选，`:278` 预览写候选 |
| `ik_takeover` | `AnswerWith<EditData>` | 只有编辑数据 | `operators/ik_takeover_operator.cpp:76-116` 只经 `apply_bone_key_edit` 写一根骨键，视图一格不碰 |
| `collapse_controllers` | `AnswerWith<EditData>` | 只有编辑数据 | `operators/session_actions.cpp:23-79` 只落一份编辑数据（折叠在 `timeline_collapse` 里读、写、重放） |

票面表把 `edit_camera` 与 `edit_morph` 记成"只有编辑数据"；按"照旧树实际写了几份值"这一条量下去，两条都是两格，理由就在上面那四个行号里：它们的落笔都先把候选交还，预览都写候选。旧声明表这一次没有说谎——`--api-json` 今天给这三条的写面就是 `["document","view"]`（记录：`./build/mmdm.exe --api-json`）。所以这里是票面的表少了一格，不是旧树多写了一份。

器械从注册表读出来的五行（`probe_the_gesture_writes` 第 1 步）：

```
face name=edit_pose document=yes view=yes history=no
face name=edit_camera document=yes view=yes history=no
face name=edit_morph document=yes view=yes history=no
face name=ik_takeover document=yes view=no history=no
face name=collapse_controllers document=yes view=no history=no
```

## 二、接线：每一扇门借的是哪一处

五条都是纯四形参（参数、三份 `const` 值），没有一条碰 `State`。

| 算子 | 借的门 | 借的判定 |
| --- | --- | --- |
| `edit_pose` | `the_bone_key_written`（`edit_writes_internal.h`，`motion_set_key` 那一处骨键写门） | 骨键三件事（名字、帧、骨自己写下的 IK）只写一处；本票没有第二份 |
| `edit_camera` | `the_camera_key_written`（`motion_set_camera_key`） | 整帧取景、线性曲线、视场角取整、同帧整键替换，都是那一扇门已有的规矩 |
| `edit_morph` | `the_morph_key_set`（`motion_set_morph_key`） | 同上；权重按调用者给的那一串原样传下去，没有一次精度损失 |
| `edit_pose`（预览）、`edit_camera`（预览） | `gizmo_detail::the_pose_before_write_back` / `the_scene_camera_at` | 这一帧的键空间姿态、这一帧的取景（候选盖在镜头轨上）都与拖动手势读同一处 |
| `edit_pose` 的旋转 | `session::the_gesture_applies_to` + `project_onto_the_fixed_axis` | 骨自己写下的那一根轴：预览与落笔读同一处，看见的就是写下去的 |
| `ik_takeover` | `GizmoMachine::the_frame_is_taken_over` | 哪条链、这一帧 IK 开没开、控制器键怎么写，全是 09b 搬过来的那一份 |
| `collapse_controllers` | `GizmoMachine::the_controllers_are_collapsed` | 驱动帧、影子值、重放自证、控制器键一起丢，全在机器里 |

两条规矩因此没有第二个地方：一串骨键怎么写只有一处，一串镜头键怎么写只有一处，抢占与折叠怎么判只有一处。`edit_pose` 落笔失败时答案里的拒绝词开头是 `motion_set_key: ...`——旧树那一条也是这么拼的（`apply_edit_request` 把写回缝那一条算子的判词原样交回去）。

## 三、纯度：五条各一行

```cpp
static_assert(!touches_the_state_of_the_implementation<PoseComponentWrite>);
static_assert(!touches_the_state_of_the_implementation<CameraNumberWrite>);
static_assert(!touches_the_state_of_the_implementation<MorphWeightWrite>);
static_assert(!touches_the_state_of_the_implementation<TakeoverWrite>);
static_assert(!touches_the_state_of_the_implementation<FoldWrite>);
```

写面同形，五条各一行，写在实现旁边：`Writes{true,true,false}` 三条、`Writes{true,false,false}` 两条。读派生存储不算碰状态：模型文件解析过的骨架、约束图的解析、这一帧的姿态都在存储里，删掉存储答案一个字节都不变。

## 四、器械：第十五个探针 `probe_the_gesture_writes`

自己一台 `SessionHost`：`new_project` → `open_session(start=0,end=30)` → `add_model(assets/fixtures/chain-hang.pmx)`（只用仓库追踪的资产）。为了让两条规则读得成，探针自己开了**一扇 Internal 门** `instrument_set_up_the_controllers`：把一张约束图与一条控制器轨道写进那一份值（`write_the_graph` + `write_a_controller_key`，两处都是产品写门）。理由是 `build_controllers` / `build_ik_graph` 还是 07c1 的活，而"有控制器时成功一次"必须真有一张图。图文本由探针在内存里拼（`ik_constraint_graph_to_text`），链从骨架自己的父指针走出来，没有一处抄样本的 CJK 名字。

机读行（整趟，`./build/shadow_tree_runs.exe`，从 worktree 根跑）：

```
probe=gesture-writes host=new view_identity=16b229... edit_identity=dd3072... history_cell=dd3072... models=0 depth=0 cursor=0
step=5 gesture when=standing models=1 model=#1 bone=0 morphs=1
step=7 gesture when=refused-edit_pose-no-bone refused=yes says-no-bone=yes edit_same=yes view_same=yes refusal="change number (px = 1.5): NO BONE IS SELECTED YET - on which bone should this number be written? (click a bone in the viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)"
step=10 gesture when=refused-edit_pose-component refused=yes says-not-a-component=yes edit_same=yes refusal="change number (not_a_component = 1.5): that is not a pose component (only px / py / pz / rx / ry / rz / rw)"
step=14 gesture when=dragged begun=yes moved=yes ended=yes dragging=no candidate_bones=1
step=17 gesture when=edit_pose ok=yes edit_moved=yes view_moved=yes history_still=yes back=yes candidate_after=0
step=19 gesture when=edit_camera-preview ok=yes edit_same=yes view_moved=yes
step=22 gesture when=edit_camera ok=yes edit_moved=yes view_moved=yes history_still=yes back=yes candidate_after=0
step=24 gesture when=edit_morph-preview ok=yes edit_same=yes view_moved=yes
step=27 gesture when=edit_morph ok=yes edit_moved=yes view_moved=yes history_still=yes back=yes candidate_after=0
step=29 gesture when=refused-ik_takeover refused=yes says-no-graph=yes edit_same=yes refusal="ik_takeover: this model carries NO constraint graph: the graph is the model's own edit data (its text), and the parsed graph is what reading that text gives. Derive one with build_ik_graph and hand it to the session; refusing instead of pretending the frame was taken over"
step=31 gesture when=refused-collapse_controllers refused=yes says-no-graph=yes edit_same=yes refusal="collapse_controllers: this session holds no constraint graph for model 0 (build_controllers or build_ik_graph first), so no controller drives any chain - nothing was written"
step=34 gesture when=leg standing models=2 model=#2 ik_bone=5 name=左足ＩＫ
step=38 gesture when=ik_takeover ok=yes edit_moved=yes view_still=yes history_still=yes back=yes refusal=""
step=40 gesture when=controllers-set-up ok=yes rest=(0, 0.599999905, 0)
step=43 gesture when=collapse_controllers ok=yes changed=yes view_still=yes history_still=yes back=yes refusal=""
probe=gesture-writes done steps=43 failures=0
instrument done steps=293 failures=0
```

读法：

- **三条数值写的三格读数**（第 17、22、27 步）：`edit_moved=yes view_moved=yes history_still=yes`，`candidate_after=0`——编辑数据变了、视图变了（候选被清掉）、历史那一格没动。预览那两行（19、24）正好是另一半：`edit_same=yes view_moved=yes`，没有键、没有一步。
- **四条拒绝的原文**（第 7、10、29、31 步）：一条是"还没有选中骨"（拖动没开始，值一格没动），一条是"这不是一个姿态分量"，后两条是两条规则各自"这张图里没有东西可做"。四条都 `edit_same=yes`。
- **一次 undo 退回**（17/22/27/38/43 各有一行 `back=yes`）：每一步在自己那一趟之后 `undo`，编辑数据身份逐字回到这一步之前。`back` 读的是 undo 之后那份值的身份，不是"调用成功了吗"。
- 三条数值写是在一次**真拖动**之后落的：`instrument_begin/move/end_the_gesture` 三扇 09b 的门让视图握住一个候选（第 14 步 `candidate_bones=1`），落笔把它丢掉。
- 两条规则的成功面：`ik_takeover` 在 `single-leg-ik.pmx` 的 `左足ＩＫ` 上写下了那一帧的控制器键；`collapse_controllers` 在 chain-hang 上把 1 帧折成 7 个链键并丢掉 1 个控制器键（重放残差 `1.0e-05`）。

**chain-hang 没有 IK 骨**（7 根骨：全ての親 / アンカー / リンク0..4），所以"抓一根 IK 骨"这件事只能读在第二份样本上：探针为此把 `assets/fixtures/single-leg-ik.pmx` 加成第 1 个模型，再把选择站到它身上（`ik_takeover` 的主语是当前模型，与旧树 `ctx.read.active_model` 同义）。折叠那一半仍读 chain-hang，目标是一个**非骨控制器**（`chain-controller`），它的捕获位置就是链末端这一帧的世界位置——于是解算的残差为 0，重放逐字对得上。

## 五、与旧树的七处不同（各带理由）

1. **拒绝时两个格都原样交回。** 旧树三条数值写是"先清候选、再写键"，写失败时候选已经没了；新层一条拒绝就是"进来时那两份值"（`keep_both`），器械第 7、10 步的 `edit_same=yes view_same=yes` 就是这一条。这是值化带来的，不是规则变松：拒绝不许改动任何一格。
2. **`ik_takeover` 从死动词变成真动词。** 旧的 `ik_takeover_flag_scope_error` 有六支，其中 `--chain` 那一支说"这一条属于交互入口，命名一条链会静默忽略"——而 `--chain` 正是这条交互入口自己的参数，于是旧产品里每一次按名调用都被旗标规则拒掉（实测：`[FAIL] ik_takeover: --chain belongs to the INTERACTIVE entry ...`，见第七节）。另外五支（`model`/`motion`/`bindings`/`output`/`frames`/`goal`）点的参数旧表根本没声明，参数校验先一步按名拒绝（`operator 'ik_takeover' has no parameter --model`）。新层因此不挂 `rules_of_the_call`：`--chain` 被读了，那就是它的参数；其余的名字仍旧按名拒绝，句子来自参数校验那一条。
3. **`collapse_controllers` 的答案不再附录 `ik_graph` 读数。** 旧入口把那张图的读数拼在同一个答案后面（`the_answer(..., &reading)`），因为旧层没有独立的 `ik_graph` 算子读新层；这一层有（`rig_family` 的 `ik_graph`），抄一份就是第二个来源。
4. **答案里没有撤销深度与游标。** 新层的一次调用是一次作用域，深度由口在收尾时结算，答案不带这格账（06b/07b2 同一条）。旧句里的 "(undo stack depth N / cursor M)" 随之退场。
5. **`edit_camera` 的取景起点是"候选盖在镜头轨上"那一处。** 旧树预览与落笔都读 `scene_camera_only(frame)`，新层读 `gizmo_detail::the_scene_camera_at`——同一个语义（候选在这一帧就压过轨），一处实现。
6. **`collapse_controllers` 折失败时一份值都不交。** 旧树写一半失败会留下已写的骨键（"the bone keys already written stay in the data"），新层交回原值；09b 报告已经记过这一条，本票只是把它接到产品面上。
7. **`edit_pose` / `edit_camera` / `edit_morph` 的"没有当前模型"那一句是本层自己的。** 新层的"当前模型"是选择站的那一个（视图的一格），旧层是同名的一格会话账；两句都点名缺的是哪一样，行为相同。

## 六、文件与共用件

| 文件 | 行 | 是什么 |
| --- | ---: | --- |
| `src/operators_next/gesture_writes.h` | 20 | 族的唯一入口、五条的声明、参数说明的唯一拼法 |
| `src/operators_next/gesture_writes.cpp` | 427 | `edit_pose` / `edit_camera` / `edit_morph` 与它们的答案形状 |
| `src/operators_next/ik_writes.cpp` | 162 | `ik_takeover` / `collapse_controllers` |
| `tests/the_gesture_writes_probe.h` / `.cpp` | 7 / 496 | 第十五个探针与它那扇 Internal 门 |
| `tests/the_edit_writes_probe.h` / `.cpp` | 7 / 304 | 第十二个探针搬出来之后的自己一份 |
| `tests/the_shadow_tree_runs.cpp` | 1375 | 拆开之前是 1651 行 |
| `src/host_next/CMakeLists.txt` | +2 行 | 两支新探针源文件 |

**共用文件零改动**：`values.h`、`reading_text.h`、`derived_store.h`、`answer.h` 一行未动。五条用的都是已经存在的读法（`the_current_model`、`the_model_a_call_names`、`the_model_cell`、`the_pose_before_write_back`、`the_scene_camera_at`），没有一处为它们新开接口。

**器械的分份**：主文件在基线是 1651 行（12 号探针进来之后），已经越了 1500 那条线。这一票把它拆到 1375 行——`probe_the_edit_writes` 与它那两个 helper 搬进 `tests/the_edit_writes_probe.cpp`，它自己那一扇视图写者跟着搬，并在新份里注册。读数不变：拆之前 `instrument done steps=293 failures=0`，拆之后同一行（每一步的步号、每台探针的起止行都逐字相同）。这不是本票的射程，是硬约束——不改这一处，"别让任何一份超过 1500 行"就没有第二次机会。

## 七、旧产品那两处"死动词"的实测（本票的输入）

`./build/mmdm.exe python`（跑的是旧树）对五条各叫一次的原文：

```
ik_takeover {'chain': 'x', 'frame': '0'} -> FlagScopeError  [FAIL] ik_takeover: --chain belongs to the INTERACTIVE entry (one grabbed controller on one frame), and this is it: naming one chain here would be silently ignored, so this refuses instead
ik_takeover {'chain': 'x', 'frame': '0', 'model': '#1'} -> InvalidParamsError  [FAIL] operator 'ik_takeover' has no parameter --model
collapse_controllers {'model': '#1'} -> ContextRefusedError  [FAIL] collapse_controllers: this session holds no constraint graph for model 0 (build_controllers or build_ik_graph first), so no controller drives any chain - nothing was written
edit_pose {'component': 'px', 'value': '1'} (无模型) -> [FAIL] change number (px = 1): this scene holds no model - a pose component is a key of one model's motion, and there is no such key to write
edit_pose {'component': 'px', 'value': '1'} (有模型、无选中骨) -> [FAIL] change number (px = 1): NO BONE IS SELECTED YET - on which bone should this number be written? (click a bone in the viewport, or click a bone row in the structure view; the model row is the MODEL, not a bone)
edit_morph {'morph':'bogus'} -> [FAIL] hold morph weight ('bogus' = 0.5): model 0 (identity #1, name '鎖') carries no morph named 'bogus' (1 morph(s)) - a weight is keyed by a morph this model wrote down, and creating one is a separate operation; NOTHING was held and the undo stack did not move
```

## 八、注释（逐处理由）

新代码只在"看不出为什么必须这样"的地方写注释：

- `a_component_answer` / `a_component_refusal`：说清三条为什么答两格（落一个数、丢候选）。
- `the_candidate_dropped`：说清"没有候选时逐字节不动"是身份的算术，不是早退。
- `the_frame_the_number_lands_on`：面板上的数落在"会话站的那一帧"，这是三个入口共用的那一处。
- `the_model_under_the_selection`：没有模型时三个格全空、由调用者按自己的话拒绝。
- `the_projection_clause`：骨写了固定轴时那句话；不写就是不写。
- 三条实现的头注：各说"落笔借哪一扇门、预览写哪一格"，否则下一个人会就地拼一份。
- `the_framing_as_a_key` / `the_framing_text`：镜头键是整帧六个数的封装，一处分词。
- `the_names`：折叠答案里那两个名字清单，空的时候说 `(none)`。
- `ik_writes` 两处：`the_frame_taken_over` 说"控制器键就是这一帧由 IK 驱动"这条 MMD 语义；`the_controllers_folded` 说"一份值一起落地 = 一步撤销"。
- 器械：那扇 Internal 门说清为什么要它（`build_controllers` 还没有）；`the_chain_ending_at` 说清链从骨架的父指针走出来，不抄名字；`the_graph_text` 说清图是文档自己的格；`the_write_read_whole` 说清为什么要包一层作用域才读得到"历史那一格没动"。

注释里没有票号、没有 `docs/` 指针、没有 `.scratch` 路径；非 `.md` 没有 MarkDown；字符串字面量全英文；新写的三份 `.cpp` 里没有一处 CJK 字面量（器械读数里那些骨名是运行时从骨架里读出来的）。

## 九、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；本票碰过的五个 TU 逐份 touch 后重编，0 error、0 warning |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 2 | 五条注册 | 器械五行 `face name=...`，见第一节 |
| 2 | 写面 3 条 `Writes{true,true,false}` + 2 条 `Writes{true,false,false}` | 第二节、第三节 |
| 2 | 纯度 5 条 `static_assert` | 第三节 |
| 3 | `./build/shadow_tree_runs.exe`（worktree 根，树上没有 `.dsh/`） | exit 0，`probe=gesture-writes done steps=43 failures=0`，`instrument done steps=293 failures=0` |
| 4 | `git diff --numstat cca39cf3 -- src/session src/operators src/core src/gui src/cli src/control src/eval` | 零行（旧树一个字节没动） |
| 4 | `./build/mmdm.exe --api-json` | 73 条 |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859`、`d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`：与基线逐字相同 |
| 5 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，结果文件 `build/test-results/20261112T220303Z-fast-j4.txt`（`dirty=no`，exe-sha256 同基线；结果文件头里那个 `@` 是跑它的那一刻的树，此后只改过本文件） |
| 6 | 本文件、`progress.md`、`spec.md` 两行 | 64 / 9 |

`--api-json` 的 73 条照旧是旧树那一张表：新层还没接进产品（那是 10 号那一票），所以两个 exe 的 sha256 与基线同一条——这正是"旧树一行未动"的另一面。

## 十、下一票接点

- **07c1**（`build_controllers` / `build_ik_graph` / `camera_set_key`）：`edit_camera` 落笔借的是 `motion_set_camera_key` 这一扇门（它不是 `camera_set_key`，后者是"回车那一格"的入口）；两张图进来之后，本票探针那扇 Internal 门可以整扇删掉，两条规则的探针改叫产品自己的门。
- **06b**（`pick` / `render_display`）：没碰。
- **10**（前端搬家）：界面层的 `properties_field` 只把三个名字与它们的参数交给这三条算子；`gizmo_mouse` 的抢占与折叠两半交给另外两条。前端不再自己清候选——那是这三条的一部分。
- **09a2**（帧记事本）：三条数值写的落笔都会换一帧的画面，帧记录跟着键走，这一票没有替它写。
