# 10c4 报告：两笔小账

分支 `stageii/10c4-two-leftovers`，基线 `6a6c4663`，最终 `7a5f15c4`。

| 提交 | 内容 |
| --- | --- |
| `fa368911` | 一条键盘拖拽由它的手柄说出是哪一条，`ModalDrag::mode` 删掉 |
| `7a5f15c4` | 控制台那一行进表：菜单动作表一行 + 三条文案键 |

## 一、`ModalDrag::mode`

`g` / `r` 起的是平移还是旋转，`spec.handle` 已经在说（`TranslateXY` / `RotateView`）；`mode` 是同一件事的第二份说法，`71600b03` 之后没有一个读者。删掉的是声明（`src/operators_next/gizmo_machine.h`）、唯一写它的地方（`src/gui/interface_viewport.cpp` 的 `viewport_key`），以及 `tests/probes/probe_the_gizmo.cpp` 里同样只写不读的那一行。

`git grep -n 'ModalDrag' -- src | grep -i mode` 空。

## 二、控制台那一行

`mmdm_action_view_console` 现在是菜单动作表里的一行，与相邻的行同形：`switch_panel`、字面量 `panel=console`、`PanelSwitch` 的 `on`。窗口那一份特写随之消失 —— `build_the_menus` 里表外搭行那一段、`retranslate` 的重译、`apply_the_panels` 设勾、`the_console_toggle_name` / `the_console_toggle_menu` 两个 helper、`trigger_action` 的名字例外，全删；这一行只剩表里一处。

勾：`the_row_holds_a_cell` 从「四个命令 + 控制台的名字」变成 `switch_panel` 一类，`refresh_the_menus` 因此多一条 `switch_panel` 分支读 `view.panels()` 那一格。于是 Viewport / Time view / Panels 三行也带勾了 —— 它们读的正是同一批格。这是这一票唯一一处产品脸的变化。

文案：`action.view_console`、`action_tip.view_console`、`readme.walkthrough.note.view_console` 各一行 en / zh；`view.console` / `view.console_tip` 没有读者了，删掉。README 是生成的，注解键就是目录里那条 `readme.walkthrough.note.view_console`（本仓没有手写的 README.md）。

行数：`--call capability_table` 的 `menu` 从 30 行到 31 行（File 7 / Edit 4 / View 18 / Help 2）；View 菜单本身仍是 21 项 = 表内 18 行 + 3 条分隔线，「一行一行」现在真的对得上。`--call keymap` 仍 18 行。

## 三、五条读数

| # | 判据 | 读数 |
| --- | --- | --- |
| 1 | `ModalDrag` 的 mode | `git grep -n 'ModalDrag' -- src \| grep -i mode` 空 |
| 2 | 表与菜单同一行 | `capability_table` 的 `menu` 31 行（改前 30），控制台那一行 `mmdm_action_view_console -> switch_panel`、label `Python 控制台`；`--call keymap` 18 行、`f30399b0…` 与 10c3 那次逐字节相同 |
| 3 | 构建 / 卫生 | `mise run build` rc=0，改动过的文件零 warning（全树唯一一条 warning 在 `src/core/persistent_key_map.h:91`，基线就有、这一票没碰）；`mise run lint` rc=0 |
| 4 | 器械与档位 | `instrument done steps=483 failures=0`；fast `cases=134 passed=134`（`20261113T175944Z-fast-j4`）；self-test `cases=383 passed=383`（`20261113T180409Z-self-test-j4`）；full `cases=196 passed=196`（`20261113T181336Z-full-j4`）；`mise run pack` 绿：`build/dist/MikuMikuDream-0.1.0-win64-portable.zip`（77 entries, 29481588 bytes, sha256 `23d2c772…`） |
| 5 | 同一枚 exe 同输入两次 | `--api-json` 两次 `a99f81af…`；`--smoke-test` 两次 `041832b5…`；exe `build/mmdm_gui.exe` `524f7181…` |

pack 那一次验收：包内目录 35 条键（4 个菜单标题 + 31 行）两种语言都齐、孤儿 `action.*` 零条；README.txt 与 README.zh.txt 的菜单那一节都是 31 条，且与窗口自报的 31 条逐字相同。

## 四、留在别处的一条观察

`src/session/app_session.cpp` 的 `panel_toggles()` 里还有一条 `mmdm_action_view_console -> mmdm_menu_view`，而 `find_panel_toggle` 在 `src/` 里没有读者 —— 那是会话层的一张旧表，与本票这张表重复。`src/session` 不在这四个文件里，留给下一票。
