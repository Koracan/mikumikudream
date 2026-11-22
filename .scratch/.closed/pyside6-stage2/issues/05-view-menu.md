# 05: View 菜单

**What to build:** View 菜单全部变成静态 QML 行：面板、显示、物理、附着、预览、播放、步进、控制台。勾选行跟会话走，点击时把明确的新状态交给后端方法。

**Blocked by:** 02, 03

**Status:** done

- [x] 面板四行与 Console 行的勾选与 switch_panel 一致；点击切换。
- [x] gizmo/grid/axes/bones 的勾选与 render_display 一致。
- [x] physics/attach/play_pause 的勾选与状态一致；preview 两行是互斥勾选。
- [x] 四个 step 行、reset_physics、console 行触发对应算子，行为与旧行一致。
- [x] 所有行的 label 与快捷键由翻译 pass 填，切换语言后更新。

## 落地

- `9832f46b`：View 的 19 行（面板五、显示四、物理、附着、预览两行、播放、四个步进、重置物理、控制台）按旧表的顺序与分隔块写成静态 QML。勾选行自己声明 `checkable: true`，`checked` 绑到对应的格（面板可见性、`gizmoVisible`/`gridVisible`/`axesVisible`/`bonesVisible`、`physicsOn`、`attached`、`previewName
## 落地

- `9832f46b`：View 的 19 行（面板五、显示四、物理、附着、预览两行、播放、四个步进、重置物理、控制台）按旧表的顺序与分隔块写成静态 QML。勾选行自己声明 `checkable: true`，`checked` 绑到对应的格（面板可见性、`gizmoVisible`/`gridVisible`/`axesVisible`/`bonesVisible`、`physicsOn`、`attached`、`previewName === "export"/"real-time"`、`playing`、`consoleVisible`），点击时把那个 `checked` 交给 `setPanel/setDisplay/setPhysics/setAttached/setPreview/setPlaying`；步进调 `stepFrame(-1/1/-10/10)`。
- 预览两行放进互斥 `ActionGroup`：点已选中的那一行不能把选择取消，勾仍然只由 cell 决定。
- 表在票 03 之后已经空了，这一票把它最后的读者也换掉：`ShellMenuBar` 的 `Instantiator`/`theMenuRow`/`theSeparator` 删除。
- `tests/test_113`（10 例）：19 行都在、两种语言的文字、每个勾选行与独立会话读数（面板可见性、`render_display` 四格、`state.physics`、`state.view_attached`、`playback.playing`、`state.preview`）正反两向一致（点一下会话变、算子一改勾跟着变）、预览永远恰好一个勾且点不取消、四个步进 20→19/19→20/20→10/10→20、重置行真的走到 `reset_physics`（状态行留它的拒绝）、`left/right/pageup/pagedown` 与 `ctrl+p`/`c` 落到同一行。
