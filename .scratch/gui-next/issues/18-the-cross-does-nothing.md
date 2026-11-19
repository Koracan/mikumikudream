# 18: 面板的叉点了没反应

**What to build:** 结构视图与属性视图标题栏上的 ✕ 点了窗口没有反应。会话那边其实已经关掉了——是窗口自己没听。

**Evidence（我自己跑的，真窗口，窗口逻辑坐标）**：

```
点之前  panel_switches: viewport, timeline, structure, properties
在 226,30 上 press/release（window_pointer 答 item=mmdm_dock_close_structure）
点之后  panel_switches: viewport, timeline, properties      ← 会话说结构面板已关
同一时刻的 screenshot：结构面板仍然画在左边，宽度 240 不变
widgets 花名册：mmdm_dock_structure (240, 0) 仍在
```

**Root cause（已定位）**：`src/gui/qml/Main.qml` 里只有 `ConsolePanel` 与 `HelpPanel` 绑了 `visible: backend.consoleVisible / helpVisible`；`StructurePanel`、`ViewportPanel`、`TimeViewPanel`、`PropertiesPanel` **一行 visible 都没有**，所以这四块永远显示。`window.h` 里六个属性（`viewportVisible`/`timelineVisible`/`structureVisible`/`propertiesVisible`/`consoleVisible`/`helpVisible`，都是 `NOTIFY panels_changed`）早就齐了。

**Blocked by:** 17

**Status:** ready-for-agent

- [ ] 四块面板的 `visible` 都绑到对应的属性（不是另加一套状态）。
- [ ] 关掉结构面板之后：截图里它不在；花名册里它的宽度为 0 或不在；中间那一栏补上它让出的像素；`panel_switches` 与窗口一致。
- [ ] 再从「视图」菜单把它开回来：回到原来那一栏的位置与宽度，菜单勾选状态与之一致。
- [ ] 属性面板同样一遍。
- [ ] 六个面板各开各关一轮的读数（不只是这两个）：至少证明隐藏/显示不会把别的面板挤没。

## 判据

- 每一步给 `panel_switches`、`widgets` 花名册里那一块的 (x, width)、以及一张窗口自己的 `screenshot`。
- 关闭后 `mmdm_viewport` 的宽度应等于它加上结构栏让出的像素（现在 716，结构 240 + 分隔条 6）。
- 不许把可见性做成第二份状态（投影里那六格就是来源）。

