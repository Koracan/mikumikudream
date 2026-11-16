# 09b: 剩下的观感差额（界线 c 的最后一格 + 三处可见差别）

**What to build:** 把「新树与旧树肉眼可见不一样」的那几处收掉。这不是新功能：旧 GUI 长这样，新树长那样，用户第一轮抱怨的就是观感，所以这几处必须对上，每一处都要并排截图。

三件：

1. **勾选按钮的配色**（界线 c 的调色板角色缺一格）。旧图「选中的行」是亮蓝底 + 深字；新图是灰底 + 浅字。未选中的按钮旧图是深底细边，新图是中灰实底。
   要求：这一格颜色在 C++ 里给出（QML 里**不许**出现十六进制），并且三处勾选按钮（时间视图的筛选、属性面板的页签、以后别处的）都走同一个角色。旧的取值以 `src/gui` 里那套 QPalette/主题的**实际使用**为准，别凭截图猜色号。
   证据：`.dsh/scratch/gui-next/round2/cmp-old-filters.png` 与 `cmp-new-filters.png`。
2. **菜单行旁的快捷键**。旧图菜单展开后每行右边写着快捷键；新树 `menu_model` 已经把 `shortcut_text` 填进模型（票 07 做的），但 `ShellMenuBar.qml` 的四个 delegate 仍只画 `model.label`。
3. **菜单行高**（票面原先写成「结构/时间视图行高」，那是我的错，已按实测更正）。实测 2560×1600 图：结构视图选中行**两棵树都是 36 设备像素**（y 380..415）、时间视图行距两棵树都是 32 设备像素，所以那两处没有差额；46 / 56 是**菜单行**（旧 = 字体高 + 8，WinUI3 的算法；新 = Fusion 的 6 内边距）。一处调完（菜单只有一个 delegate）。

**Blocked by:** 02（调色板）、04（结构视图）、05（时间视图）、07（菜单模型的快捷键字）

**Status:** ready-for-agent

- [ ] 上面三件各自成立，每件给一张「旧 / 新」同区域并排截图（放大两倍），落在 `.dsh/scratch/gui-next/round2/09b/`
- [ ] QML 里仍然零十六进制颜色（`grep -n '#[0-9a-fA-F]\{3,8\}' src/gui_next/qml/*.qml` 为空）
- [ ] 勾选按钮的取值来自 C++ 的一个角色，三处都走它（读数或 grep 可证）
- [ ] 快档 92/92；`api-compare` 三行不变（本票不注册任何算子）
- [ ] 真窗口七步 `EXITCODE: 0 (0x0)`
- [ ] 票面含「有意为之 / 框架机械工作」清单

**边界的边界：** 这一票只碰画与量的东西（`palette.cpp/.h`、`qml/ShellMenuBar.qml`、`qml/TimeViewPanel.qml`、`qml/StructurePanel.qml` 里的 delegate 与行高）。
不许碰 `interface_*.cpp`、`window.*`、`keymap.*`、`action_table.*`、`window_gesture.*`、`viewport.*`、`properties_panel.*`、`structure_view.*`、`time_view.*`、`rows_model.*`、`src/gpu_render/**`、`src/host/**`、`src/operators/**`、`src/gui/**`（只读）、`test/**`。