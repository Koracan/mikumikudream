# 09: Stage 2 验收

**What to build:** 整个菜单在 QML 里可用：30 行都有稳定 objectName，文字随语言走，勾选随会话走，键盘与点击同路，失败有状态行，commands 模块坏掉时窗口仍可用，右键 attach 仍在，便携包里也成立。

**Blocked by:** 08

**Status:** done

- [x] 30 个 `Action` 都有 objectName；每个都能被 `findChild` 找到并 `trigger()`。
- [x] en/zh 切换后四菜单标题与 30 行文字正确；快捷键文字正确。
- [x] 每个勾选行的 `checked` 与状态一致；undo/redo 的 `enabled` 正确。
- [x] keymap 的每个键触发同一 `Action`。
- [x] 失败命令在 `statusText` 留一行；坏 commands 模块下窗口启动、C++ 行可用。
- [x] 结构视图右键的 attach 行工作；`--api-json` 的版本与字段正确；便携包跑一遍。
## 落地

- `48ab2d89` 补了 `tests/test_115_the_camera_rows_menu_attaches_the_view.py`（3 例，1 次窗口启动）：相机行右键菜单的 attach 行是本批唯一没有判据的票面条目；现在判标签（两种语言来自 catalog）、落点 `attach_view`、不产生撤销项、且没有别的行携带它。
- 票面写的「30 行」是错的：**树上是 32 行**（File 7、Edit 4、View 19、Help 2），每一行都有判据覆盖（`test_110`/`test_112`/`test_113`）另有独立探针复核。
- 六条票面框的读数（真窗口 + 控制端口）：32 个 Action 全是 `QQuickAction` 且 `findChild` 拿到的就是同一个对象；31 行各在自己的请求里触发过（`quit` 单独一个进程），没有异常；zh/en 下 32/32 行文字与提示等于 catalog、4/4 标题等于 catalog、9 行有键的 `shortcutText` 是 keymap 的组合、`Action.shortcut` 全为空；14 个勾选行 × 4 个读数共 56 对勾-格全部相等，预览互斥、undo/redo 跟着历史；keymap 的 10 个目标全部 `found`，9 个不同目标逐格等于点击；坏模块下窗口仍开、七行变灰、C++ 行可用、状态行与 stderr 都有那一句；attach 行、`--api-json` 与包内跑一遍都成立。
- 三档：全量 365/365（补了 `test_115` 之后 368/368）、自检 387/387、`mise run pack` 123 条 `[OK]`、0 `[FAIL]`（354 项、47 174 105 B）。净化环境里包内 GUI 触发一行场景行（`mmdm_action_view_grid`，勾 true→false 且 `display_switches.grid` 同步）与一个键（`c` → `mmdm_action_view_bones`），读数与开发版逐字节相同。
- 两张对照表：对整条路线基线 `040a86e4` 307 → 365（307 例逐条相同、0 例只在基线、58 例只在现在，全部落在本路线新模块）；对 `bf60f36f` 345 → 365（+20 例在 `test_112/113/114`，`test_111` 有一个用例改名）。注意：`bf60f36f` 并不是 Stage 2 之前的树（它已经包含 03 及其收尾），所以第二张表量的是 04–08；这一点在报告里如实标注。
- 它报的九条发现里，两条我当场修掉：`src/gui/window.cpp:414` 的注释说「六行」而实际是七行（`f0aec9c1`），`tests/window_ledger.py` 里 `test_102` 的预算行与理由行各抄了两份（后一份静默生效，同一提交删掉）。其余如实记录：`new_project` 不清撤销栈与播放头（既有行为，不在本批）、redo 行只显示 `Ctrl+Shift+Z` 两个组合中的一个、同一次请求里读勾是上一次发布的（读数纪律，不是缺陷）、Stage 2 确实动了打包脚本（删掉读清单的那些判据，是删清单的后果，不是重做打包）。
