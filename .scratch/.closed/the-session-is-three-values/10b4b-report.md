# 10b4b 报告：影子窗口立起来，36 条界面算子接上

分支 `stageii/10b4b-the-shadow-window`，基线 `06ff0028`，两个提交：

| 提交 | 内容 |
| --- | --- |
| `4b5c9c4a` | 影子窗口：四个菜单（8/5/21/2）、三个停靠、控制台与帮助两份默认隐藏的面板、状态行（含进度格）、中缝（视口占位 + 时间视图）、结构树。窗口持有 `host_next::SessionHost`（三份值的唯一宿主），每一次写都问口 |
| `5c3670e7` | 36 条界面算子：窗口与菜单 17、结构视图 5、时间视图 7、视口与面板两格 7；另加 `--call NAME [k=v ...]` 这条一次调用的入口 |

最终 sha：`5c3670e736bd3e95ab2f3c892884f0b755e0e3aa`。

## 一、六条读数

| # | 判据 | 读数 |
| --- | --- | --- |
| 1 | `--smoke-test` 与旧那枚逐字相同 | **绿（技负责 2026-11-14 裁 (a)）**：stdout 19 行逐字节相同——窗口 1338x800、key widgets=18/18（11 个查尺寸）、menus=文件,编辑,视图,帮助、top-level widgets=6；pixel 读数 central 756x758 / viewport 756x543 / time_view 756x211 / grid 730x149 / frame 76x22 / play 56x19 / dock_structure 250x758 / structure_tree 250x742 / dock_properties 320x758 / properties_body 320x742 / statusbar 1338x25。差的第 20 行是旧那枚让**旧会话层**还绘图设备时打的 `[OK] offscreen session: released devices=0 …`；影子这枚不持有绘图设备（占位视口），不印那一行——印了就是给一个从不存在的设备编读数。旧那枚另往 stderr 打一条 gpu 渲染器 WARN，影子不问渲染器 |
| 2 | 36 条界面算子全部有实现并且答得出 | **绿**：36 条各调一次，没有一条落到 `has the name and no answer behind it`。余下的拒绝都是关于具体事实的：`console` 说这枚前端没有 Python 宿主（内嵌 Python 是 10c 的端口，这里再绑一份就是第二套宿主）；`ask_choice`/`ask_path` 在 offscreen 上说没有可放对话框的显示；`structure_row`/`time_cell` 在空会话上点名 `bone:0` 不在行模型里（空会话只有镜头那一行）；`pixel_of` 说占位视口没画过任何一帧，骨没有像素（10e）|
| 3 | `--api-json` 仍 111 条，名字集合逐条相同 | **绿**：`names 111`；与旧那枚差集两边为空；39 条界面算子的 name/writes/params/visible 四格逐格相同 |
| 4 | 影子树零 include 旧层 | **绿**：`git grep '#include "gui/\|session/\|operators/\|control/' -- src/gui_next` 为空（rc=1） |
| 5 | 自己的链接行只列 Qt 与新三层 | **绿**：`mmdm_gui_next` 的 `target_link_libraries` 是 `Qt6::Widgets`、`mmdm_host_next`、`mmdm_operators_next`、`mmdm_session_next`（这一票把宿主那层加进来：窗口持有 `SessionHost`，不另造宿主）。链接行里的旧库逐条指到两条已记录的临时边，见第二节 |
| 6 | 旧 `mmdm_gui.exe` 仍能编能跑；器械 failures=0；fast 134 绿 | **绿（full 未跑）**：两枚并存，旧那枚 `--smoke-test`/`--self-test`/`--api-json` 照跑；器械 `instrument done steps=483 failures=0`；fast `cases=134 passed=134 failed=0 errored=0 skipped=0 unknown=0 => green`（`build/test-results/20261113T101806Z-fast-j8.txt`，`@4b5c9c4a`、`dirty=yes` 是提交前那一棵树的读数）。`--self-test` 与旧那枚 diff 为空。full 196 要先 `mise run portable-build`，本轮没跑 |

## 二、判据 5 的链接行对照

自己的那一行（`target_link_libraries` 原样）：

```
Qt6::Widgets  mmdm_host_next  mmdm_operators_next  mmdm_session_next
```

链接行里的旧库与它来自的那条边：

| 链接行里的旧库 | 来自哪条边 | 记录在哪 |
| --- | --- | --- |
| `src\operators\mmdm_operators.lib`、`src\session\mmdm_session.lib`、`src\fixtures\mmdm_fixtures.lib` | `mmdm_host_next` PUBLIC 链 `mmdm_operators`/`mmdm_session`/`mmdm_control`（`src/host_next/CMakeLists.txt`） | 10b3 报告第八节（10c 删 `mmdm_control` 那条） |
| 同上三条 | `mmdm_operators_next` PUBLIC 链（借旧会话层那批类型，`src/operators_next/CMakeLists.txt` 自己写着是临时的） | 10b4 报告第三节（三份值搬进新会话层后这条自然消失） |
| `src\control\mmdm_control.lib` | `mmdm_host_next` | 10b3 报告第八节 |

## 三、两个提交各做了什么

**窗口**（`4b5c9c4a`）。`window.cpp` 是那一扇窗：菜单从 `action_table.cpp` 的 28 行建（分隔符四处：file→quit、edit→build_controllers、view→gizmo、view→play_pause、view→step_back_one），另加 View 菜单那一行控制台开关；中缝是 `QSplitter`，视口 72 / 时间视图 28，被点名的那一块拿走多少像素共边那块就少多少；三个停靠、状态行（端口格、语言键、进度格与取消键，后两个默认隐藏）、帮助面板默认隐藏。窗口是 `operators::OperatorCallListener`：最外层一次调用收尾时它读一遍三份值把控件摆到位，读的是 `operators::the_rows_of(edit)`（派生存储那唯一一份）与 `edit.project().timeline()`，`properties` 那条读数自己带着骨骼那一格。

**36 条**（`5c3670e7`）。按族分四个文件：`interface_window.cpp`（17）、`interface_structure.cpp`（5）、`interface_time.cpp`（7）、`interface_viewport.cpp`（7），注册在 `interface_operators.cpp` 一行一个族。写面仍由实现类型读出来，所以 `--api-json` 的四格没动。

两条要说明的实现取舍：

- `gizmo_mouse` / `viewport_key` 用 `operators::the_gizmo_machine()`（手势的开始、走、放手、取消都是它），并把这一次用到的像素对写回视图那一格：视图没带像素对时取窗口视口此刻的像素——画的那块控件是唯一知道"多大"的地方。
- `properties_field` 的 typing 把文字放进面板那一格（面板就是那个环境），commit/blur/step 用 `core/edit_data_write.h` 的 `write_a_bone_key` 把这一帧的姿势写成一条键（已有的键保留它的插值曲线），delta 跟着答案走，撤销步仍由口的检查点压。

## 四、没做的

- `mise run test --tier full`（196）：要先 `mise run portable-build`，本轮没跑。
- `python --script`：10c。
- 真视口：10e（这一票按技负责的裁决不做进来，占位视口只记"会话交过来的那一帧的名字"）。
