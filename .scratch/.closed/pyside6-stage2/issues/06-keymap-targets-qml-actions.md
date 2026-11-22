# 06: keymap 改指 QML Action + 启动自检

**What to build:** 键盘的每一个菜单键都找到同名的 QML `Action` 并触发它；QML 加载后自检每个目标是否存在，缺的在 stderr 与状态行点名；快捷键文字显示在行上，但不由 QML 注册。

**Blocked by:** 03, 04, 05

**Status:** done

- [x] keymap 的每个 `MenuRow` 键触发与点击同一个 `Action`（按 objectName 找）。
- [x] 禁用的 `Action.trigger()` 不做事。
- [x] 启动后缺目标在 stderr 与状态行点名；那个键不做事；窗口仍启动。
- [x] 行上显示 `shortcutText`，`Action.shortcut` 没有被设置。
- [x] 自检只跑一次，不硬失败。
## 落地

- `0254caac`：`run_key_row` 的 `MenuRow` 分支只走 `MainWindow::run_menu_row`，而它只剩一条解析——按 `objectName` 找场景里的 `QQuickAction` 再 `trigger()`；表回落与 `trigger_scene_row` 删除。场景里没有那一行时按名拒绝（状态行 + stderr）且什么都不做；灰掉的行两条路都不触发。
- 启动时一次自检（`check_keymap_targets`，在翻译 pass 之后）遍历 keymap 的每个 `MenuRow` 目标，缺的在 stderr 与状态行点名，不硬失败，窗口照常启动。
- 判据看得见的读数是 `keymap` 的新格 `menu_targets`（每个组合的目标行与 `found`），与启动自检走同一个 `key_targets()` 遍历；`--api-json` 用同一个写入器声明它。
- `shortcutText` 只显示，任何 `Action` 都不设 `shortcut`（判据两向：`shortcut` 未设、`shortcutText` 是该行某个组合）。
- `tests/test_114`（5 例）：每个组合与点击从同一初始状态出发、效果逐格相同（播放时只看帧以外的格）、历史两行单独两相、灰掉的行、以及故意改名的行——改名的行在状态行与 stderr 都点名、`found == false`、窗口仍在、其它键仍工作。
