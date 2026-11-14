# 10b4c 报告：影子窗口的判据换成结构

分支 `stageii/10b4c-the-smoke-asserts-shape`，基线 `8d2fc089`。本报告与改动同一个提交。

## 一、为什么像素不是规格

字节一致的承诺范围是：同一个可执行文件、同一平台、同一份输入，输出字节不变。它不跨版本，也不跨实现。理由写在规格里：输出字节是规格、实现细节与 BUG 的混合，而迁移的不变量只有规格。

窗口的像素尺寸正是这种混合：1338×800 不是设计值，是英文菜单标签把 Qt 的 1280×800 默认宽度撑大之后的结果；菜单文字随语言变。把 756×758、1338×25 或“文件,编辑,视图,帮助”写进判据，等于把一个既有 bug 和一份字体度量冻进产品。所以 `--smoke-test` 断结构，不断产物。

窗口默认尺寸只留一处常量 `kTheDefaultWindowSize(1280, 800)`（`src/gui_next/window.cpp`），注释写明这是默认、不是承诺，标签过长时 Qt 会加宽。

## 二、结构断言清单

| 事实 | 断法 |
| --- | --- |
| 18 个 objectName | 逐个 `findChild`；找不到即红。5 个菜单/菜单栏、11 个控件、2 个默认隐藏面板 |
| 菜单栏与 4 个菜单的条目数 | 菜单栏 4 个菜单；File/Edit/View/Help 各 8/5/21/2 条（含分隔符）。条目数不对即红 |
| 控件可见、挂对父 | 11 个控件都要求 `isVisible()`、父控件布局真的排到它、宽高 > 0；不记具体值 |
| 视口 | 是上面 11 个之一：存在、可见、宽高 > 0；不记具体值 |
| 状态行 | 是上面 11 个之一：存在、可见、被排到、宽高 > 0 |
| 两个默认隐藏面板 | 存在，且当前不可见 |
| 顶层控件数 | 只打印读数，不断言 |
| 文案有出处 | `menu.*` 与 `action.*` 的键在 en/zh 每种语言都有目录行；见第四节 |

新输出（`mmdm_gui_next --smoke-test`，exit 0）：

```
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, key widgets=18/18 (objectName found, visible, laid out; size>0 on 11 of them), menus=4 (entry counts checked), top-level widgets=6, i18n catalog: menu.*=4 action.*=30 languages=en,zh gaps=0
[OK]   mmdm_menubar [menu bar]: found=1 menus=4
[OK]   mmdm_menu_file [File menu]: found=1 entries=8
[OK]   mmdm_menu_edit [Edit menu]: found=1 entries=5
[OK]   mmdm_menu_view [View menu]: found=1 entries=21
[OK]   mmdm_menu_help [Help menu (the ticket requires a help menu)]: found=1 entries=2
[OK]   mmdm_central [central area]: visible=1 laid_out=1 size>0
[OK]   mmdm_viewport [viewport placeholder]: visible=1 laid_out=1 size>0
[OK]   mmdm_time_view [time view (frame box / time / play / grid)]: visible=1 laid_out=1 size>0
[OK]   mmdm_time_view_grid [time view content: the frame columns and the diamonds]: visible=1 laid_out=1 size>0
[OK]   mmdm_time_view_frame [time view: the frame number box]: visible=1 laid_out=1 size>0
[OK]   mmdm_time_view_play [time view: the play / pause button]: visible=1 laid_out=1 size>0
[OK]   mmdm_dock_structure [panel: structure view (dock)]: visible=1 laid_out=1 size>0
[OK]   mmdm_structure_tree [panel content: the structure view tree]: visible=1 laid_out=1 size>0
[OK]   mmdm_dock_properties [panel: properties (dock)]: visible=1 laid_out=1 size>0
[OK]   mmdm_properties_body [panel content: the properties body]: visible=1 laid_out=1 size>0
[OK]   mmdm_statusbar [status bar]: visible=1 laid_out=1 size>0
[OK]   mmdm_dock_console [panel: Python console (hidden by default)]: found=1 hidden_by_default=1
[OK]   mmdm_console_output [panel content: the console output]: found=1 hidden_by_default=1
```

输出里没有窗口尺寸、没有具体像素、没有菜单标题。菜单条目数由 `the_key_widgets()` 一处列出，`menus=4` 是窗口菜单栏的实际读数，顶层控件数只打印。

## 三、红证

把 `src/gui_next/viewport.cpp` 里的 objectName `mmdm_viewport` 改成 `mmdm_viewport_renamed_for_the_red_proof`，重建后运行：

```
[FAIL] gui smoke: 1/18 key widgets did not pass (they are found by objectName only; the list is in the_key_widgets() in src/gui_next/key_widgets.cpp):
[FAIL]   mmdm_viewport [viewport placeholder]: cannot find this widget by objectName (findChild returned null: it was deleted / it was renamed / it is not attached to the window tree?)
[FAIL] gui smoke: see the ones named above, one by one (rc=1)
```

exit code 1。改回 `mmdm_viewport`、重建后 exit 0，输出即上一节。红证没有留在源码里：`git diff -- src/gui_next/viewport.cpp` 为空。

i18n 那条也能红，而且不用重建：从部署到 exe 旁边的 `build/i18n/catalog.tsv` 临时删掉 `action.quit zh` 一行，运行得到

```
[FAIL]   action.quit [i18n zh]: the catalog has no line for this menu label in this language
[FAIL] gui smoke: see the ones named above, one by one (rc=1)
```

恢复那一行后 exit 0。部署副本没有被改动。

## 四、i18n 检验怎么做的

`tr()` 不能回答“这一条在不在”：它按“这一种语言 → 英文 → key 本身”回落，缺行会被回落藏住。所以给 `language` 加了一个只回答存在性的 `the_catalog_holds(key, language)`，它查已装载的目录表。

新的 `src/gui_next/catalog_check.cpp` 从窗口建菜单的同一处事实派生键，不手抄：

- `the_menus()` 的四项给出 `menu.file`、`menu.edit`、`menu.view`、`menu.help`；
- `the_menu_actions()` 的 30 行按 `mmdm_action_<suffix>` 派生出 `action.<suffix>`；
- 语言来自 `supported_languages()`，今天是 en 与 zh。

每个键 × 每种语言都问一次 `the_catalog_holds`；缺一行就记一个 `(key, language)`。smoke 在键控件报告之后追加这些失败行；目录整个打不开也算红，并打印它试过的路径。成功时摘要里是 `menu.*=4 action.*=30 languages=en,zh gaps=0`。

这条检验断的是“文案有出处”，与窗口多大、字体度量、语言都无关。

## 五、票面的两处前提错误与裁决

### 5.1 “11 条精确像素断言”不在代码里

基线 `8d2fc089` 的 `--smoke-test` 并不 assert 756×758、1338×25 这些值：它只检查 visible、父布局、宽高 > 0，并把实际 `size=WxH` 和菜单标题打印出来。真正被冻住的是输出的形状，以及 10b4b 那条“与旧二进制逐字相同”的期望。本票改变的是输出形状与检查清单，不是删几行 assert。

### 5.2 两处 include 不是陈旧的

票面说 `src/operators_next/edit_writes.cpp:17` 与 `tests/probes/probe_the_gesture_writes.cpp:16` include 了 `session/the_answer.h` 却一个符号都没用。实测两处都在用这个头里的 `session::number_text` / `session::vec3_text`。按票面删掉后构建直接红：

```
edit_writes.cpp(360,60): error: no member named 'vec3_text' in namespace 'mmdm::session'
edit_writes.cpp(361,29): error: no member named 'number_text' in namespace 'mmdm::session'
probe_the_gesture_writes.cpp(476,46): error: no member named 'number_text' in namespace 'mmdm::session'
```

（`edit_writes.cpp` 共 13 条同类错误，probe 共 4 条。）`git grep -l 'session/the_answer.h' -- src/operators_next tests/probes` 是 14 个文件，不是两处。要真清掉，得把答案的拼法从旧会话层的头搬到更低一层，并改这 14 处 include；那超出本票“只动这些”的射程。

裁决（技负责，本票执行）：保留两处 include，在报告里记前提错误；另立 `10f`“答案的拼法搬到更低一层”，并把它写成 `11` 的前置。两处文件已原样恢复，`git diff -- src/operators_next/edit_writes.cpp tests/probes/probe_the_gesture_writes.cpp` 为空。

因此验收第 3 条的字面（`git grep 'the_answer' -- src/operators_next tests/probes` 为空）本票做不到；能给出的替代证据是：

- `git grep -n 'AppOutcome\|AppVerdict\|GizmoOpResult' -- src/operators_next tests/probes`：0 行；
- 两处文件 `git diff`：0 行；
- 这 14 处 include 是 `10f` 的输入，不是本票能删的东西。

## 六、五条读数

| # | 判据 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0。本次改动的文件 0 warning；基线与现树都有 23 行既有 warning（nanoem 第三方 `strncpy` 弃用、`core/persistent_key_map.h:91` 的 `-Wmissing-declarations`、一处既有 `-Wswitch`），没有新增 |
| 2 | `mise run lint` | exit 0 |
| 3 | `--smoke-test` 新形状 + 红证 | 18/18、4 个菜单 8/5/21/2、viewport 与 statusbar 的结构检查通过、i18n gaps=0，exit 0；改 objectName 后 exit 1，改回 exit 0（第二节、第三节） |
| 4 | 两处 include | 按裁决保留；前提错误与证据见 5.2；`10f` 接手 |
| 5 | 器械与两档测试 | `shadow_tree_runs.exe`：`instrument done steps=483 failures=0`，exit 0；fast `cases=134 passed=134 failed=0`（`20261113T105318Z-fast-j8`）；先 `mise run portable-build`，full `cases=196 passed=196 failed=0`（`20261113T110222Z-full-j8`） |

## 七、改动文件

新增：

- `src/gui_next/catalog_check.h`
- `src/gui_next/catalog_check.cpp`

修改：

- `src/gui_next/key_widgets.h`
- `src/gui_next/key_widgets.cpp`
- `src/gui_next/language.h`
- `src/gui_next/language.cpp`
- `src/gui_next/smoke.cpp`
- `src/gui_next/window.cpp`

红证期间临时改过、已原样恢复：`src/gui_next/viewport.cpp`。没有动 `i18n/catalog.tsv`（它的键已齐，gaps=0），没有动 `src/operators_next/` 与 `tests/probes/` 的任何文件。
