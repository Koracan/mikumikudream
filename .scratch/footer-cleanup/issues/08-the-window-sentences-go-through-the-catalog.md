# 08: 窗口自己造的那几句也走目录

**What to build:** 把窗口自己拼出来的失败句接进界面目录（en / zh 各一条、带占位符），随语言变；stderr 那一行仍是英文契约、仍带 `failed: `；提示里不再重复那个前缀。调用方自己译好的成品句（插件报的状态、commands 模块的话、算子的拒绝、时间视图的拒绝）原样显示，窗口不译。

要接的句子（今天都是 `src/gui/` 里的英文字面量）：

- `MainWindow::load_commands` 四句：这一跑没有数据根（所以 commands 模块没有路径）／没有 commands 模块在 %1／%1 那个 commands 模块没有交出对象／%1 那个 commands 模块导入失败：%2
- `MainWindow::load_plugins` 三句：没有 plugins 模块在 %1／%1 那个 plugins 模块没有交出对象／%1 那个 plugins 模块导入失败：%2
- `keymap.cpp` 的 `a_key_with_no_row_text`：键 %1 指向 %2，这一份场景没有那一行，所以那个键什么也不做
- `MainWindow::run_menu_row`：这一份场景没有名为 %1 的行；什么都没做
- `MainWindow::run_time_gesture`：时间视图的动作脚本不在这个程序旁边（%1），所以动作被答复了、什么都没发生
- `MainWindow::the_quit_script_says_close`：这个跑次里的 commands 模块不答 quit，所以有未存盘改动的会话会不问就关

（`commandsProblem` 这个属性与 stderr 仍要那份英文原句；提示那一份是同一件事的另一种渲染，不是第二个来源。`land_a_call` 里算子的拒绝、`command_failed`、`plugin_status` 与时间视图的 `problem` 都是别人的成品句，不动。）

**Blocked by:** 07

**Status:** ready-for-agent

- [ ] 上面每一句在提示里随语言变（en / zh 都能看到），而 stderr 那一行与 `commandsProblem` 仍是英文原句
- [ ] 提示里不再有 `failed: ` 前缀；失败仍由类别词与边框说是失败
- [ ] 既有判据适配（断言提示文本以 `failed:` 开头、或逐字比英文原句的那几条），`mise run test --tier fast` 与 `mise run lint` 绿
