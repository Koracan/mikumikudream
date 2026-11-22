# 08: 收口：删 table / model / Landing / ArgFrom / trigger_action / close_window

**What to build:** 菜单的 C++ table 与它带来的一整套概念消失：没有 `action_table`、`Landing`、`ArgFrom`、`MenuModel`、`trigger_action`、`menu_row_triggered`、`window.trigger`、`close_window`；所有行仍由 QML 与显式方法工作。

**Blocked by:** 02, 06, 07

**Status:** done

- [x] `action_table`、`Landing`、`ArgFrom`、`trigger_action`、`menu_row_triggered`、`window.trigger`、`close_window` 全部删除。
- [x] 所有菜单、keymap、结构视图右键菜单仍工作；代码里不再有 table 引用。
- [x] `--api-json` 少掉对应算子与字段；`MMDM_API_VERSION` 加一。
- [x] 构建、lint、docs 更新；用过 table / trigger_action 的判据改造或删除。
## 落地

- `615dc81f`（+15/−311）：`src/gui/action_table.{cpp,h}` 整个删除——`MenuAction`、`ActionArg`、`Landing`、`ArgFrom`、`MenuTitle`、`menus()`、`menu_actions()`、`find_a_menu_action()`、`row_holds_a_cell()`、`register_actions_calls()`，以及 `trigger_action` 算子；`MainWindow::trigger()`、只为它存在的 `run_a_script_under_data_root()`、`close_window` 算子一并删除（`src/python_scripts/close_window.py` 这个**脚本文件**留着，它已经改走 PySide6 关窗）。
- `MMDM_API_VERSION` 24 → 25；`--api-json` 102 → 100 条（可见仍是 61 条），`trigger_action`/`close_window` 不在其中，`screenshot` 与 `time_frame/time_gesture/time_key/time_view` 都在，`python_module.entries`、拒绝表与 `control_port` 那一块逐字节不变；四份随包文档在包内树上逐字节 `[OK]`。
- 保留的都有理由：`last_answer_command_` 的写入者是 `MainWindow::call`，结构/时间/窗口三处读数仍读它；`run_menu_row`、`menu_of_row`/`run_row_menu_item`（相机行 attach 与删模型）、`RowMenuModel`（结构视图右键的模型，不是被删的菜单栏 `MenuModel`）照旧。
- 名字的消失由 `--api-json` 证明，没有把它们写回 `test_91` 的「已消失名字」表——那会让 grep 验收（名字不许再出现在 `tests/`）自相矛盾。
