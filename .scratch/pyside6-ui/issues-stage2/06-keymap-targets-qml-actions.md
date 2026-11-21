# 06: keymap 改指 QML Action + 启动自检

**What to build:** 键盘的每一个菜单键都找到同名的 QML `Action` 并触发它；QML 加载后自检每个目标是否存在，缺的在 stderr 与状态行点名；快捷键文字显示在行上，但不由 QML 注册。

**Blocked by:** 03, 04, 05

**Status:** ready-for-agent

- [ ] keymap 的每个 `MenuRow` 键触发与点击同一个 `Action`（按 objectName 找）。
- [ ] 禁用的 `Action.trigger()` 不做事。
- [ ] 启动后缺目标在 stderr 与状态行点名；那个键不做事；窗口仍启动。
- [ ] 行上显示 `shortcutText`，`Action.shortcut` 没有被设置。
- [ ] 自检只跑一次，不硬失败。
