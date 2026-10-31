# 05: 删除一份模型（可撤销）

**What to build:** 从场景里删掉一份模型实例——连同它的动作、约束图与形态权重；这一下是一次事务、可撤销；删到 0 份合法；当前模型接替的规则说清楚。

**Blocked by:** 03, 04

**Status:** resolved

- [x] 删掉中间一份：其余两份顺序不变、身份不变、各自的动作逐字节不变
- [x] 撤销之后逐字节回到删除前（动作、约束图、形态权重一起回来）
- [x] 撤销链不再认末位：删中间一份、再删一份、连着撤销两次，两份逐个回位
- [x] 删掉最后一份成功，会话仍在、工程可存可开
- [x] 删的是当前模型时，当前模型接替同下标（原来是后一个）；删的是最后一个就接前一个
- [x] 物理与装配跟着少一份：读数里模型数与刚体数同步变小
- [x] 反证：把"撤销只拿末位"那条留下，删中间一份之后的撤销必红

## 判不了什么

窗口上要不要先问一句"删掉这一份？"不在本票。

## Comments

### 做了什么

出场景的唯一落点：`TimelineSession::remove_the_model(model, taken, problem)`（`src/session/timeline_edit.cpp`）。它不认末位，认调用者点名的那个下标，越界按名拒绝；一次把三处行李一起拿走——实例本身（身份、动作、形态权重、变换）、`ik_graphs_` 里它那一格图、`project_.models` 里它那一段的 `reference` 与 `motion_source`。后两者与场景一起按同一个下标从各自的向量里抹掉，于是存下来的工程、每模型图槽与场景继续按同一个下标对齐：`fill_project_document` / `model_reference` 一个字都不用改。追加的撤销也走这一处（`taken` 传 nullptr，只抹不抄）。

撤销记录：`EditDeltaKind::ModelRemove` 追加在枚举末尾（既有记录的 kind 编号不漂），载荷是 `ModelRemoveDelta`（`src/operators/interaction_context.h`）：下标、`ModelInstance`、它在工程文件里那一段在不在与那两个字符串、它那一格图在不在与图文本 / 来源 / 来历。`AppSession::delete_model` 把它放进一次 `EditGesture("delete-model")`：一次手势、一个事务、一条撤销项；`edit_delta_text` 也点名这一笔的身份、键数与图字节。

撤销：`TimelineSession::restore_the_model(record)` 按记录里的下标插回（`taken` 里的实例、工程那一段、图槽）。动作的 `max_frame` 由它自己的键重算；身份回它自己那一个号，池的游标只取 max（删除不回收号，被删掉的号退休）；图经唯一写点 `set_ik_graph_text` 回来（照旧按骨名 + 骨数对账）。于是"删掉中间一份再撤销"回到逐字节相同的那份文档。

撤销/重做的落点（`redo_or_undo` 的 ModelRemove 分支）：撤销时站着的仍是同一个实例（它排在回来的那一份后面就跟着往后挪一格）；重做时与手势同一句接替规则——拿走的正是站着的那一份时由同下标那一份接替它（原来是后一个），拿走的是末位就由前一个接。手势那一侧（`AppSession::delete_model(model)`，`model` 留空或 None = 当前模型）：帧缓存与世界一起作废（`refresh_after_edit`，否则装配拿到的是删之前那一份求值结果），当前模型按上一句接替，0 份时选择会话不松开（撤销要能回来），"没有当前模型"仍旧只由 `current_model()` 那一处说。

算子：声明表 `delete_model(model)` 一行（`SessionDeclContext::Session`，动作，Visible），`session_rows.cpp` 的拒绝与运行两半、`SessionLibraryDoor` 的一条、`kDeleteModelRow`。一条真实的答案（删中间那一份、站在第一份上）：

```
delete_model: took model 1 (identity #2, reference '../../../assets/fixtures/single-leg-ik.pmx', name '左脚ＩＫ') out of the scene together with its motion (bone keys 1 / morph keys 1), its morph weights and its constraint graph (one graph); one gesture, one undo entry (undo stack depth 0 -> 1) puts it back at index 1 as it was; the scene now holds 2 model instance(s) and the current model is model 0 (identity #1, reference '../../../assets/fixtures/collision-pair.pmx') - the current model is still that same instance (it was not the one that was taken out)
```

删的是站着的那一份时，同一句的后半变成 `the current model is model 1 (identity #3, ...) - it took the index of the one that was taken out`（末位那一份是 `the last one was taken out, so the previous one is current`）。窗口菜单（`app_actions()`）没有加行。

### 判据在哪

新模块 `tests/test_279_a_model_can_be_taken_out.py`，9 例。样机用产品自己造：`timeline_dump --model collision-pair.pmx --motion collision-pair.vmd --profile stable --project-save` 出一份一模型工程，再在一台无窗口宿主上 `add_model single-leg-ik.pmx` / `add_model collision-pair.b.pmx`，并在中间那一份上落一条骨键（帧 3）、一条形态键（0.5）、由它自己的 PMX IK 派生一张图，存成三模型工程。于是中间那一份是唯一同时带动作、形态权重与约束图的那一份，另外两份的刚体数分别是 2 / 2，删掉第一份时刚体数从 4 落到 2。

- 一 → `test_taking_the_middle_one_out_leaves_the_other_two_in_order_byte_for_byte`：删掉中间一份之后，产品写下的两段与删之前的第一段、第三段逐字节相同（顺序、身份、各自的动作 / 图 / 变换都在那一段里），身份列表 `[1, 3]`；答案点名 #2、`2 model instance(s)` 与当前模型 #1。
- 二 → `test_undo_brings_the_motion_the_graph_and_the_morph_weights_back_byte_for_byte`：一次删除 + 一次撤销之后整份工程文件与删除前逐字节相同；回来那一段里 `ik_graph.present`、帧 3 的骨键、权重 0.5 的形态键都在。
- 三 → `test_the_undo_chain_does_not_assume_the_last_slot`：删中间、再删一份，撤销两次逐个回位（整份文件仍与删除前逐字节相同）；再重做两次，拿走的是记录里那两个身份（最后一次重做拿走的是 #1，留下的那一段是第三份的字节），不是当时排在末位的那一份。
- 四 → `test_deleting_down_to_zero_keeps_the_session_and_the_project_opens`：连删三次到 0：`has_session` 仍真、`instances` 0、`has_model` 假、`model_index` / `model_identity` 两格缺席；再删一次按名拒绝并说"0 model instance(s)"；写下的文件里 `scene.models` 是空数组，产品把它再打开时报 `instances=0`；撤销把最后一份原样带回来（#3）。
- 五 → `test_the_current_model_is_replaced_by_the_instance_that_took_its_index`：站着中间那一份删它 → 当前模型是同下标的 #3；站着末位删它 → 当前模型是前一个 #1。
- 五之二 → `test_taking_out_another_model_leaves_the_current_model_alone`：站着第一份删中间那一份 → 当前模型仍是 #1（下标不动）；站着第三份删排在前面的第一份 → 仍是 #3，只因前面的空位往前挪一格；撤销之后仍是 #3。
- 六 → `test_the_assembly_and_the_physics_lose_exactly_one_model`：会话自报的装配从 3 条实例变 2 条，活下来的两条仍指向它们原来那两份资产几何（`asset_geometry_id` 不变）；会话存下的工程再被产品打开时报 `instances` 3 → 2、`physics_bodies` 4 → 2（4 = 2 + 0 + 2，2 = 0 + 2，数字由 `tests/fixture_bytes.py` 自己解析三份 PMX 得到）。
- 七 → `test_an_index_this_scene_does_not_have_is_refused_and_changes_nothing`：`model=3` 与 `model="middle"` 都按名拒绝，读数其余各格与存下来的字节一个不动。
- 八 → `test_a_doctored_reading_is_caught`：改坏的模型数 / 当前模型身份 / 段序各判红一次。

### 先红后绿

红（本票的 src 改动还没有时：产品里根本没有这条算子；`git stash push -- src` 之后重建，同一个模块）:

```
mise run test --no-build --pattern 'test_279*' -j 4
[RESULT] passed 0, failed 9, errored 0, skipped 0, unknown 0
counts: cases=9 passed=0 failed=9 errored=0 skipped=0 unknown=0 => not green
[CASE] ...test_a_doctored_reading_is_caught status=fail reason=AssertionError: False is not true : taking a model out was refused ({'model': 1}): 'unknown operator: delete_model'
[CASE] ...test_an_index_this_scene_does_not_have_is_refused_and_changes_nothing status=fail reason=AssertionError: 'model 3' not found in 'unknown operator: delete_model' : the refusal does not name the index that was asked for: 'unknown operator: delete_model'
[CASE] ...test_deleting_down_to_zero_keeps_the_session_and_the_project_opens status=fail reason=AssertionError: False is not true : taking a model out was refused ({}): 'unknown operator: delete_model'
```

反证臂（产品里把"撤销只认末位"那条留下：撤销那一半把回来的那一份放到**末尾**，其余都已经是这一票的实现）:

```
mise run test --no-build --pattern 'test_279*' -j 4
[RESULT] passed 6, failed 3, errored 0, skipped 0, unknown 0
[FAIL] ...test_taking_out_another_model_leaves_the_current_model_alone: ?     ^
[FAIL] ...test_the_undo_chain_does_not_assume_the_last_slot: + [1, 3] : the first undo did not put the first model back at index 0
[FAIL] ...test_undo_brings_the_motion_the_graph_and_the_morph_weights_back_byte_for_byte: AssertionError: b'{\n[2420 chars]ty": 3,\n ...' != b'{\n[2420 chars]ty": 2,\n ...' : after one take-out and one undo the document is not the one before the take-out: 6681 -> 5642 bytes
counts: cases=9 passed=6 failed=3 errored=0 skipped=0 unknown=0 => not green
```

反方向的坏法也试过（出场景那一侧只拿末位，即把旧的 `remove_the_model` 原样留下）——那一次模块还是 8 例，凡是"拿走一份"的用例全红，只有"这个下标不存在"那一例照旧绿:

```
[RESULT] passed 1, failed 7, errored 0, skipped 0, unknown 0
[FAIL] ...test_the_undo_chain_does_not_assume_the_last_slot: AssertionError: False is not true : taking a model out was refused ({'model': 1}): 'delete_model: model 1 was refused:only the LAST model instance can be taken out (asked for model 1 of 3); nothing was done and the undo stack did not move'
counts: cases=8 passed=1 failed=7 errored=0 skipped=0 unknown=0 => not green
```

绿（还原之后同一条命令）:

```
mise run test --no-build --pattern 'test_279*' -j 4
[RESULT] passed 9, failed 0, errored 0, skipped 0, unknown 0
counts: cases=9 passed=9 failed=0 errored=0 skipped=0 unknown=0 => green
```

既有判据的窄跑（本票这一份工作树建的同一个 exe，`-j 4`）:

```
mise run test --no-build --pattern 'test_248*|test_253*|test_254*|test_256*|test_258*|test_259*|test_260*|test_261*|test_266*|test_268*|test_273*|test_279*' -j 4
[RESULT] passed 97, failed 1, errored 0, skipped 0, unknown 0
counts: cases=98 passed=97 failed=1 errored=0 skipped=0 unknown=0 => not green
[FAIL] test_261_the_assembly_keeps_one_geometry_slot_per_model.TheAssemblyKeepsOneGeometrySlotPerModel.test_a_session_without_a_model_refuses_instead_of_crashing: AssertionError: True is not false : a session with no model answered an assembly: '[OK] appearance: frame 0, 0 vertices + 0 indices, identity frame:0/start:0/preview:start-frame/pose:0/edit:1/instances:0/vertices:0/indices:0, batch_sha256 e3b0c442...' 
```

（这一条红不是这一票带来的：把本票的 src 改动 stash 掉、用基线的产品重跑同一模块，红的是同一句：

```
mise run test --no-build --pattern 'test_261*' -j 4
[RESULT] passed 6, failed 1, errored 0, skipped 0, unknown 0
counts: cases=7 passed=6 failed=1 errored=0 skipped=0 unknown=0 => not green
[FAIL] ...test_a_session_without_a_model_refuses_instead_of_crashing: AssertionError: True is not false : a session with no model answered an assembly: '[OK] appearance: frame 0, 0 vertices + 0 indices, identity frame:0/start:0/preview:start-frame/pose:0/edit:1/instances:0/...
```

票 04 让宿主一起来就有一份空工程，而那条用例还按"还没有会话"写；它属于 11 的模块，本票没有改它。）

```
mise run test --no-build --pattern 'test_123*|test_124*|test_125*|test_83_operator_declarations*|test_132*|test_110*|test_175*|test_272*' -j 4
counts: cases=48 passed=48 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --no-build --pattern 'test_277*|test_14_viewport*|test_177*' -j 4
counts: cases=33 passed=33 failed=0 errored=0 skipped=0 unknown=0 => green

mise run test --no-build --pattern 'test_244*|test_245*|test_257*|test_264*|test_276*|test_252*|test_127*|test_269*' -j 4
counts: cases=108 passed=108 failed=0 errored=0 skipped=0 unknown=0 => green
```

整档快档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 活着的物理世界里刚体数：无窗口宿主上没有这一格读数（物理报告不是一条算子，`AppPhysics` 也不带刚体数），所以"刚体数跟着小"判的是会话存下来的工程再被产品打开时它自报的 `instances` / `physics_bodies`——世界是产品按工程重新装的那一个。
- 活着的装配几何：判了存活的两条实例仍指向它们原来那两份资产几何（删除不重建别人的），不判像素与上传字节。
- 被拿走那一段在工程文件里的未知 JSON 成员不会回来（`ProjectModel.unknown` 没有进撤销记录）：已知字段（identity / reference / motion_source / transform / 整份 motion / ik_graph）逐字节回来。
- 窗口上先问一句"删掉这一份？"、以及一条删除菜单行：不在本票。
- 删除与重排的交错（先重排再删、先删再重排）不在本模块：重排是 06 那一半。

### 越界与跨票

- `remove_the_model` 从 private 挪到 public（`AppSession::delete_model` 这条手势要经它，`redo_or_undo` 仍在会话内部用同一个落点）；`append_model` 的注释改说"它落的是末尾"，撤销一次删除落的是记录里的下标、走 `restore_the_model`。
- `EditDeltaKind` 末尾追加一个 `ModelRemove`（不插在中间：既有记录的 kind 编号与序列化文本不漂）。
- 新增一行算子要动的四处：`src/session/session_decls.cpp`、`session_rows.cpp` / `session_rows.h`、`session_action_door_internal.h`、`src/operators/interaction_context.h`。窗口菜单 `app_actions()` 与 i18n 目录没有动。
- `project_.models` 与场景保持同下标对齐（删除时一起抹、撤销时一起插回）这一条决定：`fill_project_document` / `model_reference` / `project_evidence` 一个字节没改。06 若按"存盘时按身份对账"改同一处，两边的判据读的是同一份文件字节，合并时以"下标对齐"这条为准。
- `tests/test_261_the_assembly_keeps_one_geometry_slot_per_model.py` 的第五条用例在基线提交上就红（票 04 的宿主空工程与它写死的"没有会话"对不上，见"先红后绿"里那次 stash 复现）：它属于 11 的模块，本票没有改，留给收尾那一步。
