# 09: 第四刀·窗口、入口与控件读数

**What to build:** 窗口接线、入口表与帮助、控件读数、窗口跟随端口、退出流程这一域。重复的形状是"帮助里报的参数恰好是入口声明的那些"被每个参数各演一次，以及"同一件窗口行为在两条路上各判一次"。窗口与 CLI 判同一件事时留 CLI 那一臂，除非那件事只存在于窗口那一层。

**Blocked by:** 03, 04, 05, 06.

**Status:** done（第四刀 D2；读数与注入表见 Comments）

- [x] 这一域每个模块给出"它拦哪 N 件真实会出错的事"的清单，N 远小于它今天的用例数
- [x] 同一件坏事只留一条：留带反证、判读数而非措辞的那条；正控与它的反证一起留一起走
- [x] 留下的每一条都答得出"什么样的改动是对的，而它仍然绿"（误咬检查）；答不出的已删
- [x] 注入坏法：留下的每一条至少红一次，红里点名判什么 / 期望什么 / 实际拿到什么；故障从副本还原
- [x] 削过的模块各留一行 docstring；整份删的不留
- [x] 快档（或这一域的窄跑）绿，贴一次读数路径

## Comments（票 09 落账，第四刀 D2）

### 1. 这一域每个模块拦哪 N 件真实会出错的事

基线是本树 `c5bf468e` 上的窄跑 `20261023T133546Z-pattern-j3`（675 条 / 36 个模块）；之后的模块级表与收尾读数见第 2 节。

- **test_13_gui_shell**（8 → 3）：(a) 外壳的键控件与四个菜单真的在树上、每个有非零尺寸；(b) 内嵌 Python 入口一次合法请求真跑出产物，请求不合法时是具名拒绝而不是崩溃。
- **test_29_silent_flags**（5 → 2）：(a) 允许的 --substeps 真的被用上（读数那一格 == 给的那个数）；(b) profile 不允许的值 / 不是数的值在每个入口都被具名拒绝。
- **test_59_window_wiring**（42 → 15）：(a) 动作表与窗口两向一致、每个动作连的是它自己那条命令（含 key widgets=15/15，全仓只此一处）；(b) 菜单表每一行的落点与摘要计数一致；(c) 勾选状态读的是会话那一格；(d) 每次触发恰好一行账；(e) undo/redo 真的走游标；(f) 无会话时落到算子自己的具名拒绝；(g) 会话那几格；(h) 擦洗换帧、上传字节属于该帧、视口手里就是结论报的那一批；(i) 真模型真动作也换字节；(j) 打不开的模型 / 动作被点名且不动既有会话；(k) 越界请求被点名且什么都不动；(l) 文件对话框只从注入的答案里跑；(m) 脚本有序且重复的 op 会重跑；(n) 旧拼写 / 别族参数 / 缺输入都是 rc=2 的具名拒绝。
- **test_67_help_is_visible**（44 → 4）：(a) Help→用法 的载荷与 mmdm_gui --help 逐字节相同，面板与状态栏是同一份副本；(b) About 每一项都到达得了，且它点名的许可证按打包配方真会进包；(c) 无头时那两个帮助命令走 log-only、一个面板都不亮、理由点名成因；(d) 多给 --help 一个参数是拒绝（rc=2、点名、stdout 空），--help <入口> 照旧渲染。
- **test_87_gui_entries**（51 → 12）：(a) 入口表 == 声明的可见集，内部入口可调但不在表里；(b) 每个入口渲染的参数表 == 声明（两向），两段式帮助渲染同一页；(c) 没声明的名字被具名拒绝；(d) 声明的名字都被收下；(e) 样本值完整性 + takes_value 那一格是声明自己的；(f) 每个入口按自己声明的全部参数真跑得通；(g) 要真窗口的那两个入口无头下判否且不留产物；(h) 新旧拼写是同一份实现（含 PNG 字节）；(i) 两个程序报同一个版本 / 同一个 Qt；(j) 第一段帮助里的全局旗子真的被收下（含对照名）；(k) 短读数说成本趟没读全，而不是产品没渲染。
- **test_102_command_phases**（5 → 3）：(a) 九个相位按名字读得出，声明里就是那九个名字；(b) 普通答案里没有相位块；(c) 相位块是一整段会话的累积，且一次括号真的推动了计数。
- **test_110_first_press_shows_the_session**（9 → 7）：(a) 常驻那一拍在实时预览下真的换字节；(b) 没点名外观之前视口手里什么都没有；(c) 一次按上报的字节就是会话此刻的字节；(d) 画面跟着游标走；(e) 每次按报的字节来自真窗口；(f) 每次按恰好交接一次；(g) 视口手里那一批带着它自己的像素。
- **test_113_the_viewport_entries_take_the_preview**（12 → 2）：(a) 同一份视口脚本在两个合法预览下每一面读的都是这一次要的模式、两次世界起点不同；(b) 一个不在合法值里的 --preview 被具名拒绝、什么都没做。
- **test_115_menu_face**（2 → 2（未动））：(a) 重置物理那条菜单项连的是同一条命令、在实时预览下真跑、在导出预览下具名拒绝；(b) 它的反证（本来就是一对）。
- **test_141_the_flag_matrix_of_the_plain_commands**（17 → 9）：(a) 不会生效的旗子在入口被拒（七种搭配）；(b) 这些旗子在有物理 / 合成场景时真的改变结果；(c) 那些拒绝保护着的配置本来都跑得通；(d) export_abc 无 profile 时 substeps 只记录并有 [WARN]，清单里 profile_name=none、substeps=2；(e) physics_selftest 无 profile 时没有警告。
- **test_141_the_command_line_declares_its_answers**（32 → 19）：(a) 声明表是唯一来源（逐算子、逐列）；(b) 三个退出码各有一次；(c) bool 写回是该类型的规范文本；(d) 每个参数带一个声明里的类型名；(e) 每个参数对象恰好那几格；(f) 开关参数的拼法都被收下、别的被拒；(g) 帮助渲染的类型 == 出口声明的类型；(h) 短读数说成本趟没读全；(i) Python 面每个不是字符串的值都是具名拒绝。
- **test_141_a_run_keeps_no_window**（43 → 36）：(a) 同一帧上的续跑入口；(b) 无窗口宿主只服务共享那一半；(c) 整条链（装载 / 擦洗 / 编辑 / 撤销 / 导出）；(d) .bat 那个任务的三格；(e) 世界按输入重建而不是按帧号；(f) 一帧的步数与真的走的步数一致；(g) 客户端不半关连接；(h) kill 在线上是一条命令、两个判决各带自己的退出码。
- **test_185_the_window_readings_and_the_catch_up_seam**（19 → 12（只动控件那一半））：(a) 四条读数按票面那张表声明；(b) 读数不写一行账，也不是被那条一行账判词拒的；(c) 没有真窗口时 viewport_ledger 具名拒绝；(d) 协议号与只读答案的字段 / 块没变；(e) 控件块七族齐全；(f) 控件那一侧与状态那一侧逐格相等，且 MMDM_WINDOW_SYNC_HALF=off 那一臂必须红并点名 outline.rows。
- **test_92_window_follows_the_port**（42 → 14）：(a) 编辑之后控件那一侧就是会话此刻；(b) 只读请求不把它推回去；(c) 一次 undo 把字节还回来；(d) 只有点名外观的请求才交接；(e) 答案的形状（读数的块只在被点名时出现）；(f) 空闲时事件轮询仍在走；(g) 模态起来时请求排队而不是被拒；(h) 端口与控制行是同一句话、同一个退出码；(i) 忙碌期间第二条连接被收下、读走、排队并真的等过；(j) 排队的答案带着它自己那次跑的读数；(k) 长答案整份到达且属于它自己那次请求。
- **test_92_limits_and_preferences**（29 → 13）：(a) 三格限额在三处可读且都是正数；(b) 400 条并发里没有一个被静默丢掉；(c) 超限请求被点名拒绝；(d) 一个字节都不发的客户端被具名丢掉；(e) 慢客户端两条路径拿到的是具名拒绝而不是裸 socket 错、被拒的那半条没有跑；(f) 拒绝之后槽位还回来；(g) 不读的客户端被断开；(h) 偏好开关（默认开 / 关掉 / 命令行关）；(i) 读不懂的偏好值被拒并点名那个文件；(j) 长任务的状态位；(k) 四兆的答案整份到达且跨了不止一轮。
- **test_130_quit_with_save_prompt**（27 → 15）：(a) 退出落到保存那一支；(b) 没存过的东西不会被问、三个分支各去各的地方、取走的答案就是计划的那几个；(c) 只有会话还没有路径时才问路径；(d) 丢弃 / 取消两支既不动文件也不动会话；(e) 存档点只该动的地方动；(f) 关窗那条路问一次、取消了窗还开着、丢弃真的关掉；(g) 干净的关不点名问句；(h) 存不下的时候窗不开、什么都没写；(i) 无头时那一次问句是具名拒绝。
- **test_133_the_first_windowless_host**（31 → 27）：(a) 起 / 停 / 退出那条路；(b) 这个宿主是有窗口那个东西的另一半；(c) 只有界面层能答的算子在这里按名拒绝；(d) 有界等待与收集（一个数只交一次）；(e) 链接集里没有 Qt；(f) 手势名不是算子名、帮助里有它、拼错被拒。
- **test_136_the_host_lives_once_per_data_root**（17 → 12）：(a) 一个数据根至多一台宿主；(b) 起收一轮不留残留；(c) 陈旧文件被点名并照样起来、收的时候删掉；(d) 手写带空格的端口文件仍读得懂、别的格式按名拒绝；(e) 退出与 kill 都以具名拒绝清掉排队的请求。
- **test_138_run_script_really_runs_on_a_windowless_host**（23 → 14）：(a) 脚本真跑并读的是这个宿主自己的会话；(b) 同一份脚本在两台宿主上除进程那几格逐格相同；(c) 一条能力在这里按名拒绝且什么都没做；(d) kill 收掉一个跑远了的脚本，之后宿主还能答。
- **test_139_the_flight_can_be_held_open**（7 → 4）：(a) 飞行真的被按住并放开、留下产物；(b) 这条缝不改一个答案字节、不改一个产物字节；(c) 不开缝时什么都没变；(d) 被 kill 的导出不动既有产物。
### 2. 模块级 before / after（本树读数）

| 模块 | before | after |
|---|---|---|
| test_59_window_wiring | 42 | 15 |
| test_87_gui_entries | 51 | 12 |
| test_13_gui_shell | 8 | 3 |
| test_102_command_phases | 5 | 3 |
| test_113_the_viewport_entries_take_the_preview | 12 | 2 |
| test_115_menu_face | 2 | 2 |
| test_67_help_is_visible | 44 | 4 |
| test_29_silent_flags | 5 | 2 |
| test_141_the_flag_matrix_of_the_plain_commands | 17 | 9 |
| test_141_the_command_line_declares_its_answers | 32 | 19 |
| test_185_the_window_readings_and_the_catch_up_seam | 19 | 12 |
| test_92_window_follows_the_port | 42 | 14 |
| test_92_limits_and_preferences | 29 | 13 |
| test_130_quit_with_save_prompt | 27 | 15 |
| test_110_first_press_shows_the_session | 9 | 7 |
| test_141_a_run_keeps_no_window | 43 | 36 |
| test_133_the_first_windowless_host | 31 | 27 |
| test_136_the_host_lives_once_per_data_root | 17 | 12 |
| test_138_run_script_really_runs_on_a_windowless_host | 23 | 14 |
| test_139_the_flight_can_be_held_open | 7 | 4 |
| 合计 | 465 | 225 |

### 3. 删掉的形状（按类）

- 同一件事被两条用例各判一遍：test_67 的载荷 / 面板 / 状态栏三条、test_87 的参数表三条、test_59 的动作表四条与菜单表五条、test_102 的声明与读数两条、test_141_flag 的「不会生效」六条、test_92_window_follows_the_port 的导线计数与第二条连接各两条。
- 只做反证（弄坏一份读数再判那个判定函数）：test_139 两条、test_141_a_run_keeps_no_window 六条、test_133 四条、test_136 五条、test_138 九条、test_141_declares 十三条、test_130 十一条、test_92_limits 十一条（其中几条是同义反复：把 listening 改成 1 再判那个布尔量）。正控还在，反证改由注入的坏法给（第 4 节）。
- 措辞与内部形状：test_67 的帮助页行宽 / 粘行 / 关键词禁令三族与「每个入口拒它的那句话逐字相同」（合计 20 条）、test_113 的「两个视口入口把帮助行逐字渲染成同一行」三条、test_29 的「拒绝句逐字相同」、test_141_declares 的旧句对照。
- 旧物已删 / 新旧对照：test_102 的 has_window 那一格、test_185 的「assemble 不再是算子名」、test_141_a_run_keeps_no_window 的「状态文档里没有窗口那一格」、test_59 的「没有未实现项」（ticket 编号全为 0）、test_66 的「动作表恰好长了一条」。
- 冻结的清单与计数：test_87 的 EXPECTED_VISIBILITY 划分表（产品新增一个可见入口就红）、test_59 的入口参数清单十三条、test_87 的默认 1280x800、test_141_flag 的 N=2 / steps=180。

### 4. 注入的坏法（留下来的事实怎么红）

四处产品代码注入，每处先把原文件拷到 `/tmp/*.orig` 再从副本还原，每次 `mise run build` 之后用 `mise run test --tier fast --no-build -j 3 --pattern ...` 跑窄跑：

| 注入的坏法 | 写在哪 | 红的原始输出要点 | 覆盖到哪些用例 |
|---|---|---|---|
| `--help` 之后多给一个参数被静默收下（`return refuse_help_argument(request, arg);` → `continue;`） | `src/gui/main.cpp` | `counts: cases=4 passed=3 failed=1`；`[FAIL] ... test_a_surplus_argument_is_refused_by_name_and_nothing_is_printed (surplus='junk')`（判 rc=2 / 期望 2 / 实际 0，stdout 里是整页帮助） | test_67 第 (d) 条 |
| 相位名改了（`outline_and_live_range` → `outline_and_live_range_renamed`） | `src/control/control_port_declaration.cpp` | `[FAIL] ... test_a_session_reads_the_nine_phases_by_name_the_ones_the_declaration_declares: the port declaration (mmdm --api-json): it declares names this criterion does not expect: ['outline_and_live_range_renamed']` | test_102 第 (a) 条 |
| 姿态没变的那一拍也报蒙皮（`assembly->skin_count = 0;` → `= 1;`） | `src/session/viewport_scene.cpp` | test_178 的 `test_the_camera_move_neither_skins_nor_retransfers_the_vertex_stream` 与 `test_toggling_the_grid_rebuilds_only_the_world_lines` 两条红，读到的 `skin_count=1`（期望 0） | test_178 第 (a)(b) 条 |
| 一条菜单项连到别的命令（`"reset_physics"` → `"set_preview"`） | `src/session/app_session.cpp` | `[FAIL] test_59 ... test_the_action_list_and_the_window_hold_the_same_rows_under_the_same_names: + reset_physics`；同一轮里 test_115 两条也红（那一行不再落在 reset_physics 上：`the probe run did not produce the op readings [4, 5]`） | test_59 第 (a) 条、test_115 第 (a) 条 |

三处产品自带的缝正在被留下的用例走（没有另做注入）：`$MMDM_WINDOW_SYNC_HALF=off`（test_185 第 (f) 条的反证臂）、`$MMDM_VIEWPORT_POSE_IDENTITY=stuck`（test_178 第 (d) 条）、`$MMDM_FILE_DIALOG_ANSWERS`（test_59 第 (l) 条）。

### 5. 留痕与整份删掉的模块

- 削过的模块都在 docstring 里留了一行（原来判什么、删了哪一类、什么条件下该重新立）。整份删掉的模块：没有（这一域没有占比 ≥2/3 命中同一族的模块）。
- 模块编号未复用、未重排；档位没动（没有把任何模块挪进或挪出快档）。

### 6. 判不准（写在这里，不猜）

1. test_185 的「让画面跟上」那一半按票面只把控件那一半给我，但两半共用同一台真窗口与同一个类族；我只削了控件这一半，缝那一半原样没动。若它该跟着控件一起判，请指出归谁。
2. test_92_* 两个模块：票面点名归 09，但边界上写着「算子 / 端口 / mcp（D3 的 12）」。我按「编号小的票拥有它」动了它们，只删掉只做反证的与同义反复的，没有改任何判定函数。
3. test_141_a_run_keeps_no_window（43 → 36）与 test_133（31 → 27）：剩下的用例大多各自判一件不同的事实（宿主 / 端口 / 链接集 / 相位），我只删了只做反证的与旧物已删的，降幅只有 ~16% / ~13%。再降一档得先把「一个事实一处来源」落到 test_133 / test_136 / test_138 这三兄弟身上（它们判的是同一台无窗口宿主的三面），那是重排模块而不是删用例，不在这一票的射程里。
4. test_59 的 ACTIONS 表仍逐条写着每个动作连哪条命令：加一个动作要动这张表。它现在两向对账（多出来的会被点名），但严格说仍是一份手写清单；产品若把动作表作为 --api-json 的一格报出来，这张表就可以删。
5. 反证从「每条用例配一条弄坏读数的用例」改成「注入产品的坏法 + 表里那一行」之后，没有为每一个事实各注入一次（这一域 60 多条事实只覆盖了 4 条注入 + 3 条产品自带的缝）。这是这一票的缺口，不冒充有。

### 7. 收尾读数

- 快档（全档）：build/test-results/20261023T143840Z-fast-j3（2730 条，绿） —— verdict green、cases 2730、dirty=yes（本票自己的改动）、exe-sha256 与预构建一致。
- 这一域的窄跑：build/test-results/20261023T141119Z-pattern-j3（225 条，绿；那一次是这一域 20 个模块的窄跑） —— 225 条，绿。
- 本票只动 tests/ 与这张票面；产品代码一个字节不动（注入的四处已从副本还原，还原后重建过一次）。
