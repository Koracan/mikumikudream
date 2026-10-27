# 09: 时间轴那几格派生量跟着当前模型

**What to build:** 动作末尾、真实最大键帧、编辑之后的重算、摘要与工程证据，全部按当前模型回答，不再写死第一个。切换当前模型时这些读数跟着换。

**Blocked by:** 05

**Status:** resolved

- [x] 一份两模型工程：切到第二个模型，动作末尾是它自己的最大帧（两个模型的最大帧不同，读数能分辨）
- [ ] 在第二个模型末尾之外落一个键：动作末尾跟着长，第一个模型的末尾不动（本产品不可达：写回缝按名拒绝落在 `[0, motion.max_frame]` 之外的帧，末尾只会停住或变短；判的是可达的两半，扩展跨度另立票）
- [x] 撤销之后两格都回到原值
- [x] 摘要与工程证据里报的模型身份是当前模型
- [x] 单个模型时与今天逐格相同

## 今天的样子

`motion_end()` = `scene_.models[0].motion.max_frame`（`src/session/timeline.h:568`）；`true_max_key_frame` 只扫第一个模型的骨/形态/IK 轨，`refresh_after_edit` 只写回第一个模型的 max_frame（`src/session/timeline_edit.cpp:234-245,259,269`）；日志与 meta 只谈第一个模型（`src/session/timeline.cpp:325-328,390-392,406,413,422-425`）。

## 判不了什么

- 两个模型键域不同时"时间轴该显示谁的范围"是一个口径问题，本票按当前模型回答；跨模型并集不在这一批。

## Comments

### 做了什么

派生量按当前模型回答，当前模型仍是 `GizmoSelection::model` 那一格——会话不另存一格，调用者把它当参数
传进来：

- `TimelineSession::motion_end(model)`（动作末尾）、`true_max_key_frame(model)`（真实最大键帧）、
  `recompute_the_range(model, why)`（编辑之后 / 换模型之后的唯一重算点：把这一份的 `motion.max_frame` 与
  `Scene::timeline.end` 都按「这一份自己的键 + 场景相机轨」写回，清帧缓存、把世界标脏）、
  `follow_the_current_model(model)`（换模型：重算 + 游标若落在新的 live range 之外就停在它的末尾）、
  `undo(model)`/`redo(model)`（`UndoOutcome.landed_model` 说这一步之后该按哪一个模型回答）、
  `project_evidence(model)`、`save_project(path, evidence, model)`（动作来源与键数都是当前模型那一份的）。
- 换模型发生在 `GizmoSession` 的 select 那一处：模型真的换了才调 `follow_the_current_model`；撤销一次
  追加之后 `stand_on_the_model(landed_model)` 把当前模型那一格落回还在的那一个。
- 调用面（`app_session*`、`gizmo_session*`、`timeline_run`）全部改成传 `current_model()` /
  `model_index()`；`timeline_dump` 与装载那一刻站的是「新的选择落在它上面的那一个」
  （`timeline.cpp` 里叫 `kTheModelTheSessionIsBornOn`，`timeline_run.cpp` / `app_session_load.cpp` 用
  `GizmoSelection{}.model`）。
- 读数：`state.end_frame`（= `Scene::timeline.end`）与每条答案自带的 `state` 块（`model_index` /
  `model_reference` / `model_name` / `instances`）现在都按当前模型；`save_project` 的答案自己点名的
  reference 是当前模型那一段。`instances` / `model_index` 两格是 08 落下的（复用的，不另立）。

### 判据在哪

新模块 `tests/test_259_the_timeline_derived_quantities_follow_the_current_model.py`（6 例，全绿），登记在
`tests/window_ledger.py` 的 `WINDOWLESS_HOST_MODULES`。样机：`collision-pair.pmx` 们 +
`two-key-attribution.vmd`；两模型工程由产品自己存的一份单模型工程复制 `scene.models` 那一段造出来，
再在这份输入文档上把第二份动作接到 40/50/60 三帧（第一份 `30`、第二份 `60`，期望值由本模块从 VMD 字节与
这份输入文档自己算）。

1. 切到第二个模型：`end_frame` 从 30 变成它自己的 60，切回来又变回 30——
   `test_the_motion_end_follows_the_current_model`。
2. 在第一个模型末尾之外、第二个模型自己的跨度之内（45）落一个键：两格都不动、第一个模型那一段逐字节
   没变、它自己的最大键帧仍是 30——`test_a_key_past_the_first_models_end_moves_neither_end`。
3. 编辑之后的重算：删掉第二个模型末尾那一个键（写回缝那条 `motion_delete_key`），`end_frame` 从 60 缩到
   它自己的下一档 50，第一个模型那一段没变；撤销之后两格都回原值，存盘字节与删除前逐字节相同——
   `test_deleting_the_second_models_last_key_recomputes_that_end_only`。
4. 摘要与工程证据：动完那一手之后答案自带的 `state` 块报 `model_index=1` / `model_reference` /
   `model_name` / `instances=2` 与 `end_frame=60`，`save_project` 的答案点名的是第二份的 reference——
   `test_the_answers_state_block_and_the_saved_evidence_name_the_current_model`。
5. 单个模型：30 → 删掉末尾那个键 → 0 → 撤销 → 30，`model_index=0`、`instances=1`——
   `test_one_model_reads_and_recomputes_the_same_cells_as_before`（这条是正控，红的两次里它都绿）。
6. 反证臂 `test_a_doctored_reading_is_caught`：把 `end_frame` 改回第一个模型的值，判据红。

### 先红后绿

红的两次都是同一句命令（改源码之后先 `mise run build`）：

```
mise run test --no-build --pattern test_259_the_timeline_derived_quantities_follow_the_current_model -j 3
```

一、基线（08 已落，09 之前）——判什么：切到第二个模型之后动作末尾与「答案报的模型身份」；期望：第二份
自己的 60；实际拿到：一直是第一个模型的 30：

```
[RESULT] passed 1, failed 5, errored 0, skipped 0, unknown 0
[FAIL] ...test_a_doctored_reading_is_caught: AssertionError: 30 != 60 : the state reading reports end_frame=30, and the second model's own largest key frame is 60: {...model_index: 1, ...}
[FAIL] ...test_a_key_past_the_first_models_end_moves_neither_end: AssertionError: 30 != 60 : the state reading reports end_frame=30, ...
[FAIL] ...test_deleting_the_second_models_last_key_recomputes_that_end_only: AssertionError: 30 != 60 : the state reading reports end_frame=30, ...
[FAIL] ...test_the_answers_state_block_and_the_saved_evidence_name_the_current_model: AssertionError: 30 != 60 : the state reading reports end_frame=30, ...
[FAIL] ...test_the_motion_end_follows_the_current_model: AssertionError: 30 != 60 : the state reading reports end_frame=30, ...
counts: cases=6 passed=1 failed=5 errored=0 skipped=0 unknown=0 => not green
```

二、产品级反证 A（把这几格钉回第一个模型：`motion_end` 与 `recompute_the_range` 忽略传进来的下标）——
判什么：切模型时这些读数跟着换；期望：`end_frame=60`；实际拿到：两个模型的读数一样，永远是 30：

```
[RESULT] passed 1, failed 5, errored 0, skipped 0, unknown 0
[FAIL] ...test_a_doctored_reading_is_caught: AssertionError: 30 != 60 : the state reading reports end_frame=30, and the second model's own largest key frame is 60
[FAIL] ...test_a_key_past_the_first_models_end_moves_neither_end: AssertionError: 30 != 60 : ...
[FAIL] ...test_deleting_the_second_models_last_key_recomputes_that_end_only: AssertionError: 30 != 60 : ...
[FAIL] ...test_the_answers_state_block_and_the_saved_evidence_name_the_current_model: AssertionError: 30 != 60 : ...
[FAIL] ...test_the_motion_end_follows_the_current_model: AssertionError: 30 != 60 : ...
counts: cases=6 passed=1 failed=5 errored=0 skipped=0 unknown=0 => not green
```

三、产品级反证 B（把 `model_reference` 那一格钉回第一个模型，其余不动）——判什么：摘要与工程证据里报的
模型身份是当前模型；期望：第二份的 reference；实际拿到：第一份的：

```
[RESULT] passed 5, failed 1, errored 0, skipped 0, unknown 0
[FAIL] ...test_the_answers_state_block_and_the_saved_evidence_name_the_current_model: AssertionError: ?                                         ++
counts: cases=6 passed=5 failed=1 errored=0 skipped=0 unknown=0 => not green
```

四、绿（修好之后，同一句命令）：

```
[RESULT] passed 6, failed 0, errored 0, skipped 0, unknown 0
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
```

相邻面窄跑：`test_248`/`test_253` 与 08 的模块一起 32/32 绿；`test_15_timeline`/`test_16_selection`/
`test_17_undo`/`test_20_project_file`/`test_32_motion_edit`/`test_33_write_back`/`test_102`/`test_105`/
`test_112`/`test_114`/`test_119`/`test_124`/`test_125`/`test_126` = 109/109 绿；`test_190`/`test_192`/
`test_197`/`test_200`/`test_201`/`test_203`/`test_110`/`test_117` = 62/62 绿。

### 判不了什么

- 「在第二个模型末尾之外落一个键，动作末尾跟着长」在本产品里**不可达**：写入的那道缝
  （`motion_set_key` / `motion_delete_key` / `set_controller_value` / `ik_takeover` 共读的那一处）按名
  拒绝落在这一份动作 `[0, motion.max_frame]` 之外的帧（"extending a motion's span is a separate
  operation -- nothing was written"），而 `max_frame` 恒等于这一份动作自己的最大键帧（或者它 + 场景相机轨，
  于是只会更大），所以没有任何一条产品入口能把一个键写到末尾之外，末尾只可能停住或变短。可达的方向只有
  变短：本模块把这一条判成它可达的两半（第二条：末尾之外、跨度之内落一个键，两格都不动；第三条：删掉末尾
  那一个键之后的重算）。要让「跟着长」可判，先要有一条扩展动作跨度的产品入口——那是另一笔账。
- 「时间轴该显示谁的范围」是一个口径问题：本票按当前模型回答；跨模型并集不在这一批。
- 相机轨是场景的一份（不是每个模型一份）：本模块的两模型工程里没有相机键，判的就是「这一份动作自己的
  末尾」；「相机关键帧跟着当前模型」这一条不成立，也不在本模块。
- 导出（`export_baked_vmd` / `write_motion_bytes`）仍按会话打开时那一个模型回答：05 把「哪一份是会话的
  模型文件」这一格留给了另一次改动，09 只说派生量，不动交付面。
- 行身份还没有模型维度（票 06）：两模型会话里点行 / 删除走的是第一个模型的键行，所以第三条的删除用的是
  写回缝那条算子（`motion_delete_key`，它读当前模型），不是行 + 删除。06 落地之后这一条可以改回 UI 那条路。

### 越界与跨票

- 改了这些既有文件：`src/session/timeline.h`、`timeline_edit.cpp`、`timeline.cpp`、`timeline_run.cpp`、
  `app_session_edit.cpp`、`app_session_keys.cpp`、`app_session_load.cpp`、`gizmo_session.h`、
  `gizmo_session.cpp`、`gizmo_session_ops.cpp`、`gizmo_session_controllers.cpp`、`gizmo_run.cpp` 与
  `tests/window_ledger.py`（宿主分布表）。
- 换了签名：`motion_end` / `refresh_after_edit` / `undo` / `redo` / `project_evidence` / `save_project` /
  `shrink_last_frame_keys` 都要一个模型下标；会话自己不存这一格，所以「当前模型只写一处」仍然成立。
- 票 06（行身份的模型维度）与票 10（约束图跟着当前模型）仍各自独立：09 没有动行身份，也没有动图与模型的
  绑定。

### 与主干合流之后（41e5cc08）

主干落了 06/07/10/11/12/14 两批（行身份的模型维度、候选姿态的模型维度、图按模型各一格、装配每模型一格
几何、形态写入纵切）。合流时八处冲突的判法是两边的新事实都留着：`EditDeltaKind` 同时有 `MorphKey` 与
`ModelAppend`，`EditDelta` 同时有 `morph` 与 `model_append`；`undo` / `redo` / `refresh_after_edit` /
`motion_end` / `project_evidence` 收一个模型下标（两边都这么改了，只有 `save_project` 的参数顺序取主干
的 `(path, model, evidence)`）；`fill_project_document` 既写「当前模型那一格图」也按每一份自己的来源写
reference。换模型那一处要同时做两件事：`derive_the_ik_graph_for(model)`（10 的：图与动作第一次见面）与
`follow_the_current_model(model)`（本票的：几格派生量重算）。

合流之后判据 `test_261_the_assembly_keeps_one_geometry_slot_per_model`（11 的「交替切模型不该再蒙一次」）
先红：我把「重算派生量」写成了「连帧缓存与世界一起作废」，换模型于是把两格几何又蒙了一遍
（`round 4 skinned 2 instance(s) while nothing about the pose changed`）。判法照 11 的读数走——换模型不是一次
编辑：动作数据一个字节没变，所以 `follow_the_current_model` 只重算数字（这一份动作的末尾、live range），
不清帧缓存、不动编辑版本；只有 live range 真的换了跨度时才把世界那一路标脏（它的输入换了）。
`refresh_after_edit`（编辑之后）照旧整片作废。修完 261 与 259 一起 13/13 绿。

合流之后的窄跑：本票与 08 的模块 + 248/253/15/17_undo/20_project_file/256/257/260/261 = 93/93 绿；
249/250/252/254/255/262/240/241/243/244/245 = 137/137 绿；16_selection/32/33/102/105/112/114/119/124/125/126
= 78/78 绿；190/192/197/200/201/203/110/117/108/118/199 = 68/68 绿。
