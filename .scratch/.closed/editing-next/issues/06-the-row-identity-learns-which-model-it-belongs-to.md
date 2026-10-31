# 06: 行身份知道自己属于哪一个模型

**What to build:** 行身份多一个模型维度，于是"行按身份寻址"在有两个模型时仍然成立、不撞号；结构视图与时间视图只渲染当前模型那一支行。模型行按当前模型点名，不再是写死的 `model:0`。

**Blocked by:** 05

**Status:** resolved

- [x] 一份两模型工程里，结构视图可见的行全部属于当前模型（读数可判：可见行的身份前缀一致）
- [x] 把当前模型切到第二个：结构视图的行全部换到第二个模型，行数与那边自己的骨数对上
- [x] 行身份在同一个模型内与今天逐格相同（既有的行读数判据不红）
- [x] 时间视图的祖先聚合仍只走一条父链（不因为加了模型维度出现第二条）
- [x] 行过滤三档的行为不变：只拿掉行、不换行、不造新身份

## 今天的样子

`RowIdentity` 没有模型维度（`src/session/row_model.h:22-31`），`build_row_model` 只读 `scene.models.front()` 并把模型行的身份写死成 `RowIdentity{RowKind::Model, 0, ""}`（`src/session/row_model.cpp:221-236`）；两块视图都只 `build_row_model(live->scene())`，没有当前模型这个参数。

## 判不了什么

- "一次列出所有模型的模型行"不在这一批（spec 的"不在这一批"点名了）。

## Comments

### 做了什么

- 身份多一格 `RowIdentity::model`，拼法只此一处（`row_identity_text`）：第一号模型照旧（`model:0`、`bone:3`、`group:morph.eye`），之后的模型每一行带前缀，它的模型行就是前缀本身（`model:1`、`model:1/bone:3`）。`parse_row_identity` 两种拼法都认，并把 `model:0/bone:3` 归一成 `bone:3`（`text()` 才是唯一的那一串）。行模型的 schema 因此升版成 `mmdm_gui.row_model/2`（身份拼法变了，带版本）。
- `build_row_model(scene, model)` 只渲染那一号模型：模型行的身份与名字按它点名，每一行的身份带它，号不在现场时是一份空行模型。当前模型不另立一格：会话侧读 `current_model()`（就是 `GizmoSelection::model`），算子侧读 `ctx.active_model`，两块视图读 `state().model_index`。
- 读它的人：`select_row` / `select_key` / `delete_key` / `row_model` 算子 / 结构视图（刷新、选中、读数）/ 时间视图（挂会话、刷新、读数）。时间视图的祖先聚合没有加第二处实现：`row_indices_with_ancestors` 现在收"那一串行"（原来收整份行模型，其实只读 `rows`），过滤三档改成 `choose_visible_rows()`，不再为换一档过滤重拼一次行模型。
- 五处"一行按什么寻址"的拒绝文本与两处参数说明原来各写一遍，现在共用 `row_identity_syntax_text()`（多了一句"之后的模型带前缀"）。
- 反证缝：`$MMDM_ROW_MODEL_STAY_ON_MODEL_0=1` 把行模型钉回永远渲染第 0 号模型，注入时自己报一行 `[WARN]`。
- 决定记录：重写 ADR 0028（定论不变：版式固定，两块视图读一份行模型；新写的是行身份的两个维度、只渲染当前模型、以及"不带模型维度"与"列出全部模型行"两个被否掉的替代），`docs/adr/summary.md` 那一行同步。

### 判据在哪

`tests/test_254_the_row_identity_knows_its_model.py`（14 条）。样机是现成的两份资产：第一个模型 `collision-pair.pmx`（3 根骨、2 个表示枠、1 个形态），第二个 `structure-groups.pmx`（8 根骨、4 个表示枠、4 个形态）——两份形状差得够远，"行换过去了"才读得出来。两模型工程由产品自己的存盘造出来再复制一段（与 test_248/253 同一条路）。

- 一、无窗口那一半（`build/mmdm.exe` 的 `run_operator`，不起窗口）：同一份资产在一个单模型工程里的行读数与它在两模型工程里作为第一个模型的读数**整份相同**（逐格）；第二个模型的行用 `tests/fixture_bytes.py` 解析同一份资产的字节算出来的期望逐行对账（身份带 `model:1/` 前缀、骨行 8、形态行 4、父行、层级、每行有键的帧）；两份身份集合不相交，同一个骨下标在两个模型上是两个身份。
- 二、按身份寻址：`bone:1` 与 `model:0/bone:1` 落到同一行；当前模型是 1 时 `model:1/bone:0` 落到模型 1 的骨 0，而模型 0 的那一种拼法按名拒绝（拒绝里点名那一串），且被拒之后会话读数一格不动。
- 三、一条父链：每一行恰好一个父行、同属一个模型、层级严格递减、走到模型行为止，中途不出现第二个模型行。
- 四、窗口那一半（一次 `mmdm_gui.exe python --script`，一笔窗口预算）：结构视图与时间视图的行全部属于当前模型、身份与行模型同一份（视图自报的那两格也判）、切到第二个模型之后两边的行全换过去且行数与那份资产的骨数对上；时间视图选中一根骨时可见的行就是它那一条父链（模型行 + 组 + 自己）；三档过滤的每一档都是行模型身份序列的一个子序列（`all` 那一档与整份行模型逐项相同，`with_keys` 那一档除了模型行与选中行不许出现没键的行）。
- 五、三条判据函数各自喂坏读数必须红（翻过来的行序、别的模型的行、没父行的行、跨模型的父行、改过的模型行名字、`bone_rows=0`）。

### 先红后绿（三份原始输出）

一、红（基线 `daaae315` 的 `build/mmdm.exe`，`mise run test --no-build --pattern 'test_254_*' -j 3`）：

```
[RUN] tier=pattern jobs=1 elapsed=29.0s cases=14 pass=2 fail=12 error=0 skip=0 unknown=0
[FAIL] ...test_an_identity_of_the_other_model_is_refused_by_name: AssertionError: False is not true : the identity this model's own row carries was refused: "select_row: refusing: --row 'model:1/bone:0' is not a row identity (...)"
[FAIL] ...test_no_identity_is_shared_between_the_two_models: ... : the same identity names a row of both models: ['bone:0', 'bone:1', 'bone:2', 'camera:0', 'group:0', 'group:1', 'group:morph.eye', 'group:morph.eyebrow', 'group:morph.mouth', 'group:morph.system', 'group:ungrouped', 'model:0', 'morph:0']
[FAIL] ...test_the_second_models_rows_are_its_own: model 1 row 12 (model:1/bone:6): the row model puts 'camera:0' there
[FAIL] ...test_every_row_has_exactly_one_parent_chain: walking the parents of 'camera:0' does not end on the model row 'model:1': ['camera:0', 'model:0']
[FAIL] ...test_switching_the_current_model_moves_every_row_of_the_structure_view: ... : the same rows are in front of the editor under both current models: ['bone:0', ..., 'model:0', 'morph:0']
[FAIL] ...test_the_structure_view_shows_the_current_models_rows_and_nothing_else: the structure view of model 1 holds 3 bone row(s) and that asset holds 8
[FAIL] ...test_the_time_view_aggregates_one_parent_chain_of_the_current_model: the chain of 'model:1/bone:1' holds 0 row(s): []
[FAIL] ...test_the_time_view_shows_only_the_current_models_rows: TIME model1 selected: the row 'bone:0' belongs to model 0, and the current model is 1
[FAIL] ...test_the_product_pinned_to_the_first_model_turns_these_judgements_red: AssertionError: None != 0 : the injected reading does not report model 0: None
```

判的是"行属于哪一个模型"与"两块视图只摆当前模型那一支行"；期望的是第二个模型的身份带 `model:1/`、骨行 8、切换之后行全换；基线拿到的是同一个模型 0 的行（`bone:0`、`model:0`、3 根骨），两块视图从头到尾没换过。两条绿的正是"第一个模型的行与它自己那份工程逐格相同"这类只有基线也成立的正控。

二、绿（改完、`mise run build` 之后同一条命令）：

```
[RUN] tier=pattern jobs=1 elapsed=28.4s cases=14 pass=14 fail=0 error=0 skip=0 unknown=0
[MODULE] module=test_254_the_row_identity_knows_its_model cases=14 blocks=1 window_cold_starts=1 window_cold_start_budget=1
```

三、产品级反证（`$MMDM_ROW_MODEL_STAY_ON_MODEL_0=1`，把产品钉回"永远渲染第 0 号模型"，同一个无窗口宿主的读数与判据函数）：

```
open: True
land on model 1: True
state.model_index = 1  model_name = 構造グループ
row_model.model = 0  schema = mmdm_gui.row_model/2
row model identities = ['model:0', 'group:0', 'bone:0', 'group:1', 'group:ungrouped', 'bone:1']
the judgement on model 1:
  RED: model 1: the row 'model:0' belongs to model 0, and the current model is 1
  RED: model 1: the row 'group:0' belongs to model 0, and the current model is 1
  RED: model 1: the row 'bone:0' belongs to model 0, and the current model is 1
counts: ['the reading says it renders model 0 while the current model is 1', 'model 1: bone_rows=3 and its asset holds 8 bones', 'model 1: morph_rows=1 and its asset holds 4 morphs']
```

同一份注入也由模块里 `test_the_product_pinned_to_the_first_model_turns_these_judgements_red` 每次都跑一遍（正控绿、注入红）。

### 相邻面

`test_190`(9)、`test_191`(7)、`test_194`(29)、`test_204`(13)、`test_213`(17)、`test_214`(17)、`test_243`(17)、`test_247`(9)、`test_249`(9)、`test_250`(10)、`test_253`(9)、`test_122`(9) 全绿——第一个模型的身份拼法与今天逐字节相同这一条由它们与 test_254 的第一条一起看着。

### 判不了什么

- 一次列出所有模型的模型行不在这一票（spec 点名）；本票只判"只渲染当前模型那一支行"。
- 指针拖拽、候选姿态、时间轴的编辑落点仍只认一个模型，跨模型的一次事务不在这一批。
- 要切换当前模型，窗口里仍只有会话面（`select_bone --model` / `select:1:0`）；结构视图那一行只能点到当前模型的行，因为别的模型的行根本不存在于这棵树里——这不是判不了，是这一票的定论。

### 越界与跨票

- `tests/window_ledger.py`：新模块起一次窗口，按那里的规矩要登记一笔预算（`WINDOW_COLD_START_BUDGETS`）与一条"为什么留在有窗口的宿主上"（`WINDOW_HOST_REASONS`）。两处各加一行，理由写在行里。
- `src/session/session_rows.cpp`、`src/gui/interface_input_operators.cpp`：这两处不属行模型模块，但它们各写了一遍"一行按什么寻址"，而这一票改的正是那一串；改成共读 `row_identity_syntax_text()`，少四处副本。
- `src/session/row_model.h`：`row_indices_with_ancestors` 多一个收"那一串行"的重载（同一条实现的入口），为的是时间视图换过滤档时不必重拼行模型——这是 16 那一笔账的边角，本条只顺手收掉自己引出来的那份重拼。
