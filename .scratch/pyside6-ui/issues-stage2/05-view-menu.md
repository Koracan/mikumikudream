# 05: View 菜单

**What to build:** View 菜单全部变成静态 QML 行：面板、显示、物理、附着、预览、播放、步进、控制台。勾选行跟会话走，点击时把明确的新状态交给后端方法。

**Blocked by:** 02, 03

**Status:** ready-for-agent

- [ ] 面板四行与 Console 行的勾选与 switch_panel 一致；点击切换。
- [ ] gizmo/grid/axes/bones 的勾选与 render_display 一致。
- [ ] physics/attach/play_pause 的勾选与状态一致；preview 两行是互斥勾选。
- [ ] 四个 step 行、reset_physics、console 行触发对应算子，行为与旧行一致。
- [ ] 所有行的 label 与快捷键由翻译 pass 填，切换语言后更新。
