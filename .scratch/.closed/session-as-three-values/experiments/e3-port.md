# E3 试搬 app_session_edit.cpp：搬一个文件要付多少代价

这一份只放读数。每一条后面是命令与原文；没有"大概"。

## 0 0060 里"算子能看见的东西"的边界

> 算子参数把三份值逐份拼出来，会话类型永不进签名。

（`docs/adr/0060-the-operators-take-three-values-not-the-session.md`:3）

同一节把"能看见"说成机制而不是纪律：

> 能看的东西有两样，都能被机制挡住：参数是 const 引用（类型里写着）；会话只能从参数来（代码里没有能按名字取到会话的全局或单例，于是「从环境里取会话」无处可写）。

（同文件:48）

本实验就是量这两句在真实代码上各值多少：**会话类型进签名了吗**，以及**除了参数还能拿到什么**。

## 1 做了什么

- 新增 `src/operators/edit_session_actions.h`（89 行）与 `src/operators/edit_session_actions.cpp`（973 行），
  31 条自由函数住在 `namespace mmdm::session::edit_actions`，签名一律以
  `const EditData &edit, const View &view, const EditStack &history` 开头，三份值之外还要的东西逐条跟在后面。
- `src/session/app_session_edit.cpp` 919 行变成 193 行：只剩 28 道门，每道门两件事（一次调用、一次 `finish`）。
- 被这些实现体问到的三个私有助手（`the_model_this_call_names`、`candidate_bone_names`、`candidate_morph_names`，
  原来住在 `src/session/app_session.cpp`）也一起搬上去，原处留一行转发 —— 搬一个文件顺手拖走了另一个文件的三段。
- **没有** friend、**没有**新的 accessor、**没有**新的公开转发口：落地点在 HEAD 就已经是公开的
  （`git show HEAD:src/session/timeline.h | grep -n 'const View &view\|void take_the_view\|EditStack &undo_stack'`）：

```
624:    const View &view() const { return view_; }
627:    void take_the_view(View view) { view_ = std::move(view); }
729:    EditStack &undo_stack() { return undo_stack_; }
730:    const EditStack &undo_stack() const { return undo_stack_; }
```

## 2 git diff --stat 原文

```
$ git show --stat --oneline HEAD
8b2ce869 exp(e3): the edit actions move up and take the three values, not the session
 src/operators/CMakeLists.txt           |   1 +
 src/operators/edit_session_actions.cpp | 973 +++++++++++++++++++++++++++++++++
 src/operators/edit_session_actions.h   |  89 +++
 src/session/CMakeLists.txt             |   7 +-
 src/session/app_session.cpp            |  43 +-
 src/session/app_session_edit.cpp       | 889 +++---------------------------
 6 files changed, 1152 insertions(+), 850 deletions(-)
```

改动文件 6 个：2 个新的、4 个改的（其中 2 个是 CMakeLists）。**一个既有头文件都没动。**

## 3 新增了几个形参 / 几处落地点 / 几个返回类型

```
$ grep -o 'TimelineSession &the_run' src/operators/edit_session_actions.h | wc -l    -> 26
$ grep -o 'GizmoSession &gizmo'      src/operators/edit_session_actions.h | wc -l    -> 15
$ grep -o 'const DerivedStore &derived' src/operators/edit_session_actions.h | wc -l -> 1
```

- 函数 31 条（28 条原 `AppSession` 方法体 + 3 条拖过来的助手），**三份值之外的形参 43 个**：
  `TimelineSession &` 26 个、`GizmoSession &` 15 个、`const DerivedStore &` 1 个、`bool playing` 1 个。
- **落地点：新增 0 个。** 三份值里的两份（视图、编辑史）在 HEAD 就有出口，编辑数据的出口
  （`take_the_edit` / `LandTheEdit`）也在；这次搬运不需要在会话上再开一格。
- **返回类型：一个新形状都没加。** 28 条都还是 `AppOutcome`。变的是"谁收尾"：
  收尾原来写在实现体里 53 处（`finish(std::move(outcome), the_state(*this), &the_verdict_)`，全文件 53 次），
  现在是 28 道门各 1 次 —— 53 变成 28。

逐条（"三份值用到哪几份"读的是签名里有没有名字；无名的那一位就是实现体一格没碰）：

| 函数（HEAD 行号） | 三份值用到 | 三份值之外 |
| --- | --- | --- |
| set_frame (39) | 无 | TimelineSession |
| step_frame (53) | 无 | TimelineSession |
| build_ik_graph (83) | edit | TimelineSession |
| build_controllers (112) | edit | TimelineSession |
| collapse_controllers (153) | edit, history | TimelineSession |
| delete_model (211) | edit, view, history | TimelineSession, GizmoSession, DerivedStore |
| undo_or_redo (301) | edit | TimelineSession, GizmoSession |
| undo (338) / redo (341) | 无 | 转发 |
| select_index (345) | edit, view | TimelineSession, GizmoSession |
| select_bone (394) | 无 | 转发 |
| stand_on_the_model (399) | 无 | TimelineSession, GizmoSession |
| select_model (407) | edit | TimelineSession, GizmoSession |
| pick (434) | edit, view, history | TimelineSession, GizmoSession |
| discard_candidate_pose (489) | edit, view | TimelineSession, GizmoSession |
| hold_morph_weight (509) | edit, view, history | TimelineSession, GizmoSession |
| keypose (618) | edit, view, history | TimelineSession, GizmoSession, playing |
| finish_the_camera_key (695) | history | 无（声明里留着两格，实现体一格没用） |
| mouse_op (723) | edit | GizmoSession（TimelineSession 留着没用） |
| note_gizmo_outcome (755) | edit, view | TimelineSession |
| note_refusal (841) | 无 | 无 |
| AppPose::components (848) | 无 | 无 |
| selected_bone_index (860) | view | 无 |
| selected_bone_name (862) | 无 | GizmoSession |
| selected_bone_indices (864) | view | 无 |
| selected_morph_indices (871) | view | TimelineSession |
| the_morph_names_of (890) | 无 | TimelineSession |
| selected_bone_names (904) | view | TimelineSession |
| candidate_bone_names (app_session.cpp:558) | view | TimelineSession |
| candidate_morph_names (app_session.cpp:578) | view | TimelineSession |
| the_model_this_call_names (app_session.cpp:546) | 无 | TimelineSession |

由这张表直接数出来的：

- **31 条里 0 条是纯三份值的函数** —— 每一条至少还要一样东西。
- 三份值一份都不用的：6 条（`set_frame`、`step_frame`、`stand_on_the_model`、`note_refusal`、
  `the_morph_names_of`、`the_model_this_call_names`）。
- 三份值全都用上的：4 条（`delete_model`、`pick`、`hold_morph_weight`、`keypose`）。
- **26/31 条签名里带着 `TimelineSession &`**。实现体搬了地方，会话类型没有离开签名，
  只是从"第 0 个形参"变成"第 5 个形参"。0060 那一句「会话类型永不进签名」在这次搬运里没有做到。

## 4 哪些地方必须"往回问会话"（逐条，带原文）

行号都是 `git show HEAD:src/session/app_session_edit.cpp` 的行号。

### 4.1 三份值答得出的：32 处，搬动之后不再问会话

| 原文调用 | 处数 | 行号 | 换成了 |
| --- | --- | --- | --- |
| `timeline_session().edit()` | 9 | 227 279 355 426 530 588 873 894 906 | `edit` |
| `timeline_session().models()` | 11 | 213 247 308 311 348 409 414 417 517 623 727 | `edit.models()` |
| `timeline_session().undo_depth()` | 6 | 206 236 271 582 690 718 | `history.depth()` |
| `timeline_session().undo_cursor()` | 4 | 207 583 691 719 | `history.cursor()` |
| `timeline_session().gesture_override()` | 2 | 493 590 | `view.gesture()` |

### 4.2 三份值之外、只是读数：必须往回问会话

原文（摘录，行号在前）：

```
  55:    const int start = timeline_session().meta().start_frame;
  56:    const int live_end = static_cast<int>(timeline_session().timeline_end());
  58:    const int before = timeline_session().display_frame() >= 0 ? timeline_session().display_frame() : start;
  41:    timeline_session().go_to(static_cast<FrameIndex>(frame), timeline_session().the_start_point_of_the_preview());
  42:    if (!timeline_session().last_error().empty()) {
 228:    const ModelAsset &going_asset = *timeline_session().asset_of(target);
 232:    const std::string reference = timeline_session().model_reference(target);
 235:    const bool had_graph = timeline_session().has_ik_graph(target);
 359:    const DeformSkeleton &skeleton = timeline_session().asset_of(target)->skeleton;
 534:    const ModelAsset *instance = timeline_session().asset_of(target);
 561:        const FrameIndex live_before = timeline_session().timeline_end();
 563:        const EditOutcome written = apply_morph_edit_request(timeline_session(), edit, &timeline_session().carrier());
 878:    const ModelAsset &model = *timeline_session().asset_of(standing.index);
```

分类：`asset_of` 6 处（解析过的资产缓存，**不在三份值里**）、`model_reference` 4 处、`last_error` 4 处、
`display_frame` 3 处、`timeline_end` 3 处、`the_start_point_of_the_preview` 2 处、`meta` 1 处、
`has_ik_graph` 1 处、`carrier` 1 处（`CarrierVerdict` 是会话自己的一格）。

一句话：**三份值是数据，不是读数。** 每一处"这一帧是哪一帧、这份资产叫什么、这条读数算什么"都要回头问会话。

### 4.3 写三份值的那几道门：也不是落地点

```
 223:    timeline_session().clear_gesture_override();
 239:    if (!timeline_session().remove_the_model(target, &taken, &problem)) {
 305:    timeline_session().clear_gesture_override();
 310:        undo_direction ? timeline_session().undo(standing_before) : timeline_session().redo(standing_before);
 494:    timeline_session().clear_gesture_override();
 555:        timeline_session().clear_gesture_override();
 598:    timeline_session().set_gesture_override(candidate);
 600:    if (!timeline_session().beat_the_gesture(frame, &problem)) {
 601:        timeline_session().clear_gesture_override();
  90:    if (!timeline_session().build_ik_graph_from_model(target, force, &report, &problem)) {
 119:    if (!timeline_session().build_controllers_from_model(target, force, &report, &problem)) {
 160:    if (!timeline_session().collapse_controllers_into_plain_fk(target, &report, &problem)) {
```

13 处。这是这次实验最硬的一条读数：**搬家之后，写面没有变成落地点，仍然是从会话上开的那道门。**
其中 `clear_gesture_override` 5 次、`set_gesture_override` 1 次（写视图），
`remove_the_model` / `undo` / `redo` / `beat_the_gesture` / 三条 `build_*` /
`apply_morph_edit_request` 共 7 处（写编辑数据或编辑史，其中 `apply_morph_edit_request` 在第 563 行）。
0060 说"落地点由调用者在调用时递进来"，而这 13 处一处都不是落地点：它们收的是**整台会话**。

而且：`const EditStack &history` 在这 31 条签名里写不动（这符合 0061 的"写史只有三处"），
但 `undo` / `redo` 在同一台会话里写着编辑史 —— **"写不动"是靠形参的 const 做到的，
绕过去的办法是再收一台会话。**

### 4.4 别的对象

- `gizmo().*`：14 处（`run_op` 4、`stand_on_the_model` 3、`forget_the_gesture` 2、`selection` 2、
  `selected_bones` 2、`the_camera_is_the_write_target` 1、`selected_bone_name` 1、`clear_selection` 1）。
  其中 `selection()` / `selected_bones()` 是三份值答得出的（`view.selection()`），**写选择的那几条不是**：
  `run_op` / `stand_on_the_model` / `clear_selection` 写的是视图，而且它们顺手推世界。
- `derived_.assembly.forget_the_model(going_number)` 1 处（246）—— 宿主持有的派生存储，第九样东西。
- `playing()` 1 处（629）—— 工程层的一格。
- `the_state(*this)` 55 处 = 53 处 `finish(...)` + 2 处读到中间（455、606）。
  两处读到中间的，用三份值就够了：`now.selected_camera` / `now.selected_bone` / `now.selected_bones.size()`
  换成 `view.selection()`；`now.candidate_morphs` / `now.candidate_poses` 换成 `candidate_*_names(...)`。
  53 处收尾那一份，搬到 28 道门上各一次。
- 会话上的其它助手：`model_cell` 9、`the_current_model` 6、`the_model_this_call_names` 6、
  `selected_bone_name` 4、`selected_bone_names` 2、`candidate_bone_names` 2、`candidate_morph_names` 2、
  `apply_morph_edit_request` 1、`fill_edit` 3。其中 `model_cell` / `resolve_model_address` / `the_current_model`
  **自己的签名就收 `TimelineSession &`**（`src/session/model_address.h:26`、`src/session/readings.h:16`），
  于是"三份值的算子"要回头问的，是会话层里另一批同样拿会话的函数。

## 5 919 行去哪了

- 搬走的：`src/operators/edit_session_actions.cpp` 973 行里，去掉 25 行前导与 4 行收尾，**约 944 行是实现体**。
- 留在会话里的：`src/session/app_session_edit.cpp` **193 行**（含 include、注释、28 道门）。留下的理由只有两条：
  1. 28 个方法名是 `AppSession` 的公开/私有面，四个宿主（gui、cli、control、python 门）按名字调它；
  2. 门要做的那一件事恰好是三份值答不出的：`the_state(*this)` 这一份读数要读存盘点、会话代号、渲染设备
     （`src/session/readings.cpp:73-130` 那一串），以及写宿主那一格判词 `the_verdict_`。
- 净长：919 变成 944 + 193 = 1137 行（多 218 行），就是"门"的那一份开销。diff 上写作 1152 插入 / 850 删除。

## 6 编过花了 4 轮

| 轮 | 红的样子（原文摘录） |
| --- | --- |
| 1 | `app_session_edit.cpp(18,9): error: use of undeclared identifier 'edit_actions'`（新头把 31 条声明写在 `mmdm::session` 里，实现体写在 `mmdm::session::edit_actions` 里）+ `edit_session_actions.cpp(335,12): error: call to 'undo_or_redo' is ambiguous` |
| 2 | `app_session_edit.cpp(167,82): error: no member named 'pose_components'`；`(171,94): error: binding reference of type 'GizmoSession' to value of type 'const GizmoSession' drops 'const' qualifier` |
| 3 | 编译过、链接红：`mmdm_session.lib(app_session.cpp.obj) : error LNK2019: 无法解析的外部符号 ... mmdm::session::edit_actions::the_model_this_call_names(...)` —— 会话库调算子库，而会话库没链它 |
| 4 | `[OK] ...\build\mmdm.exe` |
| 5 | 提交时 pre-commit 重新格式化了两个文件（原文：`[pre-commit] formatted and re-staged: src/operators/edit_session_actions.cpp src/session/app_session_edit.cpp`），格式化之后再编一轮，仍 `[OK]` |

第 3 轮是这次实验最贵的一条：**边翻过来了，于是成环。** 为了让链接过去，改的是 `src/session/CMakeLists.txt`：

```
-target_link_libraries(mmdm_session PUBLIC mmdm_operators mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report
-  mmdm_bake mmdm_cpu_render)
+target_link_libraries(mmdm_session PUBLIC mmdm_operators mmdm_operator_implementations mmdm_core mmdm_io mmdm_eval
+  mmdm_physics mmdm_report mmdm_bake mmdm_cpu_render)
```

`mmdm_operator_implementations` 本来链 `mmdm_session`（它的声明表要收会话），现在反过来也链 ——
两个静态库互相依赖，靠链接器重复这两份解开。这不是"依赖转向"，这是**依赖成环**。

而且这条环**没有任何判据在看着**：`tests/src_read_audit.py` 的头一句是

> The audit hook: a case that opens a file under <repo>/src is red, and the red names who opened what.

判据不许打开 `src/` 下的文本，而链接边写在 `src/session/CMakeLists.txt` 里 ——
`grep -rn 'mmdm_operator_implementations' tests/*.py` 一条都没有。所以这次成环，
1490 条 fast 判据一条都不会叫；结构变了而读数全绿，是同一个事实的两面。

## 7 编过之后 fast 档的读数

```
$ mise run test --tier fast --no-build -j 4
[INFO] tier=fast jobs=4 pattern=test_*.py elapsed=367.0s perf=0
[RESULT] passed 1490, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 139 cases ...
#20261111T071528Z-fast-j4 fast ...@bd7ec983 ...\build\mmdm.exe (dirty=yes, branch=exp/e3-port, exe-sha256=21aa9abd..., cpus=14, stale=no)
counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

**红的形状：没有。** 1490 条一条不红、一条不跳。这次搬运在 fast 档上观察不到任何行为差别 ——
纯搬运该有的读数：代价全在类型与链接边上，不在行为上。

pre-commit 重新格式化之后再编的那一份 exe 上又跑了第二趟：

```
#20261111T072318Z-fast-j4 fast ...@8b2ce869 ...\build\mmdm.exe (dirty=yes, branch=exp/e3-port, exe-sha256=21aa9abd7a91eba46df6677abbb250693522b24a3eaded2e94ff6788cb4b024b, cpus=14, stale=no)
counts: cases=1490 passed=1490 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

两趟的 `exe-sha256` 是同一串，`21aa9abd...`：格式化一个字节的产物都没改。

搬动之前的 baseline 没有另跑一遍：前一提交 `bd7ec983` 之后"全量档绿"写在 `329d9592` 的提交里，
这一条是引用，不是这一趟量出来的。

## 8 为了让编过，我改了主干什么（逐条，为什么）

1. `src/operators/CMakeLists.txt`：把 `edit_session_actions.cpp` 加进 `mmdm_operator_implementations`。
   新实现体要落在算子层里，就得是那一层的源文件。
2. `src/session/CMakeLists.txt`：`mmdm_session` 加链 `mmdm_operator_implementations`。理由与代价见第 6 节。
3. `src/session/app_session_edit.cpp`：919 行实现体换成 28 道门，门的签名一个都没变。
4. `src/session/app_session.cpp`：`the_model_this_call_names` / `candidate_bone_names` /
   `candidate_morph_names` 的实现体换成一行转发（`6 insertions(+), 37 deletions(-)`）。理由：搬家后的实现体
   问的就是它们，而它们的实现体里读的是会话（`the_current_model(timeline_session())`、`asset_of`、`gesture_override`）。
5. 新头里的命名空间从 `mmdm::session` 改成 `mmdm::session::edit_actions`（第 1 轮的红）。
6. `selected_bone_name` 收 `const GizmoSession &`（第 2 轮的红）。读数：读"选中的骨叫什么"要一台 gizmo，
   而 `AppSession::selected_bone_name() const` 手上只有 `const GizmoSession &` —— 一个只读的方法，
   为了读一格名字，要的是那台能改会话的对象。
7. 补上 `pose_components` 的声明（第 2 轮的红）。

**没有改**：任何既有头文件、任何测试、任何判据、`AppSession` 的公开签名。

## 9 再搬 8 个同类文件要付一样的多少工作（估算与依据）

依据全部来自本文件这一份读数（919 行原实现变成 944 行新实现 + 193 行门 + 43 个形参 + 4 轮编译 + 1 次链接成环）：

- 每 100 行原实现约合 103 行新实现 + 21 行门 + 4.7 个"三份值之外"的形参。
- 每份 1 到 4 轮编译（本文件 4 轮；第 1、2 轮是这一族第一次搬才会犯的错，第 3 轮的链接环一次性付过）。

按 `src/session` 里剩下那批（HEAD 行数）：

```
  1210 gizmo_session_ops.cpp        680 app_session.cpp          656 app_session_load.cpp
   667 gizmo_session.cpp            618 gizmo.cpp                473 app_session_readings.cpp
   446 app_session_view.cpp         371 gizmo_session_controllers.cpp  319 gizmo_session_keypose.cpp
   189 app_session_keys.cpp         124 gizmo_session_camera.cpp      121 gizmo_session_panel.cpp
   108 app_session_rows.cpp          35 gizmo_upload_evidence.cpp      28 app_session_derived.cpp
```

- 8 个 `app_session_*` 同族剩下的合计约 **2,580 行**，约合 **2,660 行新实现 + 550 行门 + 120 个形参**、
  6 个文件级 diff；链接环已经付过，每个文件 1 到 3 轮编译。
- 若把 `gizmo_session_*` / `gizmo.cpp` 那 8 个（约 2,847 行）算进来，量级相同（约 2,930 + 600 行），
  **但形参会明显更多**：那批文件写编辑数据走的是写回缝（`motion_edit_operator.cpp` 的 `land`）与
  `timeline.take_the_edit`，还要 `World` / `Evaluator` / 物理报告，三份值之外的东西比这个文件多一层。

三条会让它不线性的读数（本文件里已经出现）：

1. **26/31 条签名带着 `TimelineSession &`。** 照同一套做法再搬 8 个文件，这个比例不会降 ——
   除非先把"资产缓存、世界与求值、派生存储、工程层"从会话里拆出去，而那件事不在"搬实现体"的范围内。
2. **写面 13 处没有一处是落地点。** 只要实现体还从会话上开门写值，"落地点"就只是读的那一半有了。
3. **拖带**：搬这一个文件顺手拖走了另一个文件的三段助手（43 行 diff）。8 个文件会各拖走几段，
   而 `the_current_model` / `model_cell` / `resolve_model_address` 这一类助手的签名本身就是
   `TimelineSession &`，它们要么跟着搬，要么每条新实现体都继续回头问。
