# 08: 收口：删 table / model / Landing / ArgFrom / trigger_action / close_window

**What to build:** 菜单的 C++ table 与它带来的一整套概念消失：没有 `action_table`、`Landing`、`ArgFrom`、`MenuModel`、`trigger_action`、`menu_row_triggered`、`window.trigger`、`close_window`；所有行仍由 QML 与显式方法工作。

**Blocked by:** 02, 06, 07

**Status:** ready-for-agent

- [ ] `action_table`、`Landing`、`ArgFrom`、`trigger_action`、`menu_row_triggered`、`window.trigger`、`close_window` 全部删除。
- [ ] 所有菜单、keymap、结构视图右键菜单仍工作；代码里不再有 table 引用。
- [ ] `--api-json` 少掉对应算子与字段；`MMDM_API_VERSION` 加一。
- [ ] 构建、lint、docs 更新；用过 table / trigger_action 的判据改造或删除。
