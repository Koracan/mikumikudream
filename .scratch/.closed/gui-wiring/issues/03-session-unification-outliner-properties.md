# 03: 会话归一 + 大纲 + 属性面板（选择双向同步与位姿就地编辑）

**What to build:** 窗口里**只有一份 Scene**（借内层会话，不许两份漂），大纲列出模型与骨骼、选中与视口双向同步，属性面板显示选中骨**当前帧**的位姿并可就地编辑（写回**只能**走缝），`打关键帧` 接上。

**Blocked by:** 02

**Status:** done（实现 commit `4ce3028`；逐条验收的原始输出、两条反证的红/绿、计数账与没做成的事都在下面 §Comments）

## 为什么这一票有"会话归一"这一半

票 01 的 §11 如实登记了一条偏离：`AppSession` 只持有 `TimelineSession`、**没有**持有 `GizmoSession`，
因为 `GizmoSession` **自己内部**装一份 `TimelineSession`（`open()` 会再读一遍盘）——窗口同时持有两个 =
**两份 Scene 必然漂**（本仓点名的缺陷形状）。本票接拾取/拖拽与选中同步，正是必须解决它的时候：
**先把会话归一，再拿它做面板**。别把"两份会话"带进 04。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/gizmo_session.{h,cpp}`（改） | 唯一的会话访问器 `TimelineSession& timeline()` + 一个"**借用**外部会话"的装载口（`open(TimelineSession&, request)` 之类）⇒ 它**不再自建第二份**会话 |
| `src/gui/app_session.{h,cpp}`（改） | 持有 `GizmoSession`，自己那份 `session_` 改成**借**内层那一份；新命令：`keypose(...)`、`edit_pose(...)`（经缝）、`pick(px,py)`、`select_bone` 与拾取**同一条命令** |
| `src/gui/outliner.{h,cpp}`（新） | 大纲树（模型 → 骨骼两级；行**现读**会话，不是缓存一份名单） |
| `src/gui/properties_panel.{h,cpp}`（新） | 选中骨的位姿字段（当前帧现读；编辑 ⇒ 一条命令 ⇒ 缝 ⇒ 一步撤销） |
| `src/gui/shell.{h,cpp}`（改） | 面板换成真的；`打关键帧` 的 `ticket` 3 → 0（**只有这一格变**） |
| `src/gui/main.cpp`（改） | 新 op（拾取 / 选中 / 改一个数 / 打键）；既有语义不变 |
| `tests/test_61_outliner_and_properties.py`（新） | 正控 + 失败路径 + 至少两条反证 |
| `docs/build/qt-gui.md`（追加一节） | 会话归一为什么这么做、面板判据、怎么手工看 |

## 验收清单

- [ ] **一份 Scene**：窗口里没有任何第二条 `TimelineSession`。判据（会红的路）：让 `GizmoSession` 再自建一份（或在 `AppSession` 里另开一个），"经视口拖一次之后，`gizmo.timeline().edit_digest()` 与窗口结论里的 digest **逐字相同**"那条必须红。
- [ ] 大纲：行数 = 1 个模型 + N 根骨（N 现读会话）；点第 k 行 ⇒ 会话 `selected_bone = k`（**经命令**，不是只改控件）。
- [ ] 视口拾取 ⇒ 大纲选中行跟着变（同一条命令、同一个结论；探针读的就是它）。
- [ ] 属性面板：显示选中骨**当前帧**的位置/旋转（从求值器现读，不是缓存的一份）；改一个数 ⇒ **经 `apply_edit_request()`** 写进动作 ⇒ `undo` 一步回到原值（栈的 depth/cursor 有账）。
- [ ] 失败路径（每条都要用例）：没选中骨就改数 / 打键 / 越界帧 / 不存在的骨名或下标 / 空栈 undo ⇒ 点名 + rc 非零 + 不留半个产物。
- [ ] `打关键帧`（`mmdm_action_keypose`）接上：把**当前帧看见的姿态**写成键，undo/redo 走既有栈，第 0 帧就是写下的姿态（spec 用户故事 9）。
- [ ] 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿），至少两条、共用同一个判据函数：
      A 让属性面板**直接改 Scene**（绕过缝）⇒ 既有的 `$MMDM_EDIT_BYPASS=direct-write` 那条反证必须红；
      B 让大纲的选中**只改控件状态**（不进会话结论）⇒ 「选中必须出现在结论里」那条红。
- [ ] 契约：`key_widgets()` 若新增控件，全仓更新 `key widgets=13` / `13/13` 的每一处钉（含便携包用例）并在票面解释每一处数字变化；动作清单只有 `打关键帧` 那一格从 3 变 0；不许新增 skip。
- [ ] 上限：`导出烘焙 VMD`（票 05）继续点名拒绝；视口的真像素尺寸与上传账本（`Viewport::uploads()`）是**票 04** 的活，本票不许顺手做。
- [ ] 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面贴原始行 + 计数账。

## 纪律

1. **ADR-0007**：面板上每个动作都是算子或无头函数；控件只接线。
2. **唯一的写回点**是 `gui/edit_seam.h` 的 `apply_edit_request()`；**一份 Scene**（票 16 的反证钉着这两条）。
3. **ADR-0012**：一次手势 = 一步撤销（连续拖拽合并成一步，`UndoGesture`）；物理与求值结果永不进栈。
4. 路径/日志一律仓库相对；有源码改动就重新构建；需要 miku / lamb 的用例缺了就**红**并给取回命令（不 skip、不提交）。

## 提示

- 已有的鼠标入口：`GizmoSession::press/move/release`、`hit_test`、`press_grab`（`src/gui/gizmo_session.h` 的 340–380 行）；
  "这一抓是不是接管 IK 骨"的判定在它内部（`takeover_subject_of`）—— 别在 GUI 里再写一份。
- 选择/拾取的几何：`src/gui/selection.h`（`pick_bone` 之类）、`src/gui/gizmo.h`（手柄命中）。
- 会话状态摘要（判据的锚）：`TimelineSession::edit_digest()`、`undo_stack()`、`scene()`。
- 票 01 的成果（`AppSession` 命令面 + `AppOutcome` + `app_actions()` + `--window-probe` + `check_window_op()`）接着走。

## Comments

### 1. 交付物 / 分支 / 基线 / commit

* **分支**：`impl/gui03-session-unification`，从 **master @ `cae8bb7`**（已含票 01、票 02）长出来。
* **工作树**：`.dsh/wt/t-gui03`（`.dsh/wt/t-gui01` / `.dsh/wt/t-gui02` 一行都没动；主检出的 HEAD 也没动）。
* **实现 commit**：`4ce3028`（票面 commit 是本文件的这一节）。
* 构建：`MSYS_NO_PATHCONV=1 cmd /c "set MMDM_QT_ROOT=<主检出>\.dsh\qt\6.11.2\msvc2022_64&& tools\build.bat"`
  （Qt 走 `dsh_root` 的定位；不设 `MMDM_QT_ROOT` 时 `src/gui` 根本不进配置 —— 那会"绿"得很假）。

| 文件 | 作用 | 本轮的实证 |
|---|---|---|
| `src/gui/gizmo_session.{h,cpp}`（改） | 会话归一：`adopt(TimelineSession&, request)` + `TimelineSession& timeline()`（**借用**，本类**不再持有**会话）；`validate_request()` 是**静态**的（窗口换上来之前先问）；`pose_fields()` / `edit_pose_component()`（键空间换算与 keypose/拖拽同一份，写回仍只有 `apply_edit_request()`）；`open_own_gizmo_session()` 是命令行那两条路在**栈上**开一份的入口 | ① 的原始行；`--gizmo-dump` / `--gizmo-probe` / `--gizmo-window` 全部照旧绿（test_16/18/34/40） |
| `src/gui/app_session.{h,cpp}`（改） | 窗口持有**唯一**那份 `TimelineSession`（`session_`），装载成功后借给操作器会话（失败 ⇒ 旧的连借条一起原样留着）；选择状态只有一份（住在 `GizmoSession::selection_`，本类删掉 `selected_bone_` / `selected_bone_name_`）；新命令 `pick` / `select_model` / `edit_pose` / `keypose` / `mouse_op` / `refuse`；`select_index()` 是"选择落地"唯一一份结论拼写 | ② ③ ④ ⑥ 的原始行 |
| `src/gui/outliner.{h,cpp}`（新） | 大纲：行**现读会话**（行 0 = 模型、行 r ≥ 1 = 骨 r-1，共 `1 + N` 行）；点一行 = 一条命令（控件只把"点了第几行"交给回调）；行号不存在 ⇒ 点名拒绝 | ② ③ 的 `[OUTLINE]` 行 + 反证 2 |
| `src/gui/properties_panel.{h,cpp}`（新） | 属性面板：七个数值框（`mmdm_prop_px` … `mmdm_prop_rw`，名单 = `pose_components()`）+ 票 01 那个 `mmdm_properties_state` 标签留在原处；显示选中骨**当前帧**的键空间位姿（现读求值器）；改一个数 ⇒ 回调 ⇒ 一条命令 ⇒ 缝 | ④ 的 `[PROPS]` 行 + 反证 1 |
| `src/gui/shell.{h,cpp}`（改） | 两块面板换成真的（**控件树一个字没变**：仍然粘在 `mmdm_outliner_tree` / `mmdm_properties_body` 上）；两条接线（点一行 / 改一个数）；`run_window_op` 的五种新 op；`打关键帧` 的 `ticket` 3 → 0 | ② ④ ⑥ + `--smoke-test` 13/13 |
| `src/gui/main.cpp`（改） | 探针：`[PROPS]` / `[OUTLINE]` / `[GIZMO]` 三行**活控件**字据（`[STEP]` / `[STATUS]` / `[PANEL]` 的 schema 一个字没变）+ 新 op 的语法与 `--help` | 全部原始行 |
| `tests/test_61_outliner_and_properties.py`（新） | 35 条：正控 + 失败路径 + 两条反证（走**同一个**判据函数 `assert_op_invariant`） | `Ran 35 tests / OK / 跳过 0 条` |
| `docs/build/qt-gui.md`（追加一节） | 会话归一为什么这么做、面板判据、怎么手工看 | 见该节 |

### 2. 逐条验收（原始输出）

**① 一份 Scene（窗口里没有任何第二条 `TimelineSession`）**

```text
$ build\mmdm_gui.exe --window-probe --window-op open-model:assets/fixtures/single-joint-pendulum.pmx \
    --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd \
    --window-op frame:0 --window-op select:1 \
    --window-op grab:translate:world:axis:0:640,780:640,700
[STEP] window op 4 grab:translate:world:axis:0:640,780:640,700 ok=1 status=ok action=grab_viewport command=grab_viewport log_delta=1 log_lines=5 upload=bc92c1ff8f39f728c3b21000c39198f934b23ddcdc6ed05f647488a14990c119 … state=… undo_depth=1 undo_cursor=1 selected_bone=1 selected_name='支点' bones=4 … message=视口鼠标（grab_viewport）：像素 (640, 780) -> (640, 700)、骨 #1 '支点'、手柄 translate_y、这一次拖拽的变换 7ba7f7756b21e718525292ddb57c67e86f5dcd0f98ee86322a3c741574497880；写回缝：算子 'motion_set_key' status=ok wrote_edit=1 上传字节变了=1
[GIZMO] window op 4 gizmo_digest=437024c25ea63a206f8ff18ed58e67e2a5a3fcbb1fbe3c0e6a14482648112800 conclusion_digest=437024c25ea63a206f8ff18ed58e67e2a5a3fcbb1fbe3c0e6a14482648112800 digest_same=1 gizmo_upload=bc92c1ff8f39f728c3b21000c39198f934b23ddcdc6ed05f647488a14990c119 conclusion_upload=bc92c1ff8f39f728c3b21000c39198f934b23ddcdc6ed05f647488a14990c119 upload_same=1 edit_attempted=1 edit_wrote=1 edit_bypassed=0 edit_operator=motion_set_key edit_translation=1 edit_rotation=0
[OK] gui window probe: actions=14 ops=5 log_lines=5（每条 trigger 恰好一行；会话状态与要上传的那批字节的 sha256 见上）
```

判据（`tests/test_61_outliner_and_properties.py` 的 `OneSceneTest`）三条一起判，缺一条都算空转：
① 这一次拖**真的写了**（`edit_wrote=1`、栈 0→1、要上传的字节从 `459c46be…` 变成 `bc92c1ff…`）；
② 操作器会话那一份的 `edit_digest()` 与**窗口结论里**的 digest 逐字相同（`digest_same=1`）；
③ 两边装配出来的字节也逐字相同（`upload_same=1`）。每条 op 都判一遍
（`test_every_op_keeps_the_two_sides_of_the_single_session_equal`）。
拖之前的基线是第 3 条 op（`select:1`）的 `fbe5cec3…` —— 与拖之后**不同**，所以"相同"这两个字不是在比两个都没变的空值。

**② 大纲：行数 = 1 模型 + N 骨；点第 r 行 ⇒ `selected_bone = r-1`（经命令）**

```text
[OUTLINE] window op 2 rows=5 session_bones=4 rows_matched=1 selected_row=3 row_bone=2 conclusion_bone=2 selected_name='棒' matched=1
[STEP]  window op 2 outline:3 ok=1 status=ok action=mmdm_outliner_tree command=select_bone log_delta=1 … selected_bone=2 selected_name='棒' …
[OUTLINE] window op 3 rows=5 session_bones=4 rows_matched=1 selected_row=1 row_bone=0 conclusion_bone=0 selected_name='全ての親' matched=1
[OUTLINE] window op 4 rows=5 session_bones=4 rows_matched=1 selected_row=0 row_bone=-1 conclusion_bone=-1 selected_name='単関節振り子' matched=1
[STEP]  window op 4 outline:0 ok=1 status=ok action=mmdm_outliner_tree command=select_model log_delta=1 … selected_bone=-1 …
```

* 行的映射是**唯一一份**（`OutlinerPanel::bone_for_row`）：行 0 = 模型、行 r ≥ 1 = 骨 r-1。
  点第 r 行 ⇒ 结论里 `selected_bone = r-1`（**经命令**：`command=select_bone`、`log_delta=1`、
  结论里点着那根骨的名字）；点第 0 行 ⇒ `select_model`（骨的选择清空，`selected_bone=-1`）。
* 行数 `rows=5 = 1 + session_bones=4`（`rows_matched=1`）；真资产那一份 `rows=207`（206 根骨）。
* 行号不存在：`outline:9` ⇒ rc=1 + 点名
  「大纲第 9 行**不存在**（活控件里现在有 5 行；第 0 行是模型、第 r 行是骨 r-1，会话里的骨数 4）」。
* 判据读的是**活控件**的当前行（`selected_row` / `row_bone` / `selected_name`），不是源码里的一句话。

**③ 视口拾取 ⇒ 大纲选中行跟着变（同一条命令、同一个结论）**

```text
[STEP]  window op 5 pick:640,780 ok=1 status=ok action=pick command=pick log_delta=1 … selected_bone=1 selected_name='支点' … message=选中骨 #1 '支点'（视口拾取与大纲点行落地的是**同一个** selected_bone、同一个结论）；像素 (640, 780)：候选 4 根 / 命中 1 根、判据 bone、t=26.5543613
[OUTLINE] window op 5 rows=5 session_bones=4 rows_matched=1 selected_row=2 row_bone=1 conclusion_bone=1 selected_name='支点' matched=1
```

* 像素 `(640, 780)` 的来源写在测试里（`--gizmo-dump` 的 `handle_hit` 候选：骨 #1 `支点` 的世界位置
  `(0, 1, 0)` 投影到 `(640, 804.591736)`，沿 `translate_y` 手柄往上 24 像素）。它是**输入**，
  不是期望值；期望值是"命中之后大纲那一行也亮"。
* 点空处（`pick:5,5`）：**ok=1**（点空处就是没选中，不是失败）但**点名**
  「没命中任何骨…⇒ 选择清空」，而且真的把选择清掉了（大纲回到模型那一行）。

**④ 属性面板：显示选中骨当前帧的位姿；改一个数 ⇒ 缝 ⇒ 一步撤销**

（a）现读（同一根骨换一帧；§open-model / open-motion / select:1 / frame:0 / frame:5§）
```text
[PROPS] window op 2 bone=1 name='支点' frame=0 has_bone=1 fields=7 matched=1 live=[px:0,py:0,pz:0,rx:0,ry:0,rz:0,rw:1] conclusion=[px:0,py:0,pz:0,rx:0,ry:0,rz:0,rw:1] pose_line=骨 #1 '支点' 第 0 帧的位置 / 旋转（键空间：写回去的就是这些数）
[PROPS] window op 4 bone=1 name='支点' frame=5 has_bone=1 fields=7 matched=1 live=[px:0,py:-0.076845,pz:0.037587,rx:0.019349,ry:0,rz:0,rw:0.999813] conclusion=[px:0,py:-0.0768447071,pz:0.0375866853,rx:0.0193491168,ry:0,rz:0,rw:0.999812782] pose_line=骨 #1 '支点' 第 5 帧的位置 / 旋转（键空间：写回去的就是这些数）
```

（b）改一个数 ⇒ 缝 ⇒ 一步撤销（§open-model / open-motion / select:1 / frame:0 / pose:pz:2 / undo / redo§）
```text
[STEP]  window op 4 pose:pz:2 ok=1 status=ok action=mmdm_properties_body command=edit_pose log_delta=1 log_lines=5 upload=7153574506dbbb1775410f1e440193de755a5436b8077cbcde0cfbfd56b4a834 viewport=7153574506dbbb1775410f1e440193de755a5436b8077cbcde0cfbfd56b4a834 upload_vertices=24 upload_indices=72 upload_frame=0 state=… undo_depth=1 undo_cursor=1 selected_bone=1 selected_name='支点' bones=4 … message=改数（pz = 2）：骨 #1 '支点' 第 0 帧写进动作（经**写回缝**的算子 'motion_set_key'：status=ok、wrote_edit=1、覆盖 平移分量、产物 539 字节 sha256=2d664638a50fd623fd4a6af29675193fc64bbb38029dcb8f9dbbd541211feab5；撤销栈 depth 1 / cursor 1）
[PROPS] window op 4 bone=1 name='支点' frame=0 has_bone=1 fields=7 matched=1 live=[px:0,py:0,pz:2,rx:0,ry:0,rz:0,rw:1] conclusion=[px:0,py:0,pz:2,rx:0,ry:0,rz:0,rw:1] pose_line=骨 #1 '支点' 第 0 帧的位置 / 旋转（键空间：写回去的就是这些数）
[GIZMO] window op 4 gizmo_digest=2f34a97bc2fcadd896832dce00842942e619beaf53d17b6ff3d05aa6e8cd8e77 conclusion_digest=2f34a97bc2fcadd896832dce00842942e619beaf53d17b6ff3d05aa6e8cd8e77 digest_same=1 gizmo_upload=7153574506dbbb1775410f1e440193de755a5436b8077cbcde0cfbfd56b4a834 conclusion_upload=7153574506dbbb1775410f1e440193de755a5436b8077cbcde0cfbfd56b4a834 upload_same=1 edit_attempted=1 edit_wrote=1 edit_bypassed=0 edit_operator=motion_set_key edit_translation=1 edit_rotation=0
[GIZMO] window op 5 gizmo_digest=fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4 … digest_same=1 gizmo_upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 … upload_same=1 edit_wrote=0
[GIZMO] window op 6 gizmo_digest=2f34a97bc2fcadd896832dce00842942e619beaf53d17b6ff3d05aa6e8cd8e77 … digest_same=1 gizmo_upload=7153574506dbbb1775410f1e440193de755a5436b8077cbcde0cfbfd56b4a834 … upload_same=1 edit_wrote=0
[STEP]  window op 5 undo ok=1 status=ok action=undo command=undo log_delta=1 … undo_depth=1 undo_cursor=0 … upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 … message=撤销 'panel-edit'：1 条 delta；depth 1 -> 1，cursor 1 -> 0（一步 = 一次手势）
[PROPS] window op 5 bone=1 name='支点' frame=0 has_bone=1 fields=7 matched=1 live=[px:0,py:0,pz:0,rx:0,ry:0,rz:0,rw:1] conclusion=[px:0,py:0,pz:0,rx:0,ry:0,rz:0,rw:1] pose_line=骨 #1 '支点' 第 0 帧的位置 / 旋转（键空间：写回去的就是这些数）
[STEP]  window op 6 redo ok=1 status=ok action=redo command=redo log_delta=1 … undo_depth=1 undo_cursor=1 … upload=7153574506dbbb1775410f1e440193de755a5436b8077cbcde0cfbfd56b4a834 … message=重做 'panel-edit'：1 条 delta；depth 1 -> 1，cursor 0 -> 1（一步 = 一次手势）
[PROPS] window op 6 bone=1 name='支点' frame=0 has_bone=1 fields=7 matched=1 live=[px:0,py:0,pz:2,rx:0,ry:0,rz:0,rw:1] conclusion=[px:0,py:0,pz:2,rx:0,ry:0,rz:0,rw:1] pose_line=骨 #1 '支点' 第 0 帧的位置 / 旋转（键空间：写回去的就是这些数）
```

* **现读**：同一根骨从第 0 帧换到第 5 帧，面板上那七个数跟着变（`py/pz/rx/rw` 四个数都不同）；
  `[PROPS]` 行把"活控件里的数"与"结论里的数"并排印出来，`matched=1` 是逐字比出来的。
* **改一个数**：`pz` 0 → 2；栈 `depth/cursor 0/0 → 1/1`；算子 `motion_set_key`、`wrote_edit=1`、
  `edit_translation=1 / edit_rotation=0`（这一次只覆盖平移分量）；要上传的字节从 `459c46be…` 变成
  `7153574506db…`（画面真的跟着动）。
* **undo 一步回到原值**：`[PROPS]` 行里 `live=[…pz:0…]`（活控件里那个数真的回去了）、
  `gizmo_digest` 回到改之前那一份、要上传的字节回到 `459c46be…`、游标 `1 → 0`（`depth` 不动）；
  `redo` 把它放回去（游标 `0 → 1`、字节又变回 `7153574506db…`）。
* **旋转分量**（`pose:ry:0.25`）：`edit_rotation=1 / edit_translation=0`，消息里写「覆盖 旋转分量」，
  undo 之后 `ry` 回到原值。
* 真资产（`.dsh/tda/miku.pmx` + `.dsh/lamb/lamb-long.vmd`，**缺了红**）：206 根骨上
  `select:2` + `pose:py:1.25` + `undo` 照样成立（`live=[…py:1.25…]`、栈 1/1 → 1/0、undo 之后回到
  `py:-0.337962`）。

**⑤ 失败路径（每条点名 + rc 非零 + 不留半个产物）**

| 用例 | rc | 结论 | 盘/会话的账 |
|---|---|---|---|
| `pose:pz:1`（**还没有会话**） | 1 | `ok=0 status=refused`「改数（pz = 1）：还没有会话（先 File → 新建工程 / 导入 PMX · VMD）—— 没有动作可写」 | 没有会话可动 |
| `pose:pz:1`（**没有选中骨**） | 1 | `ok=0 status=refused`「…**还没有选中骨** —— 这个数要写在哪一根骨上？…大纲第 0 行是**模型**，不是骨」 | `depth=0 cursor=0`、字节不动、`has_bone=0` |
| `trigger:mmdm_action_keypose`（没有选中骨） | 1 | `ok=0 status=refused`「打关键帧：**还没有选中骨** —— 把**哪一根**骨这一帧看见的姿态写成键？…」 | `depth=0 cursor=0` |
| `pose:zz:1`（不认识的分量） | 1 | `ok=0 status=refused`「分量名 'zz' 认不出来（只认 px / py / pz / rx / ry / rz / rw）」 | `depth=0 cursor=0` |
| `pose:pz:abc`（值不是数） | **2**（解析期） | 「pose 的值要一个十进制数（拿到 'abc'）」+ 语法清单 | 一个 op 都没跑 |
| `keypose:no-such-bone`（不存在的骨名） | 1 | `ok=0 status=refused`「keypose 点名的骨 'no-such-bone' 不在模型里（这个模型有 4 根骨）」 | `depth=0 cursor=0` |
| `keypose:支点:41`（越界帧） | 1 | `ok=0 status=refused`「第 41 帧不在 [start, end] = [0, 40] 里…越界的擦洗不许静默夹取」 | `depth=0 cursor=0` |
| `frame:41`（越界帧 / 面板那条路） | 1 | `ok=0 status=refused`同上 | 会话停在第 0 帧、面板那一行还是第 0 帧 |
| `outline:9`（不存在的行） | 1 | `ok=0 status=refused`「大纲第 9 行**不存在**（活控件里现在有 5 行…）」 | `selected_bone=-1`、`depth=0` |
| `undo`（**空栈**：改一次 + undo 之后再 undo） | 1 | `ok=0 status=refused`「撤销栈：没有可撤销的一步（depth=1，cursor=0）…」 | 游标不动、`pz` 仍是 0 |

**⑥ `打关键帧`（`mmdm_action_keypose`）：ticket 3 → 0，写的是"这一帧看见的姿态"，undo/redo 走既有栈**

```text
[OK]   window action mmdm_action_keypose found=1 objectName=mmdm_action_keypose menu=mmdm_menu_edit command=keypose ticket=0 label=打关键帧
[STEP] window op 4 trigger:mmdm_action_keypose ok=1 status=ok action=mmdm_action_keypose command=keypose log_delta=1 log_lines=5 upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 … undo_depth=1 undo_cursor=1 selected_bone=3 selected_name='先端' bones=4 … message=打关键帧：骨 #3 '先端' 第 0 帧写下一个键（经**写回缝**的算子 'motion_set_key'：wrote_edit=1、产物 650 字节 sha256=10094e8fd6f548ff3f908ec855bf44b9420c38d38b2b049809e4c41938fbf032；这一帧的姿态 sha256 989bf7cfb1610a929b3defebfc393b473a6823aeb6f24d7a3cf514bd52c7c487 -> 989bf7cfb1610a929b3defebfc393b473a6823aeb6f24d7a3cf514bd52c7c487（相同 ⇒ 你看见的那一帧没有被这次打键改掉）；撤销栈 depth 1 / cursor 1）
[STEP] window op 5 undo ok=1 status=ok action=undo command=undo log_delta=1 … undo_depth=1 undo_cursor=0 … message=撤销 'keypose'：1 条 delta；depth 1 -> 1，cursor 1 -> 0（一步 = 一次手势）
[STEP] window op 6 redo ok=1 status=ok action=redo command=redo log_delta=1 … undo_depth=1 undo_cursor=1 … message=重做 'keypose'：1 条 delta；depth 1 -> 1，cursor 0 -> 1（一步 = 一次手势）
```

* 写键**真的发生了**（`edit_wrote=1`、栈 0→1、摘要变了），而**第 0 帧的七个数逐字不变**
  （`[PROPS]` 的 `conclusion` 前后相同）、要上传的那批字节也不变（`459c46be…`）——
  "看见什么就写下什么"（正控在骨 #3 `先端` 上做：它一把键都没有，所以这是真的插了一把键）。
* 失败路径三条：没有选中骨 / 不存在的骨名 / 越界帧（见上表）。

**⑦ 契约（别人的数字一个都没动）**

```text
$ build\mmdm_gui.exe --smoke-test
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6
```

* `key_widgets()` **一条都没加**（13/13 照旧）：两块面板是**粘在既有的** `mmdm_outliner_tree` /
  `mmdm_properties_body` 上（面板内部那七个数值框不是 `key_widgets()` 的条目）。
  于是全仓那 7 处 `13/13` / `key widgets=13` 的钉（`test_06`:388、`test_15`:672、`test_16`:897、
  `test_18`:588、`test_34`:653、`test_59`:265、`test_60`:600 + `docs/build/portable.md`:61、
  `docs/build/qt-gui.md`）**一个都不用改**（逐个跑过：见下）。
* 动作清单里**只有「打关键帧」那一格**从 3 变成 0（14 项里其余 13 项一字不改）——
  `test_59` 的 `ACTIONS` 与 `test_60` 的 `ACTIONS` 各自只有那一格变，且两处都改成 `ticket=0`。
* 票 05（`导出烘焙 VMD`）继续**点名拒绝**：`ticket=5` + `status=not-implemented` +
  「这一票还没做（票 05）」（本票一行都没碰它）。
* `Viewport::uploads()` 与真控件的像素尺寸：**一个字都没动**（`git show --stat` 里没有
  `src/gui/viewport.*`）—— 那是票 04 的活。

### 3. 反证 1（会话归一）与反证 2（大纲选中）—— 两条都真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿

两条反证走**同一个**判据函数（`tests/test_61_outliner_and_properties.py` 的 `assert_op_invariant`：
① `log_delta == 1`（真的接上了会话）② `ok/status` ③ 失败要点名 ④ 大纲**活控件**的当前行 ==
结论里的 `selected_bone` ⑤ 面板活控件里的七个数 == 结论里的七个数 ⑥ 编辑类的 digest/栈的账）。

**反证 1：在 `AppSession` 里"另开一个"会话交给操作器会话（= 两份 Scene，本仓点名的缺陷形状）**

改法（`src/gui/app_session.cpp` 的 `load()` 里，正常装载照旧、adopt 之后**再加一句**"另开一份、改借它"）：

```text
    gizmo_twin_ = std::make_unique<TimelineSession>();
    if (gizmo_twin_->open(request, &twin_error)) { gizmo_twin_->go_to(...); gizmo_.adopt(*gizmo_twin_, gizmo_request); }
```

重建后（`tools\build.bat`）跑 `tests/run_all.py --pattern test_61_outliner_and_properties.py`：

```text
[GIZMO] window op 4 gizmo_digest=437024c25ea63a206f8ff18ed58e67e2a5a3fcbb1fbe3c0e6a14482648112800 conclusion_digest=fbe5cec3ec6f6fa91ff14dd10ac0b62dda30e1a67e4c3d8596e6cb7292f7e4f4 digest_same=0 gizmo_upload=bc92c1ff8f39f728c3b21000c39198f934b23ddcdc6ed05f647488a14990c119 conclusion_upload=459c46be2dc6c7f1cb5fad8e697f72e047cc65163d83cb54ba9fb730e21167b4 upload_same=0 edit_attempted=1 edit_wrote=1 edit_bypassed=0 edit_operator=motion_set_key edit_translation=1 edit_rotation=0
FAIL: test_every_op_keeps_the_two_sides_of_the_single_session_equal (test_61_outliner_and_properties.OneSceneTest.…)
FAIL: test_the_drag_really_edited_the_session (test_61_outliner_and_properties.OneSceneTest.…)
FAIL: test_the_gizmo_session_and_the_window_conclusion_are_the_same_session (test_61_outliner_and_properties.OneSceneTest.…)
FAIL: test_changing_one_number_goes_through_the_seam_and_the_stack_grows_by_one (test_61_outliner_and_properties.PropertiesPanelTest.…)
FAIL: test_the_menu_item_writes_the_visible_pose_at_frame_zero (test_61_outliner_and_properties.KeyposeTest.…)
…（共 13 条红）
Ran 35 tests in 16.739s
FAILED (failures=13)
```

**还原那一处 → 重建 → 绿**：

```text
Ran 35 tests in 15.400s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
```

**反证 2：大纲的选中"只改控件状态"（不进会话结论）**

改法（`src/gui/shell.cpp` 里那一处 `set_row_callback`：回调体改成什么都不做 ——
控件那一行**照样真的变**）：

```text
    outliner_->set_row_callback([this](int bone) { (void)bone; (void)this; });
```

重建后：

```text
[STEP] window op 2 outline:3 ok=1 status=ok action=open_motion command=open_motion log_delta=0 log_lines=2 … selected_bone=-1 selected_name='' … message=打开动作 'assets/fixtures/single-joint-pendulum.vmd'：第 0..40 帧（41 帧；末帧是**活**范围）
[OUTLINE] window op 2 rows=5 session_bones=4 rows_matched=1 selected_row=3 row_bone=2 conclusion_bone=-1 selected_name='棒' matched=0
[FAIL] gui window probe: 上面逐条点名的那一条没过（rc=1）
FAIL: test_clicking_row_r_selects_bone_r_minus_one_through_the_command (…OutlinerTest)
FAIL: test_the_model_row_clears_the_bone_selection (…OutlinerTest)
FAIL: test_the_real_character_lists_every_bone (…OutlinerTest)
Ran 35 tests in 14.820s
FAILED (failures=3)
```

**还原 → 重建 → 绿**：

```text
Ran 35 tests in 15.101s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
```

反证三问（两条一起答）：① 改动让被测的那个数变了吗 —— 变：反证 1 让 `digest_same/upload_same` 从 1 变 0
（13 条红）；反证 2 让 `log_delta` 从 1 变 0、`matched` 从 1 变 0（3 条红）。
② 只动了被测的那一样吗 —— 反证 1 只多开了一份会话（其余行为一字不改，红的那 13 条全是"两边的账不一致"
这一族）；反证 2 只改了那一处回调（其余 32 条照旧绿）。
③ 不写这段代码这条判据会红吗 —— 会：没有 `[GIZMO]` 那两格与 `[OUTLINE]` 的 `matched`，
"两份 Scene"与"选中只进了控件"在无头下看起来与绿一模一样。

（反证 1 的第一版改法**不够干净**：它在换上来之前就 `return`，连带把 `model_path_` 也跳过了，
于是 `open-motion` 先红 —— 那违反反证三问 ②。改法是"正常装载照旧，只在 adopt 之后再多开一份"，
上面贴的是**这一版**的原始输出。）

### 4. 计数账（每个数字的来源与变化）

| 数字 | 来源 | 本票的变化 |
|---|---|---|
| `key widgets=13/13`（尺寸+可见性 8 个） | `mmdm_gui --smoke-test` | **没变**：`key_widgets()` 一条都没加（两块面板粘在既有的 `mmdm_outliner_tree` / `mmdm_properties_body` 上）。全仓 7 处钉 + 2 处文档**一个都没改**（`test_06`/`15`/`16`/`18`/`34`/`59`/`60` 逐个跑过） |
| `actions=14` | 探针 `[OK] gui window probe` 行 | 没变（14 项菜单动作） |
| 动作清单的 `ticket` | `[OK] window action …` 行 | **只有** `mmdm_action_keypose`：3 → 0（其余 13 项一字不改） |
| `tests/test_59_window_wiring.py` | `Ran 31 tests / OK / 跳过 0 条` | 条数没变（31）；**内容改了 2 处**（见 `5`） |
| `tests/test_60_file_actions.py` | `Ran 27 tests / OK / 跳过 0 条` | 条数没变（27）；**内容改了 3 处**（见 `5`） |
| `tests/test_61_outliner_and_properties.py` | `Ran 35 tests / OK / 跳过 0 条` | 新：35 条 |
| 全量 | `tools\test.bat` | 见 `6` |
| 视口像素 `(640, 780)` | `--gizmo-dump` 的 `handle_hit` 候选（骨 #1 世界位置投影 `(640, 804.591736)`，沿 `translate_y` 手柄上移 24 像素） | 新：测试里的**输入**（不是期望值） |
| `motion_set_key` 的产物 | `[STEP]` 的 message | 面板改数那一次 `539 字节`（夹具动作源文件就是 539 字节）、打键那一次 `650 字节`（多了一把键） |

### 5. 我改了谁、为什么

**改了别人的两个用例文件（都是"票 03 把那一项接上了"的必然结果；每处都留了注释）：**

1. `tests/test_59_window_wiring.py`（2 处）：
   * `ACTIONS` 里 `mmdm_action_keypose` 的 `3 → 0`（票面契约：动作清单只有这一格变）；
   * 那个"14 项全触发一遍"的正控里，给 `trigger:mmdm_action_keypose` **前面插一条 `select:0`** ——
     它现在要有一根选中的骨（没有选中骨是它自己的**失败路径**，不是这一条正控要的东西）。插在
     `cls.ops` 里，于是 `len(self.ops) + 2` 那两个计数自动跟上；`triggers` 的条数没变（14）。
2. `tests/test_60_file_actions.py`（3 处）：
   * 它自己那份 `ACTIONS` 的同一格 `3 → 0`；
   * `"只剩 12 项 ticket=0"` → `13`（14 − 票 05）；
   * `test_the_ticket_05_and_03_actions_still_refuse_by_name` → 只剩票 05（`test_the_ticket_05_action_still_refuses_by_name`）。
   这三处都是"票 03 之后的事实变了"，不是放宽判据。

**没有改任何别的用例**；`src/gui/viewport.*` / `timeline_panel.*` / `file_dialogs.*` / `edit_seam.*` 一行都没动。

### 6. 全量（原始输出行）+ 跳过普查

```text
$ MSYS_NO_PATHCONV=1 cmd /c "set MMDM_QT_ROOT=<主检出>\.dsh\qt\6.11.2\msvc2022_64&& tools\pack.bat --build-only && tools\test.bat"
[INFO] portable build into D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui03\build\portable-build (MMDM_PORTABLE_BUILD=ON)
[INFO] 陈旧检查通过：每个**受守卫**的被测二进制的构建输入都不比它新（构建图（ninja -t inputs + -t deps）；检查了 mmdm.exe、mmdm_gui.exe、mmdm_io_selftest.exe、motion_edit_invoke_identity_test.exe、motion_sampler_key_order_test.exe；只对 src/ 下的文件负责；…）
----------------------------------------------------------------------
Ran 1392 tests in 642.251s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1392 个用例全部通过
[OK] tests
```

* 条数账：全量 `1392`（本轮）；本票**只新增一份文件**（`tests/test_61_outliner_and_properties.py`，35 条），
  其余每个受影响的文件跑出来的条数与本票之前**一模一样**（逐个跑过：`test_59` 31、`test_60` 27、
  `test_13` 9、`test_15` 32、`test_16` 23、`test_17` 20、`test_18` 22、`test_28` 18、`test_34` 22，
  都 `OK / 跳过 0 条`；`test_06_portable_package` 需要先 `pack.bat --build-only` —— 没跑那一步时它
  6 条 `setUpClass` 报错（"portable-build 不在工作树里"），那是**构建缺件**不是本票的红，跑完 `pack` 之后全绿）。
* `跳过 0 条`：本票**没有新增任何 skip**（缺真资产 / 缺 Qt / 缺 exe 全是红或 skip 的既有规矩，
  一处都没动）。真资产那两条（`require_miku()` / `require_lamb()`）本轮**真的跑了**（本机 `.dsh/tda/miku.pmx` +
  `.dsh/lamb/lamb-long.vmd` 都在）。
* 工作树在跑全量之前是**干净**的（`git status --short` 只有本票那两个 commit 之外的空 —— 反证的两处改动
  已经还原、重建过）；`mmdm_gui.exe` 的 mtime 晚于 `src/gui` 下每一个输入（上面那行陈旧检查）。

### 7. 没做成的事 / 没手工看到的东西 / 偏离登记

1. **"经视口拖一次"驱动的是会话的鼠标入口，不是 Qt 事件**：`grab:` / `drag:` 这两个 op 走的是
   `GizmoSession::run_op` 的 press_grab / press / move / release（**控件要喂进去的就是这几个像素**），
   而"把 `QMouseEvent` 接到控件上"是票 04 的活（`Viewport::set_gizmo_session` 那一条线本票没接）。
   也就是说：本票证明的是"窗口 -> 操作器会话 -> 缝 -> 同一份 Scene"这条链，**不是**"鼠标真的点到了控件"。
2. **没在真窗口（`QT_QPA_PLATFORM=windows`）里手工点过**：本轮的原始输出全是 `offscreen`（无头）。
   两块面板的控件树、七个数值框的可见性/尺寸由 `--smoke-test` 与探针的活控件读取覆盖，
   但"人眼看到的窗口长什么样"我没有看（票 04 接视口时应当看一眼）。
3. **面板显示精度**：`[PROPS]` 行的 `matched` 比的是**面板显示的那几位**（`QDoubleSpinBox` 的
   `decimals(6)`）—— 行里同时印出两边的 `%.9g` 全量值，所以"差在第 7 位小数"看得见。
   例：`live=[…py:1.410199…]` vs `conclusion=[…py:1.4101994…]`（`matched=1`）。这不是放宽判据，
   是"控件显示精度"这件事的如实口径（测试里同一处比较用 `display_value()` 做同样的事）。
4. **"越界帧"这条失败路径在面板那条路上的入口只有 `frame:`**：面板改数用的是会话**当前**那一帧
   （它进不了越界状态），所以我用 `frame:41`（唯一入口）与 `keypose:<骨名>:<帧>`（显式帧）两条覆盖它。
5. **大纲第 0 行（模型那一行）是一条命令**（`select_model`，`selected_bone=-1`），不是"点了没反应"：
   静默什么都不做在本仓是缺陷形状。行号越界（`outline:9`）才是点名拒绝。
6. **`pick` 未命中不是失败**（`ok=1`）：点空处就是没选中 —— 但它**点名**并且真的清掉选择。
   这是有意的（不然用户点一下空白就收获一条错误）。
7. **`GizmoSession` 仍然给命令行那两条路留了"自己那一份会话"**：`run_gizmo_session`（`--gizmo-dump`）
   与 `--gizmo-window` / `--gizmo-probe` 在**栈上**开一份（`open_own_gizmo_session()`），因为那两条路
   本来就自己装载。**窗口那条路不经过它**（它借用 `AppSession::session_`）—— 判据（`[GIZMO]` 那两格）
   钉的就是这件事。
8. **没做的事（票面明说的上限）**：`Viewport::uploads()` 的账本与真控件的像素尺寸是票 04 的活；
   `导出烘焙 VMD`（票 05）继续点名拒绝；`--gizmo-probe` / `--gizmo-window` 的语义一个字没改。
9. **主检出的 HEAD 没动**；`.dsh/wt/t-gui01` / `.dsh/wt/t-gui02` 没动。
10. **没新增 skip**：`[SKIP-CENSUS] 跳过 0 条`（全量见 `6`）。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：`1a35fb3`（no-ff；基线 `cae8bb7`）。全量在**主检出**上自己跑了一遍
（`tools\build.bat` → `tools\pack.bat --build-only` → `tools\test.bat`，日志 `build/logs/gui03-accept.log`）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1392 tests in 695.151s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1392 个用例全部通过
TEST_RC=0
```

**计数账**：1357（票 02 收口后的实测）+ 35（本票新模块）= **1392 实测** ⇒ 与票面一致。
本票改了别人的两个用例文件（`test_59` 两处、`test_60` 三处），我逐处看过：**每处只是一格台账数字 3 → 0**
（外加为那条正控插一条它需要的现场 op），且都在注释里点名了原因与"自己的判据在哪个文件"。
`key_widgets()` 确实一条没加（`--smoke-test` 仍 `13/13`），两块面板粘在既有的 `mmdm_outliner_tree` /
`mmdm_properties_body` 上。

**会话归一（本票的头号判据）我读了实现**：`GizmoSession` 的成员只剩 `TimelineSession *timeline_`（借来的），
装载口是 `adopt(TimelineSession&, request)`（窗口那条路）与 `open(TimelineSession&, request, error)`
（命令行/无头那两条路，调用方在栈上持有）—— 类里**没有**第二个 `TimelineSession` 对象。

**我自己复现到的**（`--window-probe`，探针原文，缺省尺寸的 fixture 会话）：

```text
STEP ok=1 cmd=open_model   log_delta=1 sel=-1/
STEP ok=1 cmd=open_motion  log_delta=1 sel=-1/
STEP ok=1 cmd=select_bone  log_delta=1 sel=2/棒      ← outline:3（点大纲第 3 行 = 骨 #2）
   [OUTLINE] rows=5 session_bones=4 rows_matched=1 selected_row=3 row_bone=2 conclusion_bone=2 matched=1
STEP ok=1 cmd=edit_pose    log_delta=1 sel=2/棒      ← pose:rx:20（改属性面板那个数值框）
   [PROPS] bone=2 name='棒' frame=0 has_bone=1 fields=7 matched=1 live=[rx:0.998752,rw:0.049938] conclusion=[rx:0.998752356,rw:0.049937617]
STEP ok=1 cmd=keypose      log_delta=1 sel=2/棒      ← 打关键帧（选中的骨 + 当前帧）
STEP ok=1 cmd=undo         log_delta=1 sel=2/棒      ← 一步撤销：那一次打键
   [PROPS] … live=[rx:0.998752,rw:0.049938]（与上一行相同 ⇒ 撤掉的是键，不是姿势）
STEP ok=1 cmd=undo         log_delta=1 sel=2/棒      ← 再一步：那一次改数
   [PROPS] … live=[rx:0,rw:1]（回到静置）
[OK] gui window probe: actions=14 ops=7 log_lines=7（每条 trigger 恰好一行）
```

三条我据此认下来的事：① **大纲那一行与会话是同一条命令**（`selected_row=3` / `row_bone=2` /
`conclusion_bone=2` / `matched=1` —— 控件与结论逐字一致，正是反证 B 要打的东西）；
② **属性面板走的是缝**（一条 `edit_pose` 就是一步可撤销的事务，`[PROPS] matched=1`），
③ **打键与改数是两步**（两次 `undo` 分别退回"键"与"数"，逐位回到静置）。
我把面板显示的那 7 个数与结论里的数**照抄**在票面里，不去解释 `pose:rx:20` 的角度语义 ——
那是面板键空间自己的定义（`%.9g` 全量值 vs 面板 6 位显示精度，§11③ 已登记）。

**我接受的两条披露**（§11 ①、②）："经视口拖一次"走的是 `GizmoSession` 的鼠标入口而不是 Qt 事件投递，
以及没有在真窗口（`QT_QPA_PLATFORM=windows`）里手工点过 —— 这两件**都是票 04 的活**（它要在真窗口里判
`Viewport::uploads()` 的真账本），本票不声称覆盖它们。
