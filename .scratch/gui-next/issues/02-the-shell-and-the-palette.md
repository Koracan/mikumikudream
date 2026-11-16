# 02: 壳与配色：ApplicationWindow、三栏 SplitView、六格面板与角色映射调色板

**What to build:** QML 的 `ApplicationWindow` + `MenuBar` + `StatusBar`；三栏用 `SplitView`；六格面板由菜单与关闭按钮开关，关闭在口深不为 0 时延后到作用域收尾；没有浮动面板。样式用 Qt Quick Controls 的 Fusion，并把它调成一份从旧 `QPalette` 角色映射出来的调色板：Window / WindowText / Mid / Link / Highlight / HighlightedText / Text 各自仍用在旧界面用它的地方。这一张票交第一张真窗口截图，作为界线 c 的第一次验收。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 窗口在真窗口与 offscreen 下都开得起来，菜单栏、状态行、三栏与六格面板就位
- [ ] 六格面板可开关、可关闭；口深不为 0 时关闭延后到作用域收尾（脚本可复现）
- [ ] 主题为 Fusion + 角色映射调色板；暗底、灰分隔、蓝高亮的配色关系与旧界面一致（截图对截图）
- [ ] 标题、状态行跟着会话变（未存盘那颗星、判词）
- [ ] 七步脚本的前三步（开窗 → 导入 pmx → 选骨）在真窗口里跑通，截图进票面
- [ ] 票面含「有意为之 / 框架机械工作」清单
