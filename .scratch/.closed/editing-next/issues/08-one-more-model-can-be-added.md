# 08: 往场景里再放一个模型

**What to build:** 一条会话语义的动作：把一份 PMX 追加进场景，成为新的当前模型。今天那个"打开模型"把它劈成两件事——替换当前模型、追加一个模型；两条各一条算子，参数表一份。追加只追加，不删、不重排、不调换顺序。

**Blocked by:** 05

**Status:** resolved

- [x] 在一个已有一个模型的会话上追加第二个：读数报出模型数 2，当前模型是新的那个
- [x] 追加完立刻存盘再打开：两个模型都在，逐字节相同
- [x] 追加的模型的下标与 reference 都能被读数点名
- [x] 替换当前模型的那个入口行为不变（既有判据不红）
- [x] 追加一个读不进来的文件：具名拒绝，场景里仍旧只有一个模型，一个字节都没写
- [x] 追加是一次可撤销的事务：撤销一次，回到只有第一个模型的场景

## 今天的样子

没有任何增删模型的入口：`models.push_back` 只发生在装载路径（`src/session/timeline.cpp:246`），而装载被 01 那两道闸挡着。所以没有这一条，多模型只能靠手改工程 JSON 才到得了。

## 判不了什么

- 删除与重排不在这一批；身份仍是下标，只在"只追加"时成立。

## Comments

### 做了什么

一条会话语义的动作，两条入口共用一份参数表：`open_model`（替换）与新的 `add_model`（追加）的
`path` 参数在 `session_decls.cpp` 里只有一份（`the_model_file`）。

- 追加的落点：`TimelineSession::append_model` 是「一份模型进场景」的唯一一处（装载的两条来路、追加、
  重做都从这里过），它顺手把这一份的 `motion.max_frame` 按它自己的键算出来。
- `AppSession::add_model` / `do_add_model`（`app_session_load.cpp`）：先把文件读进一份临时 `ModelInstance`
  （`load_model_file`，装载用的同一个读入器），读不进来就按名拒绝、场景一个字节没动；读进来了才在一条
  手势（`EditGesture "add-model"`）里追加并记一笔 `EditDeltaKind::ModelAppend`（新的一种编辑记录，带着
  追加进来的那一份模型本身），然后把当前模型那一格落到新的下标上（`GizmoSession::stand_on_the_model`，
  `GizmoSelection::model` 仍是唯一那一格）、重算派生量、在当前帧上重新求值。物理世界下一次 seek 会因为
  「世界输入的水印变了」自己重建，第二个模型的刚体因此进同一个世界（没有第二条装配路）。
- 撤销/重做：`ModelAppend` 那一笔撤销时把它从**末尾**拿掉（`remove_the_model`：只允许拿最后一份，
  与「只追加」同一条规则），重做时经同一个 `append_model` 放回来；`UndoOutcome.landed_model` 说这一步
  之后该按哪一个模型回答，`AppSession::undo_or_redo` 与 gizmo 的 undo 在模型数变了的时候用它把当前
  模型那一格落回去。
- 存盘：`fill_project_document` 不再拿「会话打开时那个文件」当每一份的 reference——文件里没有的那一份
  用自己的 `source_path`（追加进来的那一份不是打开时的那一个）；`motion_source` 只属于请求里那条动作
  的那一个模型，别的模型不借。
- 读数：`state` 多一格 `instances`（`Scene::models` 的大小，与装载读数 `TimelineRun.instances` 是同一个
  事实），状态行摘要里多 `model_index=` 与 `instances=` 两格（都是已声明的那两格，不另立）。

### 判据在哪

新模块 `tests/test_258_one_more_model_can_be_added.py`（7 例，全绿），登记在
`tests/window_ledger.py` 的 `WINDOWLESS_HOST_MODULES`（一台不链 Qt 的 `mmdm.exe --session start` 上跑
`run_operator`；一臂是 `timeline_dump` 把存下来的工程再打开再存回）。样机是现成的
`collision-pair.pmx` / `collision-pair.b.pmx`；期望值来自资产（两份模型的名字由 `gizmo_dump` 读出、必须
不同）与产品自己写下的字节。

1. 追加后读数：`instances=2`、`model_index=1`、`model_reference` 与 `model_name` 是第二份资产的
   ——`test_adding_a_model_makes_it_the_second_one_and_the_current_one`。
2. 存盘再打开：`scene.models` 两段都在、第二段的 reference 相对工程文件解析回去就是那份资产；再存回
   一次，两段与整份文档逐字节相同——`test_the_added_scene_survives_a_save_and_a_reopen_byte_for_byte`。
3. 下标与 reference 都能点名：追加的答案自己点名 `model 1` 与那份文件；`select_bone --model 1` 的答案
   点名它；`state` 的 reference 解析回去是同一份文件——`test_the_added_models_index_and_reference_are_named`。
4. 替换入口行为不变：追加之后再 `open_model`，场景里只剩它一个、当前模型回到 0、存盘只有一段
   ——`test_opening_another_model_still_replaces_the_scene`。
5. 读不进来的文件：具名拒绝（点名 `missing-added.pmx`），场景仍旧一个模型，读数除 `account_lines`
   （一次被拒的调用照旧落一行账）外一格没动，拒绝前后两次存盘的字节相同——`test_a_file_that_cannot_be_read_is_refused_by_name_and_writes_nothing`。
6. 一次可撤销的事务：一次追加恰好一条撤销记录，撤销之后 `instances=1`/`model_index=0`、游标回到原处、
   存盘字节与追加前逐字节相同——`test_the_append_is_one_undoable_transaction`。
7. 反证臂 `test_a_doctored_reading_is_caught`：把模型数 / 当前下标 / reference / 名字各改坏一格，判据红。

### 先红后绿

红的两次都是同一句命令（改源码之后先 `mise run build`）：

```
mise run test --no-build --pattern test_258_one_more_model_can_be_added -j 3
```

一、基线 `daaae315`（产品上还没有这条入口）——判什么：追加之后读数与存盘；期望：`instances=2`、当前模型是
新的那一个；实际拿到：unknown operator，读数里连 `instances` 都没有：

```
[RESULT] passed 0, failed 7, errored 0, skipped 0, unknown 0
[FAIL] ...test_a_doctored_reading_is_caught: AssertionError: False is not true : adding the model D:\...\collision-pair.b.pmx was refused: 'unknown operator: add_model'
[FAIL] ...test_a_file_that_cannot_be_read_is_refused_by_name_and_writes_nothing: AssertionError: 'missing-added.pmx' not found in 'unknown operator: add_model'
[FAIL] ...test_adding_a_model_makes_it_the_second_one_and_the_current_one: AssertionError: None != 1 : the state reading reports instances=None, and the scene holds 1 model instance(s)
[FAIL] ...test_opening_another_model_still_replaces_the_scene: AssertionError: False is not true : adding the model ... was refused: 'unknown operator: add_model'
[FAIL] ...test_the_added_models_index_and_reference_are_named: AssertionError: False is not true : adding the model ... was refused: 'unknown operator: add_model'
[FAIL] ...test_the_added_scene_survives_a_save_and_a_reopen_byte_for_byte: AssertionError: False is not true : adding the model ... was refused: 'unknown operator: add_model'
[FAIL] ...test_the_append_is_one_undoable_transaction: AssertionError: False is not true : adding the model ... was refused: 'unknown operator: add_model'
counts: cases=7 passed=0 failed=7 errored=0 skipped=0 unknown=0 => not green
```

二、产品级反证 A（把追加写成替换：`do_add_model` 直接转给 `do_open_model`）——判什么：追加只追加；期望：
场景里两份、当前模型是新的；实际拿到：场景里一份，答案说的是「opening model」，撤销栈没长：

```
[RESULT] passed 2, failed 5, errored 0, skipped 0, unknown 0
[FAIL] ...test_adding_a_model_makes_it_the_second_one_and_the_current_one: AssertionError: 1 != 2 : the state reading reports instances=1, and the scene holds 2 model instance(s)
[FAIL] ...test_the_added_models_index_and_reference_are_named: AssertionError: 'model 1' not found in "[OK] opening model '...collision-pair.b.pmx': model name '衝突対B', 3 bones; there is no motion yet"
[FAIL] ...test_the_added_scene_survives_a_save_and_a_reopen_byte_for_byte: AssertionError: 1 != 2 : the file added.project.json holds 1 model object(s), and the scene holds 2
[FAIL] ...test_the_append_is_one_undoable_transaction: AssertionError: 0 != 1 : one append has to land exactly one undo entry: {...undo_depth: 0...} -> {...undo_depth: 0...}
[FAIL] ...test_a_doctored_reading_is_caught: AssertionError: 1 != 2 : the state reading reports instances=1, and the scene holds 2 model instance(s)
counts: cases=7 passed=2 failed=5 errored=0 skipped=0 unknown=0 => not green
```

三、产品级反证 B（撤销那一笔不把追加的模型拿掉）——判什么：追加是一次可撤销的事务；期望：撤销之后只有
第一个模型；实际拿到：场景里还是两份：

```
[RESULT] passed 6, failed 1, errored 0, skipped 0, unknown 0
[FAIL] ...test_the_append_is_one_undoable_transaction: AssertionError: 2 != 1 : the state reading reports instances=2, and the scene holds 1 model instance(s)
counts: cases=7 passed=6 failed=1 errored=0 skipped=0 unknown=0 => not green
```

四、绿（修好之后，同一句命令）：

```
[RESULT] passed 7, failed 0, errored 0, skipped 0, unknown 0
counts: cases=7 passed=7 failed=0 errored=0 skipped=0 unknown=0 => green
```

相邻面窄跑：`test_248`/`test_253`/`test_16_selection`/`test_17_undo`/`test_20_project_file`/
`test_125`/`test_126`/`test_15_timeline` = 77/77 绿；`test_108`/`test_118`/`test_199`/`test_115_menu_face`/
`test_246`/`test_247` = 35/35 绿。

### 判不了什么

- 删除与重排不在这一批：身份仍是下标，只在「只追加」时成立。本模块判的是「没有重排」（追加前后第一段的
  reference 与字节没变、第二段是新的那一份）。
- 追加的模型画出来是什么样、上传的字节、物理世界里它真的被推：不是本模块（装配 / 物理 / 像素那几族看着
  它）。本模块判的是会话自报的模型数与当前模型，以及盘上的字节。
- 两个不同文件读成同一份 reference 的工程：reference 分不开，只有 `model_index` 可分；本模块用
  `collision-pair.pmx` / `collision-pair.b.pmx` 这一对不同资产、不同名字。

### 越界与跨票

- `tests/window_ledger.py`（宿主分布表）加了一条：不用窗口的模块要在这里说清为什么同一份判据在无窗口
  宿主上读得一样（01 那次同形）。
- 窗口菜单没有加「再放一个模型」那一行：菜单与键位面这一批归 03/04，`add_model` 已进算子表（`--help`
  与随包文档由 registry 自己生成），窗口可以按名调用；真要一行菜单是另一次改动。
- `state` 多一格 `instances`：它是 `Scene::models` 大小这一个事实的读数（与装载读数同名同义），不是新的
  状态格；`model_index=`/`instances=` 两格加在状态行摘要里，test_126 那条「状态行只说声明过的格」因此
  仍然绿。
- 行身份还没有模型维度（票 06）：两模型会话里 `select_key`/`delete_key` 点到的仍是第一个模型的键行。
  这不是本票的射程，09 的删除臂因此走写回缝那条算子（`motion_delete_key`）而不是行 + 删除。

### 与主干合流之后（41e5cc08）

八处冲突里本票碰到的是 `EditDeltaKind`（与 12 的 `MorphKey` 并排：`MorphKey, ModelAppend`）、
`EditDelta`（同时有 `morph` 与 `model_append`）与 `undo.cpp` 的两段文本函数；追加这条路本身没有改动
（`append_model` 仍是模型进场景的唯一落点），只跟着主干把 `save_project` 的参数顺序改成
`(path, model, evidence)`。合流后本模块仍 7/7 绿。
