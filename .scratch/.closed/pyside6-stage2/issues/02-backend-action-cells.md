# 02: 后端动作格：显式方法与单元格

**What to build:** 菜单里的 C++ 行不再需要“从当前状态反推目标”的机关：每一行都能调用一个明确的后端方法，勾选行能绑定一个明确的后端格；结构视图相机右键菜单的“附着视图”也走同一个方法。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] setPanel/setDisplay/setPhysics/setAttached/setPreview/setPlaying 接受明确目标，写入后会话与视图格等于传入值。
- [x] undo/redo/keypose/stepFrame/newProject/helpUsage/helpAbout 可被 QML 或控制端口调用。
- [x] gizmoVisible/gridVisible/axesVisible/bonesVisible/physicsOn/attached/previewName/playing/canUndo/canRedo 可读，并在 publish 后通知。
- [x] 结构视图相机右键菜单的 attach 行直接调 setAttached，不再查 action table。
- [x] 旧菜单与旧 keymap 仍工作；这一票只加新面，不删旧面。

## 落地

- `f596607f`：13 个 `Q_INVOKABLE`（`newProject`、`undo`、`redo`、`keypose`、`stepFrame(frames)`、`setPanel(name,on)`、`setDisplay(name,on)`、`setPhysics(on)`、`setAttached(on)`、`setPreview(name)`、`setPlaying(on)`、`helpUsage`、`helpAbout`），每个把明确的目标值交给已有算子；勾选行把 QML 的 `checked` 传进来，后端从不反转状态。另有 `resetPhysics()`（票 05 补，重置那行本来没有落点方法）。
- 十个可读格 + NOTIFY：面板可见性（已有，`setPanel` 复用）、`playing`（已有 projection 字段，补 Q_PROPERTY 与信号）、`gizmoVisible`/`gridVisible`/`axesVisible`/`bonesVisible`/`physicsOn`/`attached`/`previewName`/`canUndo`/`canRedo`（新增，发布行把每一格都覆盖，`unpublished_cells()` 仍会点名漏掉的）。
- 结构视图相机行的右键 attach 行不再查 table，直接 `setAttached(!attached)`；标签走 `an_action_label("mmdm_action_view_attach")`。这是删 table 之前必须断的那条线。
- 顺手修一个真 bug：`playingChanged` 因为 `tell_timeline` 先写 `published_.playing` 再拿同一个记录比较，永远不发信号；现在先捕获旧值，绑定求值次数 2 → 3。
- 为了守住 1500 行上限，`window.cpp` 拆出 `publish.cpp`（投影与发布）与 `window_actions.cpp`（上面那批方法）。`--api-json` 逐字节不变（239 177 B），action table 一行未动。
- 读数：每个勾选方法正反两向都试过，格、会话读数与 QML 绑定重新求值次数一致；`undo/redo` 跟着历史光标；`stepFrame(10)`/`stepFrame(-3)` 落在 10/7；`setDisplay("width",…)` 得到 `render_display` 自己的拒绝；相机行右键 `landed: attach_view` 并翻转 `state.view_attached`。
## 落地

- `f596607f`：13 个 `Q_INVOKABLE`（`newProject`、`undo`、`redo`、`keypose`、`stepFrame(frames)`、`setPanel(name,on)`、`setDisplay(name,on)`、`setPhysics(on)`、`setAttached(on)`、`setPreview(name)`、`setPlaying(on)`、`helpUsage`、`helpAbout`），每个把明确的目标值交给已有算子；勾选行把 QML 的 `checked` 传进来，后端从不反转状态。另有 `resetPhysics()`（票 05 补，重置那行本来没有落点方法）。
- 十个可读格 + NOTIFY：面板可见性（已有，`setPanel` 复用）、`playing`（已有 projection 字段，补 Q_PROPERTY 与信号）、`gizmoVisible`/`gridVisible`/`axesVisible`/`bonesVisible`/`physicsOn`/`attached`/`previewName`/`canUndo`/`canRedo`（新增，发布行把每一格都覆盖，`unpublished_cells()` 仍会点名漏掉的）。
- 结构视图相机行的右键 attach 行不再查 table，直接 `setAttached(!attached)`；标签走 `an_action_label("mmdm_action_view_attach")`。这是删 table 之前必须断的那条线。
- 顺手修一个真 bug：`playingChanged` 因为 `tell_timeline` 先写 `published_.playing` 再拿同一个记录比较，永远不发信号；现在先捕获旧值，绑定求值次数 2 → 3。
- 为了守住 1500 行上限，`window.cpp` 拆出 `publish.cpp`（投影与发布）与 `window_actions.cpp`（上面那批方法）。`--api-json` 逐字节不变（239 177 B），action table 一行未动。
- 读数：每个勾选方法正反两向都试过，格、会话读数与 QML 绑定重新求值次数一致；`undo/redo` 跟着历史光标；`stepFrame(10)`/`stepFrame(-3)` 落在 10/7；`setDisplay("width",…)` 得到 `render_display` 自己的拒绝；相机行右键 `landed: attach_view` 并翻转 `state.view_attached`。
