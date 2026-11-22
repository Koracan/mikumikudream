# 08: 所有调用者都把句子译好再交给提示

**What to build:** 提示只收成品句，它自己什么都不译；**说的人负责译好**。写在 C++ 里不算一种例外——C++ 调用点和 Python 调用点一样只是说话的人。这张票把仓库里所有会走到提示的调用点接上 i18n。

**分界**：票 07 改的是提示这个接口（类别词、双击、箭头）；这张改的是调用方。提示不接受目录键，也不替谁翻译。

## C++ 调用点（句子现在都是 `src/gui/` 里的英文字面量，要改成目录键 + 占位符）

- `MainWindow::load_commands` 四句：这一跑没有数据根（所以 commands 模块没有路径）／没有 commands 模块在 %1／%1 那个 commands 模块没有交出对象／%1 那个 commands 模块导入失败：%2
- `MainWindow::load_plugins` 三句：同上那一族（plugins 模块）
- `keymap.cpp` 的 `a_key_with_no_row_text`：键 %1 指向 %2，这一份场景没有那一行，所以那个键什么也不做
- `MainWindow::run_menu_row`：这一份场景没有名为 %1 的行；什么都没做
- `MainWindow::run_time_gesture`：时间视图的动作脚本不在这个程序旁边（%1），所以动作被答复了、什么都没发生
- `MainWindow::the_quit_script_says_close`：这个跑次里的 commands 模块不答 quit，所以有未存盘改动的会话会不问就关

`commandsProblem` 属性与 stderr 那一行**仍是英文原句、仍带 `failed: `**（那是接口契约）；交进提示的那一份是同一件事译好之后的成品句。提示里不再重复那个前缀（类别词已经说了它是失败）。

## Python 调用点（仓库里会走到提示的）

- `src/python_scripts/mmdm_plugins.py` 的 `_report`：`plugin '%s' at %s: %s: %s`，走 `mmdm_i18n.tr` 与主目录。
- `plugins/mmd_pmm/` 里经 `say` 交出去的每一句（`importer.py` 的导入摘要、`(no such file)`、`(cannot be read: %s)`、骨头名超 CP932 字节那一句、`imported %d model(s): …` 等），走 `mmdm_i18n.tr` 与插件自己的目录 `plugins/mmd_pmm/catalog.tsv`（en/zh 各一行，占位符自己定）。
- 插件 API `say(text)` 的契约不变：插件传成品句；宿主与窗口都不译它。

## 边界与判据

- 别人的成品句仍然原样显示：算子的拒绝（`land_a_call`）、`command_failed` 收到的命令行。它们不在这张票里。
- `plugins/mmd_pmm` 与 `mmdm_plugins.py` 的 stderr 诊断仍走英文（那是契约/日志），只有交进提示的那一份译。
- 既有判据里断言英文原句的（`test_111` 的 `startswith("failed:")`、`test_127` 逐字比摘要那几条、`test_120/122/124/128` 里比 `said` 的地方）改成判"提示里有类别词、并且带上了那个路径/名字/理由"这种可判的行为，不钉散文。
- 判据不许依赖 `.dsh` 里的本机缓冲。

**Blocked by:** 07

**Status:** ready-for-agent

- [ ] 上面每个调用点在提示里随语言变（en / zh 两半都能看到），而 stderr 与 `commandsProblem` 仍是英文原句
- [ ] 提示里不再有 `failed: ` 前缀；失败仍由类别词与边框说是失败
- [ ] Python 侧那个插件与宿主模块的句子都从它们各自的目录取，没有一个字面量直接进提示
- [ ] 既有判据适配完，`mise run test --tier fast` 与 `mise run lint` 绿
