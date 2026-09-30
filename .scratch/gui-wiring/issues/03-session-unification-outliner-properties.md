# 03: 会话归一 + 大纲 + 属性面板（选择双向同步与位姿就地编辑）

**What to build:** 窗口里**只有一份 Scene**（借内层会话，不许两份漂），大纲列出模型与骨骼、选中与视口双向同步，属性面板显示选中骨**当前帧**的位姿并可就地编辑（写回**只能**走缝），`打关键帧` 接上。

**Blocked by:** 02

**Status:** ready-for-agent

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
