# 07: 菜单读数退场

**What to build:** 菜单的读数和模型不再从 C++ 的 table 里抄一份：`capability_table` 不再报 menu 行，`window` 不再报 menus 计数，`set_language` 只保留四个标题的 join；菜单只有一个源，就是 QML。

**Blocked by:** 03, 04, 05

**Status:** done

- [x] `capability_table` 不再有 menu 行；`window` 不再有 menus 计数。
- [x] `set_language` 的 menus 是四标题 join；`menuTitles` 属性消失。
- [x] `MenuModel`、`Projection::menus`、`rows_in_menu`、`menu_title_lines` 删除。
- [x] 原来读这些字段的判据改走 objectName；语言切换后 `Action.text` 与 `Menu.title` 正确。
## 落地

- `641a6fee`。**用户决定：菜单行删掉，一致性测试随之删除。**于是 `capability_table` 的菜单行整条删除、不换源保留，现在是 `{widgets, languages, operators, calls}`；产品里再没有第二份菜单清单。
- 随之删除：`window` 的 `menus` 与 `rows` 格、`MenuModel`（整个 `.h/.cpp`、`menuModel` 属性、`rows_in_menu`、`row_ticks`、`build_menu_rows`、`rows_`）、`Projection::Menu`/`menus`/`tell_menus` 与那行发布、`menu_title_lines`、`menuTitles`/`menu_titles`、`menu_row_triggered`、`scene_menu_rows`/`SceneMenuRow`、`one_row_of_table`、`row_can_act`。`set_language` 的 `menus` 保留，改成从 catalog 取四个标题 join（`menu_titles_text()`）：`zh → 文件,编辑,视图,帮助`、`en → File,Edit,View,Help`。
- 判据随之删除（删而不是换源，换源等于把第二处造回来）：`check_menu_wiring` 与它读清单的那一整套（`packaged_actions`、`read_the_menu_table(s)`、`MENU_CELL` 等）、README 与实时菜单的逐字比对 `check_readme_walkthrough`、打包自检的反证 10 与 `strip_walkthrough_bullet`、以及 `test_105`/`test_110`/`test_112`/`test_113` 里主语是这份清单的用例。留下的用例都还有自己的主语。
- README 的导览从那以后只由 catalog 生成：`readme.walkthrough.note.<name>` 决定条目与顺序，`action.<name>` 给每条的菜单名，`readme.walkthrough.heading/lead/order` 给散文；`pack_portable` 不再读程序来写 README。打出来的 `README.txt` 条目与顺序与之前一致，只有导语那句从「从程序自己的菜单清单生成」改成实话。
- 我随后的修正（`1b95510a`）：为了让条目按菜单顺序，那 32 条 note 在 `i18n/catalog.tsv` 里排成了菜单序，于是文件头「行按 (key, lang) 排死」变成假的；核过全部逆序都在那一段内、每个 key 仍 en 在 zh 前，把文件头改成它现在真实的样子。
