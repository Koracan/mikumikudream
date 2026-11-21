# 02: 后端动作格：显式方法与单元格

**What to build:** 菜单里的 C++ 行不再需要“从当前状态反推目标”的机关：每一行都能调用一个明确的后端方法，勾选行能绑定一个明确的后端格；结构视图相机右键菜单的“附着视图”也走同一个方法。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] setPanel/setDisplay/setPhysics/setAttached/setPreview/setPlaying 接受明确目标，写入后会话与视图格等于传入值。
- [ ] undo/redo/keypose/stepFrame/newProject/helpUsage/helpAbout 可被 QML 或控制端口调用。
- [ ] gizmoVisible/gridVisible/axesVisible/bonesVisible/physicsOn/attached/previewName/playing/canUndo/canRedo 可读，并在 publish 后通知。
- [ ] 结构视图相机右键菜单的 attach 行直接调 setAttached，不再查 action table。
- [ ] 旧菜单与旧 keymap 仍工作；这一票只加新面，不删旧面。
