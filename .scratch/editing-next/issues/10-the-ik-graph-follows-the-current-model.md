# 10: 约束图跟着当前模型

**What to build:** 装进会话的那张约束图、由它派生的控制器、以及图与动作的对账，全部按当前模型回答。图与模型的绑定仍按名字加骨数（换一份模型来读按名拒绝），不改成下标。

**Blocked by:** 05

**Status:** resolved

- [x] 一份两模型工程：切到第二个模型，读数报出的约束条数与它的 IK 骨数对上
- [x] 在第一个模型上改图、切到第二个再切回来：改动还在，第二个模型没有被写进任何一条约束
- [x] 两条链名字与骨数都相同的两个模型：切过去之后按名字仍能对上（不因为下标不同而拒绝）
- [x] 撤销一次图改动：只回到当前模型那一步
- [x] 单个模型时与今天逐格相同

## 今天的样子

图与会话一对一（`src/session/timeline.h:620-621`），派生只从 `scene_.models[0]` 读（`src/session/timeline_ik_graph.cpp:24`、`src/session/timeline_controllers.cpp:50`），对账那几处也按第一个模型（`src/session/timeline_digest.cpp:438`、`src/session/app_session_readings.cpp:94`、`src/session/gizmo_session.h:308`、`src/session/timeline_run.cpp:184`）；`IkGraphDelta::model` 是个恒写 0 的哑字段。

## 判不了什么

- "一份会话里同时存在两张图"不在这一批：面上只承认当前模型，图跟着当前模型走；切换是换一张还是重派生由实现选一条，但两条都必须让上面第 2 条绿。

## Comments

### 做了什么

- 会话从"一张图"变成"每份模型一格"：`TimelineSession::IkGraphSlot` 与 `ik_graphs_`（只追加，跟着 `scene_.models` 长）。
  所有读者都点出问的是哪一份模型：`has_ik_graph(model)`、`ik_graph_of(model)`、`ik_graph_text/sha256(model)`、
  `set_ik_graph_text(model, ...)`、`clear_ik_graph(model)`、`ik_graph_source/origin(model)`、`ik_graph_for_write_back(model)`。
  越界的下标在写那一侧按名拒绝，读那一侧答"没有"，不读成 0。
- 派生与生成按当前模型：`build_ik_graph_from_model(model, ...)`、`build_controllers_from_model(model, ...)`、
  `collapse_controllers_into_plain_fk(model, ...)` 都从 `scene_.models[model]` 读，写进那一格。
- `IkGraphDelta::model` 不再恒写 0：派生、生成与折叠都把那一份模型写进去，撤销按这一格还原
  （`set_ik_graph_text(image.model, ...)` 仍按名字加骨数对账，落错一份当场按名拒绝）；`ControllerKeys` 那几笔同样按模型落。
- **当前模型换了一份时，新模型第一次拿到它自己的图**：从它自己的 PMX IK 派生（`TimelineSession::derive_the_ik_graph_for`，
  只写空格子、不是一次编辑、不进撤销栈）。打开会话时站着的那一份模型保持今天的行为：不问就不派生 —— 所以单个模型的读数
  一个字没变（test_40 的"没有图"那一臂与 test_17 的 `graph=absent` 都仍绿）。触发器只有一个落点：
  `GizmoOp::Kind::SelectBone` 落到另一份模型时（`gizmo_session_ops.cpp`），因为"当前模型"这一格只有那里会换人。
- 图与模型仍按名字加骨数绑定：`--ik-graph` 与工程文件那一格都没点名模型，于是装到"它按名字加骨数对得上的那一份"
  （`install_the_ik_graph_where_it_matches`），一份也对不上就按名拒绝。
- 图与动作的对账按当前模型的 motion：`AppSession::ik_graph()` 与 `GizmoSession::ik_graph_driven_frames()` 都读
  `scene.models[当前模型].motion`。
- `ik_graph` 读数多了主语与"这张图是不是它的"：`model=`、`model_name=`、`model_reference=`、`sha256=`、
  `matches_model=yes|no`（后者是产品既有的一次对账，不是新造的比较）。
- 求值之后、蒙皮之前那一半按模型各解各的图：一份模型的控制器不再去动另一份的骨。

### 判据在哪

`tests/test_260_the_constraint_graph_follows_the_current_model.py`（8 例，无窗口宿主；期望值由 CLI 的
`ik_graph_from_model` 在同一份 PMX 上独立跑一遍取）：

- 一 `test_the_reading_answers_with_the_current_models_own_graph`：两模型工程（`arms-without-ik.pmx` 2 条 IK、
  `single-leg-ik.pmx` 1 条 IK，两条数不同所以读数分得清）：打开时没有图；切到第二个模型报 1 条、`matches_model=yes`；
  切回第一个报 2 条。
- 二 `test_an_edit_on_one_model_survives_the_switch_and_leaves_the_other_alone`：第一份上 `build_controllers`（一次可撤销的编辑），
  切到第二份再切回来：sha256 逐字节相同、条数与 `generated` 相同；第二份仍报它自己的 1 条、`generated=0`、sha 不同。
- 三 `test_two_models_with_the_same_bones_still_reconcile_by_name`：同一个资产放两次（骨名与骨数完全一样），
  第一份改图之后切到第二份：按名字加骨数**仍对得上**（`matches_model=yes`、不空、不拒绝），而两份的图不是同一张。
- 四 `test_one_undo_returns_only_the_current_models_graph`：撤销一步之后第一份回到改之前（`generated=0`、条数回到 0），
  第二份 sha 与条数一个都没动。
- 五 `test_a_single_model_session_reads_its_only_graph` + `test_a_single_model_session_still_builds_and_undoes_one_graph`：
  单模型时"不问就没有图"、`build_ik_graph` 报的条数就是这份 IK 的条数、`build_controllers` 在上面加、一步撤销回到改之前
  （这一条在基线上就是绿的，它是回归哨兵）。
- 六 `test_the_driven_frames_are_counted_in_the_current_models_motion`：在第一份模型的控制器上落一个键 → `driven_frames=1`；
  切到第二份是 0；切回来又是 1（今天这三格都读第一个模型的 motion）。
- 反证 `test_a_doctored_reading_is_caught`：把读数里的 model / 条数 / matches 各改坏一次，三条判词都当场红。

### 先红后绿（三份原始输出）

一、改之前（把 `src/` 退到 daaae315 再构建，同一个模块）：

```
[RESULT] passed 1, failed 7, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_260_...test_a_doctored_reading_is_caught: AssertionError: 0 != 1 : the graph reading of model 1 reports 0 constraint(s), and that model's own PMX IK has 1: '[OK] ik_graph: constraints=0 derived=0 generated=0 driven_frames=0 source=none (this session holds no constraint graph at all: the grab-an-IK-bone gesture has nothing to take a frame over on)'
[FAIL] test_260_...test_a_single_model_session_reads_its_only_graph: AssertionError: None != 0 : the only model of this session is model 0, the reading says None
[FAIL] test_260_...test_an_edit_on_one_model_survives_the_switch_and_leaves_the_other_alone: AssertionError: None != 0 : the graph reading says it is about model None while the selection stands on model 0: '[OK] ik_graph: constraints=4 derived=2 generated=2 driven_frames=0 source=controller'
[FAIL] test_260_...test_one_undo_returns_only_the_current_models_graph: AssertionError: the graph reading carries no sha256 of the graph text it answers with, so 'the same graph' cannot be asked of it at all: '[OK] ik_graph: constraints=4 derived=2 generated=2 driven_frames=0 source=controller'
[FAIL] test_260_...test_the_driven_frames_are_counted_in_the_current_models_motion: AssertionError: None != 0 : the graph reading says it is about model None while the selection stands on model 0: '[OK] ik_graph: constraints=4 derived=2 generated=2 driven_frames=1 source=controller'
[FAIL] test_260_...test_the_reading_answers_with_the_current_models_own_graph: AssertionError: + (0, 0, 'none') : a project opens holding no constraint graph, and the reading says {'constraints': 0, 'derived': 0, 'generated': 0, 'driven': 0, 'source': 'none', 'text': '[OK] ik_graph: constraints=0 derived=0 generated=0 driven_frames=0 source=none ...'}
[FAIL] test_260_...test_two_models_with_the_same_bones_still_reconcile_by_name: AssertionError: the graph reading carries no sha256 of the graph text it answers with, so 'the same graph' cannot be asked of it at all: '[OK] ik_graph: constraints=4 derived=2 generated=2 driven_frames=0 source=controller'
counts: cases=8 passed=1 failed=7 errored=0 skipped=0 unknown=0 => not green
```

二、改好、构建：

```
[INFO] build
[INFO] compiler cache: 77 requests: 0 hit / 77 miss (0.0%)
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\e10\build\mmdm.exe
```

三、改之后同一个模块：

```
[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=8 passed=8 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

回归（都在最后这台构建上重跑过）：`test_24*.py` 168/168、`test_25*.py` 34/34、`test_40_*.py` 17/17、`test_1[7-9]*.py` 222/222、`test_2[23]*.py` 99/99，全绿（这些面读的就是图那几格、`graph=absent` 那一句、外观与叠加层那几行读数）。

### 判不了什么

- "一份会话里同时存在两张可编辑的图"不在这一批：面只承认当前模型。本模块判的是每一份模型手上那一份图对不对，不判同时显示两张。
- **工程文件里仍只有一格图**（写当前模型那张）：一份两模型工程存盘再打开之后，只有对得上的那一份模型带着图，另一份等它成为
  当前模型时才派生。逐模型写进工程是一次格式版本变更，不属于本票；工程往返本身由 test_248 判。
- 派生的图为什么不在撤销栈上：它不是一次编辑（与行身份、候选姿态同一类派生量）。本模块只判"它确实出现在那一格、且不覆盖
  已经改过的那一格"，不判这个决定的理由。
- 图与模型为什么按名字加骨数（而不是下标）绑定是既有行为，本模块只判它仍然成立。

### 越界与跨票

- `timeline_collapse.cpp`（折叠）也按当前模型了：它读的是同一张图的控制器，留在"按第一个模型"会让 `collapse_controllers`
  在多模型会话里折错一份的骨。它不在票面点到的行里，但同属一件事。
- `edit_seam.cpp` / `session_borrow.cpp`（借条里那一格图）跟着 `InteractionContext::active_model` 走；顺带把
  `SessionBorrow::borrow` 里 `active_model` 的赋值提到借之前（读与写两侧都读它）。
- `app_session_load.cpp`（存盘与证据那一路把当前模型传下去）、`timeline_run.cpp`（无头的 `run_timeline` 只有一份模型，读 0）。
- `src/session/app_session.h` 上一条既有注释里的"（ADR 0026）"被删掉：源卫生钩子只判本次提交碰到的文件，这条一碰就红；
  删指针不改那句话的意思。
- 一处判词跟着改了：`install_the_ik_graph_where_it_matches` 一份也对不上时，拒绝词把**每一份模型自己**的对账理由
  说出来（图点名的是哪个模型、哪个控制器都在里面）。原来那条走 `set_ik_graph_text`，只有一个模型；换成"按名字找"
  之后那几句会丢细节，test_237 的三条按名拒绝判据当场红 —— 现在每份模型各一句，test_237 与 test_260 同时绿。
- `edit_graph_slot()` 的形状：只有一格图时它仍是 `graph=<sha>`（test_40 与 test_17 逐字判它），不止一格时才变成
  `graph=0:<sha>/1:<sha>`。这是"读数只在需要区分时点号"的选择，写在代码里。
