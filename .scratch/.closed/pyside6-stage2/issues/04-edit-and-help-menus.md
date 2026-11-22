# 04: Edit / Help 菜单

**What to build:** Edit 的撤销、重做、写键、起始帧，以及 Help 的用法、关于，都变成静态 QML 行；撤销/重做按历史变灰，起始帧仍弹 Stage 1 的整数框，Help 仍显示原来的文字。

**Blocked by:** 02, 03

**Status:** done

- [x] Undo/Redo 行在历史空/满时 enabled 正确，触发后历史移动。
- [x] Keypose 行把当前帧的姿势写成键，与旧行一致。
- [x] 起始帧行走 `commands`，弹整数框，写入 `start_frame`。
- [x] Help 的 Usage/About 行显示与旧行相同的文字。
- [x] 六行的 label 与快捷键由翻译 pass 填，切换语言后更新。

## 落地

- `a0668e3c`：Edit 四行（撤销、重做、写键、设置起始帧）与 Help 两行成了场景自己的 `ShellAction`；撤销/重做绑 `backend.canUndo/canRedo`，起始帧行受 `commandsReady` 管并调 `commands.set_start_frame()`。六行离开 action table。
- `MainWindow::run_menu_row(name)` 成为按名字解析目标的唯一入口：先找场景里同 `objectName` 的 `QQuickAction` 并 `trigger()`，再回落到表（当时还留着）；keymap 的 `MenuRow`、`menu_row_triggered` 与时间视图的播放按钮都走它——所以行移出表之后键盘没有静默失效。
- `tests/test_112`（7 例）：六行都在、两种语言的文字与提示等于 catalog、标题 `编辑/Edit`、`帮助/Help`、快捷键 `Ctrl+Z`/`Ctrl+Shift+Z`/`Return`、历史空/一步/撤销/重做四种状态下 `enabled` 与光标都跟着走；`ctrl+z`/`ctrl+y` 与点击落到同一行、效果逐格相同；写键行与 `keypose(frame=11)` 写出同样的键；起始帧行经对话框缝问 `[title, label, 0, 0, 2147483647]` 并写入 37，取消则不写。
- `tests/test_111` 的「数据行变灰」从六条扩到七条（起始帧行也受 `commandsReady` 管），用例名随之改成 `test_the_data_rows_are_off_and_a_cpp_row_still_works`。
## 落地

- `a0668e3c`：Edit 四行（撤销、重做、写键、设置起始帧）与 Help 两行成了场景自己的 `ShellAction`；撤销/重做绑 `backend.canUndo/canRedo`，起始帧行受 `commandsReady` 管并调 `commands.set_start_frame()`。六行离开 action table。
- `MainWindow::run_menu_row(name)` 成为按名字解析目标的唯一入口：先找场景里同 `objectName` 的 `QQuickAction` 并 `trigger()`，再回落到表（当时还留着）；keymap 的 `MenuRow`、`menu_row_triggered` 与时间视图的播放按钮都走它——所以行移出表之后键盘没有静默失效。
- `tests/test_112`（7 例）：六行都在、两种语言的文字与提示等于 catalog、标题 `编辑/Edit`、`帮助/Help`、快捷键 `Ctrl+Z`/`Ctrl+Shift+Z`/`Return`、历史空/一步/撤销/重做四种状态下 `enabled` 与光标都跟着走；`ctrl+z`/`ctrl+y` 与点击落到同一行、效果逐格相同；写键行与 `keypose(frame=11)` 写出同样的键；起始帧行经对话框缝问 `[title, label, 0, 0, 2147483647]` 并写入 37，取消则不写。
- `tests/test_111` 的「数据行变灰」从六条扩到七条（起始帧行也受 `commandsReady` 管），用例名随之改成 `test_the_data_rows_are_off_and_a_cpp_row_still_works`。
