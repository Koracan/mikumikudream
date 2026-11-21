# 07: 菜单读数退场

**What to build:** 菜单的读数和模型不再从 C++ 的 table 里抄一份：`capability_table` 不再报 menu 行，`window` 不再报 menus 计数，`set_language` 只保留四个标题的 join；菜单只有一个源，就是 QML。

**Blocked by:** 03, 04, 05

**Status:** ready-for-agent

- [ ] `capability_table` 不再有 menu 行；`window` 不再有 menus 计数。
- [ ] `set_language` 的 menus 是四标题 join；`menuTitles` 属性消失。
- [ ] `MenuModel`、`Projection::menus`、`rows_in_menu`、`menu_title_lines` 删除。
- [ ] 原来读这些字段的判据改走 objectName；语言切换后 `Action.text` 与 `Menu.title` 正确。
