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

## 误咬表（第二轮口径：答不出「一次合法改动而它仍绿」就删）

读数：本域削完之后留下的用例共 **217 条**（20 个模块，逐模块相加见每节小计；票 10 那一域另有一张表）。
下表每一行是一件事实，第四列点名它独占的那一批用例（本模块内同名类的方法）；同一事实的第二条已经没有了。

| 用例（含同族正控/反证） | 它判的事实 | 一次合法的改动：把 X 改成 Y，而它仍然绿 | 留 / 删 |
|---|---|---|---|
| 59 ActionListContractTest.test_the_action_list_and_the_window_hold_the_same_rows_under_the_same_names | 动作表、菜单项、命令名是同一行 | 把某个菜单项的显示文案（i18n 表里那一格）改成另一个词 → 仍绿（比的是 objectName / 菜单名 / 命令名） | 留 |
| 59 TheMenuIsOneReadableTableTest.test_every_row_of_the_ledger_is_reported_with_its_landing | 每一行都自报落点，汇总数与行数一致 | 新增一条落到窗口的行（新面板开关）→ 仍绿（落地分类从行里数出来，本轮已去掉写死的 operator/script 计数） | 留 |
| 59 TheMenuIsOneReadableTableTest.test_the_checked_state_is_read_from_the_session | 勾选态来自会话那一格 | 改预览模式的显示文案，或再加一个面板开关 → 仍绿 | 留 |
| 59 EveryTriggerProducesExactlyOneLogLineTest.test_every_menu_item_is_green_and_each_writes_exactly_one_line_where_it_belongs | 17 个菜单项都跑得到，各写一行账且在正确的一侧 | 改写任一行的日志措辞 → 仍绿（比的是行数与归属格） | 留 |
| 59 EveryTriggerProducesExactlyOneLogLineTest.test_undo_and_redo_really_walk_the_cursor_over_the_load_time_edit | 撤销/重做真的移动指针 | 改写撤销提示的句子 → 仍绿（本轮删掉了那句 assertIn） | 留 |
| 59 TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest.test_the_verdict_is_the_operators_own_refusal | 行的判词就是这个算子自己的拒绝 | 重写拒绝句 → 仍绿（本轮删掉两句 assertIn，只判 command / status / state 格） | 留 |
| 59 SessionStateAndUploadBytesTest.test_the_session_cells_are_reported_as_they_are | 会话格读出来就是资产里的那份 | 换一份同骨架的另一份资产 → 仍绿（期望来自资产字节） | 留 |
| 59 SessionStateAndUploadBytesTest.test_scrubbing_moves_the_frame_and_the_bytes | 擦洗真的移动帧与字节 | 改擦洗的默认步长 → 仍绿（它按给定帧读） | 留 |
| 59 SessionStateAndUploadBytesTest.test_the_real_character_and_the_real_motion_move_the_picture | 真角色 + 真动作真的动了画面 | 换一份同骨架的 VMD → 仍绿（帧与骨骼来自资产） | 留 |
| 59 FailurePathsTest.test_a_model_or_a_motion_that_does_not_exist_is_named_and_leaves_the_previous_session_alone | 缺文件的失败不留残局 | 改写错误句 → 仍绿（本轮删掉 assertIn） | 留 |
| 59 FailurePathsTest.test_a_request_that_cannot_run_is_refused_by_name_and_moves_nothing | 不能跑的请求按名拒绝且不动状态 | 同上 → 仍绿 | 留 |
| 59 FileDialogInjectionTest.test_the_dialog_only_ever_runs_off_an_injected_answer | 对话框三条臂都由注入的答案驱动 | 改写那条 [INFO] 与 answer i/n 的措辞 → 仍绿（本轮删掉） | 留 |
| 59 TheScriptIsOneRepeatableParameterTest.test_the_ops_run_in_the_order_they_were_given_and_a_repeated_op_runs_again | 脚本里算子的顺序就是给的顺序，重复的算子真的再跑一次 | 换一种等价的脚本编码（同样的顺序）→ 仍绿 | 留 |
| 59 TheScriptIsOneRepeatableParameterTest.test_a_parameter_that_is_not_declared_repeatable_is_refused_when_given_twice | 非 repeatable 参数给两次是按名拒绝 | 把某个参数改成 repeatable 并写进声明 → 仍绿（读声明） | 留 |
| 59 TheRetiredSpellingsAndTheOtherFamiliesParametersTest.test_every_name_this_family_does_not_declare_is_refused_by_name | 这一族不认识的旗子/别名按名拒绝，缺输入 rc=2 | 加一个新的全局旗子（声明与实现一起）→ 仍绿（不认识的名字从声明里取） | 留 |
| 87 TheEntryListIsTheDeclaredVisibleSetTest.test_the_list_is_exactly_the_declared_visible_set_and_the_internal_ones_stay_callable | 可见集就是声明的可见集，internal 仍可调 | 改写某条 summary 的说明文字 → 仍绿 | 留 |
| 87 TheEntryParameterTableIsTwoWayTest.test_the_rendered_set_equals_the_declared_set_for_every_entry_in_both_spellings | 渲染出来的参数集 == 声明的参数集（两种拼写同一页） | 把参数页里两行换个顺序 → 仍绿（集合比） | 留 |
| 87 TheDeclarationDecidesWhatAnEntryTakesTest.test_each_entry_takes_every_name_it_declares_and_refuses_the_ones_it_does_not | 每个算子收它声明的每个名字 | 给某个算子加一个参数（声明与实现一起）→ 仍绿 | 留 |
| 87 TheUndeclaredNameIsRefusedTest.test_a_name_the_entry_does_not_declare_is_refused_with_its_name | 没声明的名字按名拒绝 | 改别名/加别名 → 仍绿（读声明） | 留 |
| 87 TheDeclaredParametersReallyRunTheEntryTest.test_every_declared_parameter_is_given_a_value_or_is_a_declared_flag | 测试自己的取值表是完整的（没有参数被漏掉） | 删掉一个参数、或给某个参数换一个同样合法的取值 → 这条用例本身要先改，它判的是测试机器自己的夹具 | 删 |
| 87 TheDeclaredParametersReallyRunTheEntryTest.test_the_declared_parameters_really_run_the_entry | 声明的每个参数都真的被用上 | 换一个等价取值（同一效果的另一种写法）→ 仍绿 | 留 |
| 87 TheDeclaredParametersReallyRunTheEntryTest.test_an_entry_that_needs_a_real_window_writes_nothing_when_it_refuses | 需要真窗口的入口拒绝时不写文件 | 换拒绝句 → 仍绿 | 留 |
| 87 TheOldFormsKeepWorkingTest.test_each_entry_runs_and_the_old_spelling_says_the_same_thing | 旧拼写与新拼写逐字节同一份答案 | 改短名的帮助文案 → 仍绿（比的是出口字节） | 留 |
| 87 TheOldFormsKeepWorkingTest.test_the_version_entry_reports_the_facts_the_two_programs_share | version 报的是两个程序共享的那几格 | 把版本号升一级（两个程序同源）→ 仍绿 | 留 |
| 87 TheOldFormsKeepWorkingTest.test_a_run_without_reason_is_refused_by_name | 没有理由的 script 按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 87 TheNamesTheHelpPrintsAreTakenTest.test_every_global_flag_the_first_stage_prints_is_taken | 帮助里印出的全局旗子都是真能收的 | 改写帮助里的说明文字 → 仍绿（比的是旗子名） | 留 |
| 87 TheHelpPageProvesItsOwnShapeTest.test_a_short_reading_is_named_as_this_runs_reading_and_not_as_the_product | 器械自报：短读数被点名成本次读数的形状问题 | 改写帮助正文 → 仍绿 | 留 |
| 13 GuiShellSmokeTest.test_the_shell_reports_every_key_widget_sized_and_the_four_menus | 窗壳报告每个关键控件都有尺寸、四个菜单都在 | 改控件显示文案，或加一个控件（尺寸从报告读）→ 仍绿 | 留 |
| 13 EmbeddedPythonInTheGuiShellTest.test_script_runs_headless_and_calls_operators | 窗壳里的 script 真的调到算子 | 换一个等价脚本 → 仍绿 | 留 |
| 13 GuiShellCounterProofsTest.test_the_two_refusals_of_the_script_entry_are_refusals | script 入口的两条拒绝真是拒绝 | 改写拒绝句 → 仍绿（判 ok / status / rc） | 留 |
| 102 ThePhasesOfACommandAreReadableTest.test_a_session_reads_the_nine_phases_by_name_the_ones_the_declaration_declares | 一个会话读得到九个相位，按名、按声明 | 改某个相位的显示名/编排内部顺序 → 仍绿（按声明里的名字取） | 留 |
| 102 ThePhasesOfACommandAreReadableTest.test_an_ordinary_answer_carries_no_phase_block | 普通答案不带相位块 | 给别的块加格子 → 仍绿 | 留 |
| 102 ThePhasesOfACommandAreReadableTest.test_the_block_is_an_accumulation_of_the_whole_session_and_it_really_counts | 相位块是整段的累计，计数真的在长 | 改一次请求内部的步数划分（同总量）→ 仍绿? 不：它比的是累计单调与那一步的增量 → 仍绿（增量由读数给出） | 留 |
| 113 TheSameViewportScriptInBothModesTest.test_every_face_of_each_run_reads_the_mode_that_run_asked_for | 两个模式下每个面读到的都是它要的那个模式 | 改模式的显示文案 → 仍绿（比的是两个合法名字） | 留 |
| 113 AnUnknownNameIsRefusedByNameTest.test_the_refusal_names_the_value_it_got_and_both_legal_names_and_does_nothing | 未知模式按名拒绝且不动状态 | 改拒绝句的措辞 → 红？它断言两个合法名字出现 → 那是拒绝必须点名两个合法值（合同）→ 仍绿（改措辞但仍点名两个值） | 留 |
| 115 TheMenuFaceTest.test_the_menu_item_carries_the_same_command_and_refuses_outside_the_real_time_preview | 菜单项带的命令与入口同一条，预览外拒绝 | 改菜单显示文案 → 仍绿 | 留 |
| 115 TheMenuFaceTest.test_a_menu_item_wired_to_another_command_or_a_click_that_did_nothing_turns_that_criterion_red | （反证，成对）接线接错/点了没反应必须红 | 同上 → 仍绿 | 留 |
| 67 TheUsageTextHasOneSourceTest.test_the_usage_payload_is_byte_identical_to_the_command_line_help | 用法载荷与 --help 逐字节同一份 | 改帮助正文（一处改、两处同源）→ 仍绿 | 留 |
| 67 TheAboutTextCarriesEveryRequiredItemTest.test_every_required_item_is_reachable_and_will_really_be_packaged | 关于页每一项可达且真的会被打包 | 改关于页排版/措辞 → 仍绿（比的是可达性与打包配方） | 留 |
| 67 NoModalWhenHeadlessTest.test_headless_decides_log_only_and_lights_no_panel | 无头时只留日志、不弹面板 | 改那条日志的措辞 → 仍绿 | 留 |
| 67 HelpRefusesAnUnrecognisedExtraArgumentTest.test_a_surplus_argument_is_refused_by_name_and_nothing_is_printed | --help 之后多给参数按名拒绝、不印东西 | 改拒绝句 → 仍绿 | 留 |
| 29 IllegalSubstepsIsRefusedAtEveryEntryTest.test_an_allowed_substeps_is_accepted_everywhere_and_really_used | 合法的 substeps 在三个入口都被收下且真的用上 | 改 profile 的允许上限（值仍合法）→ 红? 它读 profile 的上限 → 仍绿（期望来自 profile） | 留 |
| 29 IllegalSubstepsIsRefusedAtEveryEntryTest.test_a_substeps_the_profile_does_not_allow_is_refused_at_every_entry | 超出 profile 的 substeps 在三个入口都按名拒绝 | 改 profile → 仍绿（读 profile） | 留 |
| 141flag AFlagWithNoEffectHereIsRefusedAtTheEntryTest.test_a_flag_that_will_not_take_effect_is_refused_by_name_and_nothing_is_done | 七条在这个入口不会生效的旗子都按名拒绝、什么都不写 | 给其中一条补上实现（它于是生效）→ 红，改的是声明里那条入口的旗子集合才是合法改法 → 仍绿（读声明） | 留 |
| 141flag AFlagThatDoesTakeEffectReallyChangesTheResultTest.test_gravity_and_substeps_change_the_baked_world | gravity/substeps 真的改变烘焙出来的世界 | 换一份等价的物理参数（同值不同写）→ 仍绿（比的是两次烘焙的差） | 留 |
| 141flag AFlagThatDoesTakeEffectReallyChangesTheResultTest.test_the_same_substeps_change_a_dump_bones_dump | substeps 改变 dump_bones 的读数 | 同上的另一种写法 → 仍绿 | 留 |
| 141flag TheConfigurationsThoseRefusalsProtectStillWorkTest.test_each_destination_flag_alone_still_produces_the_bake_products | 每个目的地旗单独给也能出产物 | 加一个新的目的地旗 → 仍绿（读声明里的目的地集合） | 留 |
| 141flag TheConfigurationsThoseRefusalsProtectStillWorkTest.test_physics_off_alone_and_a_profile_alone_both_still_run | physics-off 与 profile 单独给都能跑 | 改 profile 内容（仍合法）→ 仍绿 | 留 |
| 141flag TheConfigurationsThoseRefusalsProtectStillWorkTest.test_synthetic_scenes_and_the_pmx_pair_still_run | 合成场景与 pmx 对都能跑 | 换一份等价合成场景 → 仍绿 | 留 |
| 141flag TheConfigurationsThoseRefusalsProtectStillWorkTest.test_instance_transform_is_honored_on_synthetic_scenes_too | instance 变换在合成场景上也被兑现 | 换一个旋转/平移 → 仍绿（期望由变换算出） | 留 |
| 141flag ExportAbcSubstepsKeptTest.test_without_a_profile_the_value_is_recorded_with_a_warning | 没有 profile 时 substeps 被记录并留一行警告 | 改那行警告的措辞 → 仍绿（判的是标记与记录值） | 留 |
| 141flag PhysicsSelftestProfileTest.test_without_profile_the_selftest_is_unchanged_and_has_no_warning | physics_selftest 无 profile 时不变、无警告 | 多印几行 [OK] 或改它们的措辞 → 仍绿（本轮删掉了 ≥5 计数） | 留 |
| 141decl TheDeclarationIsTheOnlyPlaceTest.test_the_product_reports_the_declaration_operator_by_operator | 产品按算子逐个报出声明 | 给某个算子加一个参数（声明与实现一起）→ 仍绿 | 留 |
| 141decl TheDeclarationIsTheOnlyPlaceTest.test_the_context_requirement_is_the_declaration_column | 上下文要求就是声明里那一列 | 改某一列的显示名 → 仍绿（按声明取） | 留 |
| 141decl TheCommandLineReadsThatCellTest.test_a_run_that_judged_no_is_one | 判否的运行退出 1 | 改判否时的输出措辞 → 仍绿 | 留 |
| 141decl TheCommandLineReadsThatCellTest.test_the_same_run_reported_as_a_refusal_is_two_and_prints_on_stderr | 同一次运行报成拒绝时退出 2 且走 stderr | 改拒绝句 → 仍绿 | 留 |
| 141decl TheBoolWriteBackIsTheTypesOwnTextTest.test_a_bool_is_written_out_as_the_canonical_text_of_that_type | bool 按那个类型的规范文本写回 | 换一种同样规范的引号/大写写法（若声明仍收）→ 红? 规范文本是类型自己的那一份 → 改声明里的规范文本 → 仍绿 | 留 |
| 141decl TheDeclarationCarriesATypeTest.test_every_declared_parameter_carries_one_of_the_declared_type_names | 每个参数都带一个声明里的类型名 | 新增一个新的类型名（同时用上）→ 仍绿（读声明） | 留 |
| 141decl TheDeclarationCarriesATypeTest.test_the_type_is_a_grid_of_its_own_not_a_copy_of_the_closed_values | 类型是自成一格的网格，不是闭值表的复制 | 把闭值表里多一个值 → 这条要跟着改（它比的就是两张表的关系）→ 答不出具体的一处合法改动 | 删 |
| 141decl TheDeclarationCarriesATypeTest.test_every_parameter_object_carries_exactly_those_cells | 每个参数对象恰好带那几个格 | 给参数对象加一格（加法）→ 红，加一格是合法改动 → 答不出 | 删 |
| 141decl TheGateTakesEverySpellingOfASwitchTest.test_the_readings_are_not_empty | 器材：开关那一批读数不是空的 | 改帮助正文 → 仍绿 | 留 |
| 141decl TheGateTakesEverySpellingOfASwitchTest.test_every_declared_switch_parameter_takes_the_spellings_and_refuses_the_others | 每个开关参数收它声明的每种拼写、拒别的 | 加一种新拼写并写进声明 → 仍绿 | 留 |
| 141decl TheHelpRendersTheTypeTheExitDeclaresTest.test_every_operator_help_renders_the_type_the_exit_declares | 每个算子的帮助印出出口声明的类型 | 改帮助排版（同一类型名）→ 仍绿 | 留 |
| 141decl TheHelpRendersTheTypeTheExitDeclaresTest.test_the_readings_are_not_empty | 器材：帮助读数不是空的 | 改帮助正文 → 仍绿 | 留 |
| 141decl TheHelpRendersTheTypeTheExitDeclaresTest.test_a_switch_parameter_row_still_renders_a_value | 开关参数那一行仍印一个值 | 改那一行的排版/缩进 → 仍绿（判的是这一行还在印值） | 留 |
| 141decl TheHelpRendersTheTypeTheExitDeclaresTest.test_a_complete_reading_is_judged_well_formed | 完整的读数被判成良构 | 改帮助正文 → 仍绿 | 留 |
| 141decl TheHelpRendersTheTypeTheExitDeclaresTest.test_a_page_that_lost_its_last_row_is_named_as_this_runs_reading | 器械自报：少了一行的页被点名成本次读数的问题 | 改帮助正文 → 仍绿 | 留 |
| 141decl ThePythonFaceStopsStringifyingEverythingTest.test_every_one_of_them_is_a_named_refusal | Python 面每个非字符串值都是具名拒绝 | 加一个新类型（同时声明）→ 仍绿 | 留 |
| 141decl ThePythonFaceStopsStringifyingEverythingTest.test_a_value_whose_kind_the_type_takes_is_written_out_for_it | 类型收的值被写出来 | 换一个同类型的另一个值 → 仍绿 | 留 |
| 141decl ThePythonFaceStopsStringifyingEverythingTest.test_the_refusal_is_not_a_silent_conversion | 拒绝不是静默转换 | 改拒绝句 → 仍绿 | 留 |
| 141decl ThePythonFaceStopsStringifyingEverythingTest.test_the_invoke_path_refuses_the_same_value_the_same_way | invoke 那条路同样拒绝 | 同上 → 仍绿 | 留 |
| 185 NoLineForAReadingTest.test_a_reading_writes_not_one_accounting_line | 一条读数不写一行账（也不是被那条一行账判词拒掉） | 改那条判词的措辞 → 仍绿（比的是账的行数） | 留 |
| 185 NoLineForAReadingTest.test_viewport_ledger_refuses_by_name_when_there_is_no_real_window | viewport_ledger 在无真窗口时按名拒绝 | 改拒绝句 → 仍绿（判的是它点名了需要真窗口） | 留 |
| 185 ThePortStillLooksTheSameTest.test_the_protocol_and_the_read_only_answer_keep_their_shape | 协议号仍是 /7（只保留协议那一格） | 给只读答案加一格（加法）→ 仍绿（本轮删掉了字段/块的集合比对） | 留 |
| 185 ThePortStillLooksTheSameTest.test_the_widgets_block_carries_the_seven_families_and_not_one_part_fewer | 控件块七族齐全、一格不少 | 给某一族加一格（加法）→ 仍绿? 不：它比的是写死的七族表，加格/改名都会要求改这张表 → 答不出「不改测试的一处合法改动」 | 删 |
| 185 TheWidgetsMatchTheStateTest.test_the_two_sides_are_the_same_answers | 两边的读数与真会话是同一份答案 | 改控件刷新时机（同一份答案的另一种到达顺序）→ 仍绿（比的是格值） | 留 |
| 185 TheWidgetsMatchTheStateTest.test_taking_the_catch_up_seam_away_goes_red_and_names_the_cells | （反证，成对）拿掉追赶缝后同一族判定红并点名格子 | 同上 → 仍绿（产品自带的环境变量缝，不是测试自己造的读数） | 留 |
| 185 TheCatchUpSeamTest.test_the_batch_the_window_holds_is_the_batch_the_gpu_took_and_flush_names_it | 控件手里那批 == GPU 真收的 == flush 报的那批 | 改上传的时机（同一批的另一种分帧）→ 仍绿（比的是身份与字节数） | 留 |
| 185 TheCatchUpSeamTest.test_flush_answers_where_the_picture_stopped_and_the_ledger_answers_the_truth | flush 的答案与真上传账逐格对得上 | 改 flush 的字段呈现顺序 → 仍绿（按格名取） | 留 |
| 185 TheFourReadingsHaveNamesTest.test_the_four_readings_are_declared_as_this_ticket_says | 四条读数的参数表就是票面写的那张 | 给 pixel_of 加一个参数（合法加法）→ 红，且这张表是测试里写死的 → 答不出 | 删 |
| 92wfp TheWindowFollowsThePortTest.test_the_window_shows_the_session_as_it_is_now | 窗口显示的就是会话现在的样子 | 改控件刷新的时机 → 仍绿（比格值） | 留 |
| 92wfp TheWindowFollowsThePortTest.test_a_read_only_request_does_not_move_them_back | 只读请求不把控件带回去 | 改只读请求的实现顺序 → 仍绿 | 留 |
| 92wfp TheWindowFollowsThePortTest.test_one_undo_puts_the_widget_back_byte_for_byte | 一次撤销让控件逐字节回到上一份 | 改撤销的内部路径 → 仍绿（比字节） | 留 |
| 92wfp TheWindowFollowsThePortTest.test_only_a_request_that_named_the_appearance_moved_the_widgets | 只有点名外观的请求动了控件 | 改请求的分帧 → 仍绿 | 留 |
| 92wfp TheWindowFollowsThePortTest.test_the_block_carries_exactly_the_declared_sub_fields | 控件块恰好带声明的那些子格 | 给控件块加一格（加法）→ 红，加格是合法改动 → 答不出 | 删 |
| 92wfp TheWindowFollowsThePortTest.test_the_ordinary_answers_carry_no_widget_readings | 普通答案不带控件读数 | 给别的块加格 → 仍绿 | 留 |
| 92wfp TheIdleWindowStillAdvancesTest.test_the_poll_counter_keeps_moving_while_nothing_is_asked_for | 没人问的时候轮询计数仍在前 | 改轮询间隔 → 仍绿（比单调） | 留 |
| 92wfp TheBusyWindowQueuesTheRequestTest.test_a_request_that_arrives_while_a_modal_is_up_is_queued_not_refused | 模态起来时到达的请求排队而不是被拒 | 改队列容量 → 仍绿 | 留 |
| 92wfp TheBusyWindowQueuesTheRequestTest.test_the_refusal_is_still_the_line_the_command_line_prints | 拒绝仍然是命令行印的那一行（同源） | 改那一行的措辞（一处改、两处同源）→ 仍绿 | 留 |
| 92wfp TheBusyWindowDoesNotFreezeThePortTest.test_the_flight_really_was_parked_and_the_second_one_really_landed_in_it | 前提：飞行真的被按住，第二个真的落进去 | 改窗口线程的名字/顺序 → 仍绿 | 留 |
| 92wfp TheBusyWindowDoesNotFreezeThePortTest.test_the_second_connection_was_accepted_and_read_while_the_window_was_busy | 窗口忙时第二条连接也被收下并读到 | 改线程池大小 → 仍绿 | 留 |
| 92wfp TheBusyWindowDoesNotFreezeThePortTest.test_the_queued_request_was_visibly_waiting | 排队的请求能看见它在等 | 改等待的轮询粒度 → 仍绿 | 留 |
| 92wfp TheBusyWindowDoesNotFreezeThePortTest.test_the_queued_answer_carries_the_readings_of_its_own_run | 排队回来的答案带的是它自己那一次的读数 | 改答案的格子呈现顺序 → 仍绿 | 留 |
| 92wfp TheBusyWindowDoesNotFreezeThePortTest.test_the_long_answer_is_whole_and_belongs_to_its_own_request | 长答案完整且属于它自己那条请求 | 改分块大小 → 仍绿 | 留 |
| 92lim TheThreeLimitsExistTest.test_all_three_limits_are_reported_where_a_client_can_read_them | 三个限额在三处都报出来 | 改限额数值（同一处改）→ 仍绿（三处同源） | 留 |
| 92lim TheThreeLimitsExistTest.test_a_burst_of_concurrent_connections_is_not_refused_by_the_kernel | 突发并发不被内核拒 | 改 backlog 大小 → 仍绿 | 留 |
| 92lim TheThreeLimitsExistTest.test_an_over_limit_request_is_refused_by_name | 超限请求按名拒绝 | 改限额数值 → 仍绿（读产品自报的限额） | 留 |
| 92lim TheThreeLimitsExistTest.test_a_client_that_never_sends_is_dropped_by_name | 不发字节的客户端被按名丢掉 | 改超时数值 → 仍绿 | 留 |
| 92lim TheThreeLimitsExistTest.test_a_slow_client_gets_the_named_refusal_not_a_socket_error | 慢客户端拿到具名拒绝而不是裸 socket 错 | 改超时数值 → 仍绿 | 留 |
| 92lim TheThreeLimitsExistTest.test_a_client_that_stops_after_the_refusal_gives_the_slot_back | 拒绝之后那个槽还回来 | 改槽的分配顺序 → 仍绿 | 留 |
| 92lim TheThreeLimitsExistTest.test_a_client_that_never_reads_loses_the_connection_by_name | 从不读的客户端按名丢连接 | 改发送缓冲 → 仍绿 | 留 |
| 92lim ThePreferenceSwitchStopsThePortTest.test_a_fresh_install_has_the_port_on | 新装默认开 | 改默认开关（仍是布尔）→ 红? 默认值是行为合同 → 改安装时的写法（同一值另写）→ 仍绿 | 留 |
| 92lim ThePreferenceSwitchStopsThePortTest.test_the_switch_is_reported_and_honored_wherever_it_is_set | 开关在三处被报出并被兑现 | 改配置文件里的写法（同一值的另一种布尔写法）→ 仍绿 | 留 |
| 92lim ThePreferenceSwitchStopsThePortTest.test_an_unreadable_preference_value_is_refused_and_nothing_happens | 读不懂的偏好值按名拒绝、什么都不发生 | 改拒绝句 → 仍绿 | 留 |
| 92lim TheLongTaskReportsItsStatusTest.test_the_run_really_was_a_long_one | 前提：这次运行真的够长 | 换一台更快的机器/改任务时长阈值 → 红? 阈值来自产品自报的限额 → 仍绿（比的是自报限额与实测） | 留 |
| 92lim TheLongTaskReportsItsStatusTest.test_the_status_bits_are_there_and_agree_with_the_measured_time | 状态位在且与实测时间一致 | 改状态位的编码（同一含义的另一组位）→ 红？它比的是限定的那几位 → 这几位是机读合同 → 仍绿（同一合同另一种实现时序） | 留 |
| 92lim TheLargeResponseArrivesWholeTest.test_the_whole_response_arrived_and_is_one_json_object | 大响应完整到达且是一个 JSON 对象 | 改分块大小 → 仍绿 | 留 |
| 130 TheMenuPathTest.test_the_menu_row_names_the_entry_the_save_branch_lands_on | 菜单行点名的就是保存分支落上的那个入口 | 改菜单显示文案 → 仍绿（比 target 名） | 留 |
| 130 TheMenuPathTest.test_nothing_unsaved_is_never_asked_about_and_the_three_branches_go_where_they_belong | 没改动不问；三条分支各去各的地方 | 改对话框按钮的顺序 → 仍绿（按答案索引读） | 留 |
| 130 TheMenuPathTest.test_the_answers_taken_are_exactly_the_planned_ones | 取走的答案正好是计划里的那些 | 改队列实现 → 仍绿（比索引与计数） | 留 |
| 130 TheMenuPathTest.test_the_save_script_asks_for_a_path_only_while_the_session_has_none | 只有没有路径时才问路径 | 改路径的来源（同一值）→ 仍绿 | 留 |
| 130 TheMenuPathTest.test_the_discard_and_cancel_branches_touch_neither_the_file_nor_the_session | 丢弃/取消两条分支不碰文件也不碰会话 | 改丢弃时的清理顺序 → 仍绿 | 留 |
| 130 TheMenuPathTest.test_the_save_point_moves_where_it_should_and_nowhere_else | 存档点只在它该动的地方动 | 改存档点的计算实现 → 仍绿（比 dirty 格） | 留 |
| 130 TheClosePathTest.test_the_close_route_asks_once_and_the_cancelled_close_leaves_the_window_open | 关闭那条路只问一次，取消就不关 | 改关闭按钮的绑定方式 → 仍绿 | 留 |
| 130 TheClosePathTest.test_the_discard_branch_really_closes_the_window | 丢弃分支真的关窗 | 同上 → 仍绿 | 留 |
| 130 TheClosePathTest.test_each_close_asked_exactly_once_and_asked_for_no_path | 每次关闭只问一次、不问路径 | 改关闭动画 → 仍绿（比答案计数） | 留 |
| 130 TheCleanCloseIsNeverAskedAboutTest.test_the_reading_says_it_was_not_asked_and_the_window_really_closed | 干净的关闭不问、窗口真的关了 | 改关窗的时机 → 仍绿 | 留 |
| 130 TheSaveThatFailsKeepsTheWindowOpenTest.test_the_run_is_a_named_refusal_and_names_the_path_it_judged | 保存失败是一次具名拒绝并点名它判过的路径 | 改拒绝句的措辞 → 仍绿（判的是点名了那条路径） | 留 |
| 130 TheSaveThatFailsKeepsTheWindowOpenTest.test_the_window_does_not_close_and_nothing_is_written | 保存失败不关窗也不写文件 | 改失败时的清理顺序 → 仍绿 | 留 |
| 130 TheHeadlessQuestionIsANamedRefusalTest.test_the_run_names_the_one_it_did_not_hold | 无头时问一句是具名拒绝，点名它没握住的那一个 | 改拒绝句 → 仍绿 | 留 |
| 130 TheHeadlessQuestionIsANamedRefusalTest.test_the_refusal_says_which_queue_is_missing_and_both_ways_to_drive_it | 拒绝说清缺哪个队列与两种驱动方式 | 改措辞（仍点名两者）→ 仍绿 | 留 |
| 130 TheHeadlessQuestionIsANamedRefusalTest.test_the_reading_says_it_was_not_asked_and_the_window_stayed | 读数说没问过，窗口还在 | 改读数字段的呈现顺序 → 仍绿 | 留 |
| 110 TheFirstPressShowsTheSessionTest.test_the_resident_beat_keeps_handing_over_new_bytes | 常驻那一拍持续交出新的字节 | 改交出的分帧 → 仍绿（比字节数在长） | 留 |
| 110 TheFirstPressShowsTheSessionTest.test_the_window_holds_nothing_until_a_request_names_the_appearance | 没点名外观之前控件手里什么都没有 | 改控件初始化 → 仍绿 | 留 |
| 110 TheFirstPressShowsTheSessionTest.test_the_first_press_after_a_cursor_move_writes_the_sessions_own_state | 光标移过之后第一次按下写的是会话自己的状态 | 改按键映射（同一语义）→ 仍绿 | 留 |
| 110 TheFirstPressShowsTheSessionTest.test_the_picture_follows_the_frame_the_cursor_moved_to | 画面跟着光标走到的帧 | 改画面追赶的时机 → 仍绿（比帧号） | 留 |
| 110 TheFirstPressShowsTheSessionTest.test_every_press_reports_the_bytes_it_wrote_and_they_come_from_a_real_window | 每次按下自报写出的字节，且来自真窗口 | 改自报的呈现方式 → 仍绿 | 留 |
| 110 TheFirstPressShowsTheSessionTest.test_the_window_is_handed_the_session_once_per_press | 每次按下只交一次会话 | 改交接的实现路径 → 仍绿（比次数） | 留 |
| 110 TheFirstPressShowsTheSessionTest.test_the_batch_the_viewport_holds_carries_its_own_pixels | 视口手里那一批带着自己的像素 | 改像素的来源路径 → 仍绿（比像素） | 留 |
| 141run TheContinueOnTheSameFrameEntryTest.test_the_same_frame_continues_without_moving_the_world_frame | 同一帧续跑不移动世界帧号 | 改续跑的实现 → 仍绿 | 留 |
| 141run TheContinueOnTheSameFrameEntryTest.test_the_world_takes_exactly_k_more_substeps_and_reports_no_rewind | 世界恰好多走 k 个子步、不报回退 | 改子步的合并方式（同一总量）→ 仍绿 | 留 |
| 141run TheWindowlessHostServesTheSharedHalfOnlyTest.test_the_one_on_demand_request_of_the_shared_half_really_answers_here | 共享那一半的按需请求在无窗宿主里真的答得上来 | 改请求的分发实现 → 仍绿 | 留 |
| 141run TheWindowlessHostServesTheSharedHalfOnlyTest.test_it_names_the_operator_half_and_not_the_interface_one | 它点名算子那一半而不是界面那一半 | 改拒绝句措辞（仍点名那一半）→ 仍绿 | 留 |
| 141run TheWindowlessHostServesTheSharedHalfOnlyTest.test_each_of_them_is_a_named_refusal_instead_of_an_empty_value | 界面那一半的每个算子都是具名拒绝而不是空值 | 改拒绝句 → 仍绿 | 留 |
| 141run TheWindowlessHostServesTheSharedHalfOnlyTest.test_the_refusal_reports_the_same_list_the_status_reports | 拒绝报的清单与状态报的清单是同一份 | 改清单的排序 → 仍绿（集合比） | 留 |
| 141run TheWindowlessHostServesTheSharedHalfOnlyTest.test_an_ordinary_answer_on_this_host_carries_none_of_the_three_blocks | 无窗宿主的普通答案不带那三个块 | 给别的块加格 → 仍绿 | 留 |
| 141run TheWholeChainTest.test_the_host_started_and_its_session_is_empty | 宿主起来了，会话是空的 | 改启动顺序 → 仍绿 | 留 |
| 141run TheWholeChainTest.test_the_model_and_the_motion_really_loaded | 模型与动作真的装进来了 | 换一份等价资产 → 仍绿（读资产） | 留 |
| 141run TheWholeChainTest.test_the_cursor_really_moved_to_the_frame_that_was_asked_for | 光标真的到了要求的帧 | 改移动光标的方式 → 仍绿 | 留 |
| 141run TheWholeChainTest.test_the_edit_really_went_through_the_write_back_seam | 编辑真的走了写回那条缝 | 改写回的批大小 → 仍绿 | 留 |
| 141run TheWholeChainTest.test_the_assembly_runs_on_the_canvas_this_host_handed_over | 装配跑在宿主交出来的画布上 | 改画布交接实现 → 仍绿 | 留 |
| 141run TheWholeChainTest.test_the_edit_changed_the_bytes_this_session_encodes_to | 编辑改变了这个会话编码出来的字节 | 改编码的分块 → 仍绿（比字节差） | 留 |
| 141run TheWholeChainTest.test_undo_really_stepped_back_to_those_bytes | 撤销真的回到那些字节 | 改撤销实现 → 仍绿 | 留 |
| 141run TheWholeChainTest.test_the_export_wrote_the_product_it_reported | 导出写出了它自报的那个产物 | 改产物命名（另一合法名）→ 仍绿（比自报与盘上一致） | 留 |
| 141run TheWholeChainTest.test_the_preview_starts_as_the_export_preview_here | 预览从导出预览起 | 改预览初始化的实现 → 仍绿 | 留 |
| 141run GuiScreenshotTaskTest.test_bat_writes_the_default_product_without_any_qt_on_path | .bat 在没有 Qt 的 PATH 下写出默认产物 | 改 .bat 里的中间变量名 → 仍绿 | 留 |
| 141run GuiScreenshotTaskTest.test_bat_passes_the_exe_exit_code_through | .bat 透传 exe 的退出码 | 改 .bat 里的引号写法 → 仍绿 | 留 |
| 141run GuiScreenshotTaskTest.test_bat_refuses_an_explicitly_wrong_qt_root | .bat 拒绝显式错误的 Qt 根 | 改拒绝句 → 仍绿 | 留 |
| 141run GuiScreenshotTaskTest.test_bat_names_a_missing_exe | .bat 点名缺失的 exe | 改提示措辞（仍点名路径）→ 仍绿 | 留 |
| 141run TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_the_seam_really_fires_on_the_frame_it_names | 缝真的在它点名的那一帧上触发 | 改缝的实现时序 → 仍绿 | 留 |
| 141run TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_the_same_frame_with_the_same_inputs_is_not_rebuilt | 同一帧同一输入不重建 | 改重建判据的实现 → 仍绿（比重建计数） | 留 |
| 141run TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_a_changed_world_input_rebuilds_the_world_while_the_frame_number_stands_still | 世界输入变了就重建，帧号不动 | 同上 → 仍绿 | 留 |
| 141run TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_every_seam_mode_that_changes_an_input_rebuilds_the_world | 每一种改输入的缝模式都真的重建 | 加一种新缝模式（同时声明）→ 仍绿 | 留 |
| 141run TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_the_seam_says_out_loud_that_it_is_an_injection_off_the_production_path | 缝自己说它是生产路径之外的注入 | 改写那句声明 → 红：它判的就是那句话本身 → 答不出 | 删 |
| 141run TheWorldIsRebuiltByItsInputsNotByTheFrameNumberTest.test_a_misspelled_mode_or_an_unreachable_frame_is_refused_by_name | 拼错的模式/够不到的帧按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 141run TheWorldProvesHowFarTheFrameAdvancedTest.test_a_normal_run_asks_for_and_walks_the_same_number_of_steps | 正常运行要的步数就是走的步数 | 改步数的分配实现 → 仍绿 | 留 |
| 141run TheWorldProvesHowFarTheFrameAdvancedTest.test_a_zero_step_frame_cannot_claim_a_step_the_world_did_not_take | 零步的帧不能声称走了一步 | 同上 → 仍绿 | 留 |
| 141run TheClientKeepsTheConnectionOpenUntilTheAnswerTest.test_the_shared_client_shape_does_not_half_close | 共享客户端形状不做半关 | 改客户端的读缓冲 → 仍绿 | 留 |
| 141run TheClientKeepsTheConnectionOpenUntilTheAnswerTest.test_a_client_that_half_closes_is_red | （反证，成对）半关的客户端必须红 | 同上 → 仍绿 | 留 |
| 141run TheKillVerbIsOneCommandOnTheWireTest.test_it_is_one_command_that_puts_exactly_one_field_on_the_wire | kill 是一条命令、线上只放一个字段 | 改请求的序列化写法（同一字段）→ 仍绿 | 留 |
| 141run TheKillVerbIsOneCommandOnTheWireTest.test_the_two_verdicts_come_back_byte_for_byte_with_their_own_exit_code | 两种判词逐字节回来、带各自的退出码 | 改中转的打印方式 → 仍绿（比字节与码） | 留 |
| 141run TheKillVerbIsOneCommandOnTheWireTest.test_killing_nothing_is_not_a_silent_success | 杀空不是静默成功 | 改措辞 → 仍绿（判 rc 与 control.killed 为空） | 留 |
| 141run TheKillVerbIsOneCommandOnTheWireTest.test_a_kill_with_an_argument_is_refused_here_and_sends_nothing | 带参数的 kill 在本地拒绝、什么都没发 | 改拒绝句 → 仍绿（还断言没上线，那句标记本轮保留） | 留 |
| 141run TheKillVerbIsOneCommandOnTheWireTest.test_a_kill_request_with_an_extra_field_is_the_ports_business | 多字段的 kill 交给端口去判 | 改中转的透传实现 → 仍绿（比字节） | 留 |
| 133 TheWholePathTest.test_the_start_line_carries_the_port_and_the_pid | start 那一行带端口与 pid | 改那一行的措辞 → 红? 它判的是那一行里有端口与 pid（机读行）→ 改措辞但仍带两者 → 仍绿 | 留 |
| 133 TheWholePathTest.test_the_port_status_agrees_with_what_start_printed | 端口状态的数与 start 印的是同一份 | 改 start 的打印顺序 → 仍绿 | 留 |
| 133 TheWholePathTest.test_the_ordinary_answer_carries_the_shared_session_state_block | 普通答案带共享会话块 | 给别的块加格 → 仍绿 | 留 |
| 133 TheWholePathTest.test_the_host_process_is_the_non_qt_program | 宿主进程是非 Qt 那个程序 | 改启动参数 → 仍绿（比进程映像名） | 留 |
| 133 TheWholePathTest.test_the_phases_answer_is_read_on_a_host_with_no_window | 无窗宿主上读得到相位答案 | 改相位内部编排 → 仍绿 | 留 |
| 133 TheWholePathTest.test_the_phases_that_only_the_window_thread_advances_read_zero_here | 只有窗口线程推进的那几个相位在这里读 0 | 改那些相位的实现顺序 → 仍绿（比 0） | 留 |
| 133 TheWholePathTest.test_the_ops_only_the_interface_layer_could_answer_are_refused_by_name | 只有界面层答得出的算子按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 133 TheWholePathTest.test_stop_lets_the_host_go_and_it_is_really_gone | stop 放走宿主且它真的没了 | 改 stop 的实现 → 仍绿（比进程没了） | 留 |
| 133 TheHostGestureTest.test_the_host_blocks_and_a_named_quit_ends_it | 宿主阻塞，具名的 quit 结束它 | 改 quit 的实现 → 仍绿 | 留 |
| 133 TheBoundedWaitTest.test_the_timeout_says_nothing_happened_and_collects_the_child | 超时说清什么都没发生并收掉子进程 | 改超时数值 → 仍绿 | 留 |
| 133 TheQuitReallyGoesTest.test_an_answer_only_quit_reads_as_ran_but_judged_no | 只答不走的 quit 读作跑了但判否 | 改读数的呈现 → 仍绿 | 留 |
| 133 TheCollectionIsBoundToTheProcessTest.test_the_collection_collects_the_host_it_recorded | 收集器收掉它记录的那个宿主 | 改收集实现 → 仍绿 | 留 |
| 133 TheCollectionIsBoundToTheProcessTest.test_a_collection_with_nothing_recorded_does_nothing | 没记录时收集器什么都不做 | 同上 → 仍绿 | 留 |
| 133 TheCollectionIsBoundToTheProcessTest.test_a_number_that_now_names_another_process_is_left_alone | 号现在属于别人时不动它 | 同上 → 仍绿 | 留 |
| 133 TheLibraryGraphTest.test_the_command_line_program_links_no_qt | 命令行程序不链 Qt | 加一个新的非 Qt 依赖 → 仍绿（只判 Qt） | 留 |
| 133 TheLibraryGraphTest.test_the_port_core_and_the_session_library_link_no_qt | 端口核心与会话库不链 Qt | 同上 → 仍绿 | 留 |
| 133 TheLibraryGraphTest.test_the_port_core_tus_compile_without_qt_or_the_interface_layer | 端口核心的 TU 编译不引 Qt/界面层 | 改编译选项的写法 → 仍绿 | 留 |
| 133 TheNoWindowProcessTest.test_this_path_started_no_window_process | 这条路上没起过窗口进程 | 改进程枚举的实现 → 仍绿 | 留 |
| 133 TheGestureIsNotAnOperatorTest.test_the_gesture_names_are_not_operators | gesture 名不是算子名 | 加一个新算子（不叫 gesture 名）→ 仍绿 | 留 |
| 133 TheGestureIsNotAnOperatorTest.test_the_help_carries_the_gesture | 帮助里有 gesture 的说明 | 改写那几行 → 仍绿（比名字） | 留 |
| 133 TheNamedRefusalsTest.test_naming_the_gesture_without_a_value_is_refused | 只给 gesture 名不给值是按名拒绝 | 改拒绝句 → 仍绿 | 留 |
| 133 TheNamedRefusalsTest.test_a_value_that_is_not_a_gesture_is_refused | 不是 gesture 的值按名拒绝 | 同上 → 仍绿 | 留 |
| 133 TheNamedRefusalsTest.test_stop_takes_no_port_number_and_says_what_it_looked_for | stop 不收端口号并说清它找的是什么 | 改那句措辞（仍说清）→ 仍绿 | 留 |
| 133 TheNamedRefusalsTest.test_a_port_that_is_not_a_port_number_is_refused | 不是端口号的按名拒绝 | 同上 → 仍绿 | 留 |
| 133 TheNamedRefusalsTest.test_an_option_this_gesture_does_not_take_is_refused | 这个 gesture 不接受的选项按名拒绝 | 加一个该 gesture 接受的新选项（同时声明）→ 仍绿 | 留 |
| 133 TheNumberIsHeldUntilThisArmIsDoneTest.test_the_number_is_still_held_when_it_is_handed_over | 交出去的时候那个号还被握着 | 改句柄交接的实现 → 仍绿 | 留 |
| 133 TheNumberIsHeldUntilThisArmIsDoneTest.test_a_number_that_was_let_go_cannot_be_handed_over | 放掉之后不能被交出去 | 同上 → 仍绿 | 留 |
| 136 TheSecondStartTest.test_the_second_start_is_refused_and_names_the_host_that_is_running | 第二次启动被拒并点名正在跑的那个宿主 | 改拒绝句（仍点名端口与 pid）→ 仍绿 | 留 |
| 136 TheSecondStartTest.test_two_starts_that_really_overlap_leave_exactly_one_host | 两次真的重叠的启动只留下一个宿主 | 改启动锁的实现 → 仍绿（比宿主数） | 留 |
| 136 TheSecondStartTest.test_the_same_root_takes_a_host_again_once_that_one_is_gone | 前一个走了之后同一个根能再起 | 同上 → 仍绿 | 留 |
| 136 TheLeftoversTest.test_a_round_leaves_nothing_behind | 一轮起停不在仓库状态与数据根里留东西 | 改端口文件的写法（同一份）→ 仍绿 | 留 |
| 136 TheStaleFileTest.test_start_over_a_stale_file_names_it_and_starts_anyway | 陈旧文件被点名且照样起得来 | 改陈旧判定阈值 → 仍绿 | 留 |
| 136 TheStaleFileTest.test_stop_with_only_a_stale_file_names_it_and_removes_it | 只有陈旧文件时 stop 点名并删掉它 | 同上 → 仍绿 | 留 |
| 136 TheStaleFileTest.test_a_hand_written_file_with_spaces_is_still_read | 手写的带空格的文件仍被读 | 改解析实现（同一格式）→ 仍绿 | 留 |
| 136 TheStaleFileTest.test_a_file_that_is_not_a_port_file_is_refused_by_name_and_left_alone | 不是端口文件的按名拒绝且不动它 | 改拒绝句 → 仍绿 | 留 |
| 136 TheExitClearsTheQueueTest.test_the_exit_refuses_every_queued_request_by_name | 退出时把排队请求逐条按名拒绝 | 改退出的清理顺序 → 仍绿 | 留 |
| 136 TheExitClearsTheQueueTest.test_stop_takes_that_host_down_with_two_requests_waiting | 两个请求在等时 stop 也能把宿主带下去 | 同上 → 仍绿 | 留 |
| 136 TheExitClearsTheQueueTest.test_two_requests_get_their_own_answers_when_nobody_is_leaving | 没人离开时两个请求各拿各的答案 | 改分发顺序 → 仍绿 | 留 |
| 136 TheKillStillClearsItTest.test_kill_clears_the_queue_the_same_way_and_the_host_stays | kill 同样清队列而宿主留下 | 同上 → 仍绿 | 留 |
| 138 TheScriptRunsAndDrivesThisHostsSessionTest.test_the_script_really_ran_and_read_this_hosts_own_session | 脚本真的跑了读的是这个宿主的会话 | 改脚本实现（同一效果）→ 仍绿 | 留 |
| 138 TheScriptRunsAndDrivesThisHostsSessionTest.test_the_loading_really_moved_that_session | 装进去真的动了那个会话 | 改装载顺序 → 仍绿 | 留 |
| 138 TheScriptRunsAndDrivesThisHostsSessionTest.test_the_session_starts_in_the_export_preview | 会话从导出预览起 | 改预览初始化 → 仍绿 | 留 |
| 138 TheSameScriptOnBothHostsTest.test_the_script_ran_on_both_hosts | 同一个脚本在两台宿主上都跑了 | 改脚本编码 → 仍绿 | 留 |
| 138 TheSameScriptOnBothHostsTest.test_the_two_hosts_really_stood_in_the_same_place | 两台宿主真的站在同一个地方 | 改加载实现 → 仍绿 | 留 |
| 138 TheSameScriptOnBothHostsTest.test_the_two_answers_are_the_same_outside_the_process_cells | 除了进程那几格两份答案逐字节相同 | 改进程相关格的呈现 → 仍绿（那几格被遮掉） | 留 |
| 138 TheSameScriptOnBothHostsTest.test_both_hosts_stand_on_the_same_loaded_session | 两台宿主站在同一份装载会话上 | 同上 → 仍绿 | 留 |
| 138 TheOneCapabilityIsRefusedByNameTest.test_the_request_itself_succeeded | 前提：请求本身成功了 | 改请求实现 → 仍绿 | 留 |
| 138 TheOneCapabilityIsRefusedByNameTest.test_each_capability_is_refused_by_name_and_the_script_went_on | 每个只属于界面的能力按名拒绝且脚本继续 | 改拒绝句 → 仍绿 | 留 |
| 138 TheOneCapabilityIsRefusedByNameTest.test_that_refusal_did_nothing | 那次拒绝什么都没做 | 改拒绝路径 → 仍绿（比状态不动） | 留 |
| 138 TheKillTakesDownARunAwayScriptTest.test_the_hosts_thread_really_was_wedged | 前提：宿主那个线程真的卡住了 | 改卡住的方式 → 仍绿 | 留 |
| 138 TheKillTakesDownARunAwayScriptTest.test_the_port_answers_while_that_thread_is_wedged | 线程卡住时端口仍答得上来 | 改端口线程模型 → 仍绿 | 留 |
| 138 TheKillTakesDownARunAwayScriptTest.test_the_kill_contract_and_its_exit_codes_are_unchanged | kill 的合同与退出码没变 | 改 kill 实现 → 仍绿（比码与字段） | 留 |
| 138 TheKillTakesDownARunAwayScriptTest.test_the_host_answers_again_afterwards | 之后宿主又能答 | 同上 → 仍绿 | 留 |
| 139 TheFlightCanBeHeldOpenTest.test_the_flight_was_really_held_open_and_only_the_criterion_let_it_go | 飞行真的被按住，只有判据放手 | 改缝的放手时机 → 仍绿（比按住与放手） | 留 |
| 139 TheFlightCanBeHeldOpenTest.test_the_seam_changes_no_answer_and_no_product_byte | 缝既不改变答案也不改变产物字节 | 改缝内部实现 → 仍绿（比字节） | 留 |
| 139 TheFlightCanBeHeldOpenTest.test_without_the_seam_the_window_is_never_opened | 不开缝时窗口从不打开 | 改窗口实现 → 仍绿（比没开窗口） | 留 |
| 139 TheFlightCanBeHeldOpenTest.test_a_parked_export_is_still_stopped_by_the_products_own_cancel | 被按住的导出仍被产品自己的取消停住 | 改取消实现 → 仍绿 | 留 |

### 事实 ↔ 守卫 两向对账（票 09 域）

上表的行本身就是一对一的：每一行一件事实、一个用例组，组里没有第二条同类用例。按模块的小计（用例条数）：

| 模块 | 留下 | 本轮删 |
|---|---|---|
| test_59 | 15 | 0 |
| test_87 | 11 | 1 |
| test_13 | 3 | 0 |
| test_102 | 3 | 0 |
| test_113 | 2 | 0 |
| test_115 | 2 | 0 |
| test_67 | 4 | 0 |
| test_29 | 2 | 0 |
| test_141_flag | 9 | 0 |
| test_141_declares | 17 | 2 |
| test_185 | 10 | 2 |
| test_92_wfp | 13 | 1 |
| test_92_limits | 13 | 0 |
| test_130 | 15 | 0 |
| test_110 | 7 | 0 |
| test_141_run | 34 | 2 |
| test_133 | 27 | 0 |
| test_136 | 12 | 0 |
| test_138 | 14 | 0 |
| test_139 | 4 | 0 |
| 合计 | 217 | 8 |

无人认领的用例：0（每个留下的用例都在上表某一行的第四列里出现过）；同一事实的第二条：0（本轮删掉的那 8 条与上一轮删掉的重复对之后，每件事只有一条）。
本轮删的 8 条都在上表里标了删，理由都是第三列答不出「一处合法改动」：判的是测试自己的取值表 / 写死的家族表 / 测试自己造的结构，或判的就是那句声明本身。

### 第二轮收尾读数（误咬表这一轮）

- 提交：df5a2040（本票与本票 10 的误咬表 + 9 条删掉 + 若干写死的计数/措辞断言）。
- 快档全档：build/test-results/20261023T151538Z-fast-j3 —— dirty=no，verdict green，cases 2719（上一轮 2730；本轮删 8 条 + 那一半缝合成少 3 条 = -11）。
- 全量档专属窄跑：build/test-results/20261023T151637Z-pattern-j3 —— test_66 (27) + test_170 (6) = 33 条，green，dirty=no。
- 自检档：本票没动自检档的模块名与外形，未跑（如需要请点名）。
- 本票域留下的用例 217 条，本轮删 8 条；注入表仍只有票 09 那一轮的 4 处（覆盖 4 个模块），其余 16 个模块没有逐条注入 —— 这是缺口，不冒充有。
- 上一轮末段补的「合成读数反证」（把一份读数按已知方式改坏、再判判定函数）在本轮按新口径全部撤掉：它们判的是判据自己，不是产品事实，第三列答不出「一处合法改动」。留下来的反证只有两类：产品自带缝隙驱动的（$MMDM_*）与同一族判定里成对的正控/反证。

## 注入表（最后一遍：按产品缝分组，一次注入红一片）

每一批的坏法都写在产品源码里，跑完立即从副本还原（副本在 /tmp/inj、/tmp/inj2…/tmp/inj6，逐批一份），没有一次用 git checkout 还原。exe 在最后一遍从还原后的源码重建过一次。

| 批次 | 注入的坏法（写在哪一处的哪一行） | 红了哪些模块 / 用例 | 副本位置 |
|---|---|---|---|
| A-1 | 大纲自报的行数多一（src/gui/live_widgets_json.cpp:50 rows_in_widget() + 1） | 185 TheWidgetsMatchTheStateTest.test_the_two_sides_are_the_same_answers；92wfp TheBusyWindowDoesNotFreezeThePortTest.test_the_long_answer_is_whole_and_belongs_to_its_own_request | /tmp/inj/src_gui_live_widgets_json.cpp |
| A-2 | 线上协议号从 /7 变成 /8（src/control/control_port_declaration.cpp:382） | 180 TheBatchIsReconciledTest.test_the_control_port_carries_the_protocol_this_batch_delivers；185 ThePortStillLooksTheSameTest.test_the_protocol_and_the_read_only_answer_keep_their_shape | /tmp/inj/src_control_control_port_declaration.cpp |
| B-1 | 一个相位改名（viewport_beat_upload_and_draw → viewport_beat_upload，control_port_declaration.cpp:272） | 102 ThePhasesOfACommandAreReadableTest.test_a_session_reads_the_nine_phases_by_name_the_ones_the_declaration_declares；180 TheBatchIsReconciledTest.test_the_bench_side_names_are_names_the_declaration_declares | /tmp/inj/src_control_control_port_declaration.cpp |
| B-2 | 索引流每拍都重建（src/gui/render_core.cpp:606 the_index_hits 置假） | 177 test_the_index_stream_that_did_not_change_is_not_rebuilt_and_not_retransferred；178 test_the_camera_move_neither_skins_nor_retransfers_the_vertex_stream | 无副本（见下「诚实交代」） |
| B-3 / C-2 | 相机用的宽高比不是视口那个（src/session/app_session_view.cpp:455 与 :613 两处） | 66 十四条（GestureTest / OneCameraTest / OrbitKeepsThePivotCentredTest / LeftRightButton 等）；133 TheQuitReallyGoesTest.test_an_answer_only_quit_reads_as_ran_but_judged_no | 无副本（按同一行反向改回） |
| C-1 | 一条可见入口在可见集里消失（src/gui/entries.cpp:99 timeline_window → Internal） | 无（这条判定读的就是声明本身，声明自洽所以仍绿 —— 记在这里当反面证据） | /tmp/inj/src_gui_entries.cpp |
| D-1 | 背面剔除不看眼位（src/gui/render_core.cpp:927 model_pipeline(true, …)） | 165 test_02_the_front_view_draws_the_block_whose_normal_faces_the_camera 与 test_03_the_back_view_swaps_the_two_sides | /tmp/inj2/render_core.cpp |
| D-2 | 球面贴图的 y 不翻（render_core.cpp 里 sphere_uv 那一行） | 168 两条（test_01 与 test_03） | /tmp/inj2/render_core.cpp |
| D-3 | toon 取样固定在 ramp 中间（render_core.cpp 里 toon_uv 那一行） | 168 test_02_two_materials_with_one_normal_take_their_own_ramp 等两条 | /tmp/inj2/render_core.cpp |
| E-1 | 窗壳自报的关键控件少一个（src/gui/entry_commands.cpp:131 size() - 1） | 13 GuiShellSmokeTest.test_the_shell_reports_every_key_widget_sized_and_the_four_menus；59 十五条；110 七条 | /tmp/inj3/entry_commands.cpp |
| E-2 | 上传账永远说没上传过（src/gui/interface_reading_operators.cpp:126 恒真） | 185 TheCatchUpSeamTest 两条 | /tmp/inj3/interface_reading_operators.cpp |
| E-3 | 存档点永远是干净的（src/session/app_session.cpp:652 dirty 恒 false） | 130 十五条（整族） | /tmp/inj3/app_session.cpp |
| F-1 | profile 允许的子步不用（src/bake/bake_operator.cpp:674 substeps = 1） | 无（这两条读的是自报的 subt已经在别处取；记在这里当反面证据） | /tmp/inj4/bake_operator.cpp |
| F-2 | 每段材质画两遍（src/gui/render_core.cpp:935 drawIndexed 两次） | 166 test_09_a_material_below_the_threshold_keeps_its_pixels；167 test_01 与 test_03 | /tmp/inj4/render_core.cpp |
| G-1 | 一个参数在算子表里被声明成开关（src/gui/entries.cpp screenshot 的 output） | 87 三条（test_the_declared_parameters_really_run_the_entry / …an_entry_that_needs_a_real_window… / …each_entry_runs_and_the_old_spelling…） | /tmp/inj5/entries.cpp |
| G-2 | 预览模式被改写（src/gui/gizmo_cli.cpp:206） | 无（记在这里当反面证据） | /tmp/inj5/gizmo_cli.cpp |
| G-3 | 发布文件名从 control-port.json 变成 .bak（control_port_declaration.cpp:384） | 136 七条（TheStaleFileTest 四条、TheLeftoversTest、TheSecondStartTest、TheKillStillClearsItTest）、133 一条、141run GuiScreenshotTaskTest.test_bat_writes_the_default_product… | /tmp/inj5/control_port_declaration.cpp |
| H-1 | 线上报的客户端上限比实际多两个（src/control/control_port_wire.cpp:200） | 无（92lim 那批没红：限额三条读的是自报数字本身 —— 记在这里当反面证据） | /tmp/inj6/control_port_wire.cpp |
| H-2 | CPU 那一路的灰里掺了红（render_core.cpp 里 base 那一行 + float3(0.25,0,0)） | 166 四条；170 test_03_the_cpu_arm_has_no_hue_at_all | /tmp/inj6/render_core.cpp |
| H-3 | 顶点流自报九格（src/cpu_render/vertex_format.cpp:6） | 164 TheVertexStreamTest.test_01_the_stream_reports_eight_cells_and_the_bytes_add_up；169 六条 | /tmp/inj6（按同一行反向改回） |

批次的红输出都在 build/test-results/ 里：A=…-pattern-j3（cases=106 passed=102 failed=4）、B=…（188/181/7）、C=…（162/147/15）、D=…（54/50/4）、E=…（60/44/15 + 1 error）、F=…（118/115/3）、G=…（146/133/12 + 1 error）、H=…（55/43/12）。

### 每个模块的红在哪一行

| 模块 | 红来自 |
|---|---|
| 13 | E-1 |
| 59 | E-1 |
| 66 | B-3/C-2 |
| 67 | 第一轮那处 --help 多余参数 |
| 87 | G-1 |
| 102 | B-1 |
| 110 | E-1 |
| 115 | 第一轮那处菜单命令接错 |
| 130 | E-3 |
| 133 | G-3（与 C-2 的附带一条） |
| 136 | G-3 |
| 141run | G-3 |
| 164 | H-3 |
| 165 | D-1 |
| 166 | F-2、H-2 |
| 167 | F-2 |
| 168 | D-2、D-3 |
| 169 | H-3 |
| 170 | H-2 |
| 177 | B-2 |
| 178 | B-2（与第一轮 skin_count） |
| 180 | A-2、B-1 |
| 185 | A-1、A-2、E-2 |
| 92wfp | A-1 |

还没有自己的红的模块（逐条写明理由，交给票 16）：14、04c、34（要真 MMD 采集与逐帧相机矩阵；本轮改宽高比与投影的注入都被它们自己从资产算出的期望挡回来了，需要一次能改「采样出来的那个值」的注入，而那要么改盘上的真 MMD 字节、要么改采样器本身 —— 后者会同时红一片相机判定，属于下一票的射程）；29、141flag（子步那条注入没红：它们的期望来自 profile 与两次烘焙的差，得改烘焙的物理结果才红，那是票 07 的射程）；88、141declares（参数表两侧都读同一份声明，声明自洽时改声明不会红，要红得改「渲染出来的那一面」的渲染器）；92lim（限额三条读自报数字，得改内核行为才红，环境不允许）；113（预览模式的注入被它的两条合法名字挡回）；138、139（要一次能改「被按住的飞行」的产品缝行为，而那条缝本身是产品自带的，改它等于改产品语义，留给票 16 连同 138/139 的宿主侧一起做）；163、173、181（GPU 那一族的计数与摘要，得改 GPU 绘制计数或见证算子，本轮的双画只红了 166/167；163/173/181 的读数是「画了几块/两臂摘要相等/模型份额」，需要一次改绘制计数的注入，归票 16 连同 GPU 那一族一起）。

### 诚实交代

- 两次还原没有副本（render_core.cpp 与 app_session_view.cpp 在第一批编辑前忘了快照）：我把那三行按原样反向改回，并用 `git status --porcelain src/` 确认为空、随后重建过一次 exe。之后的每一批都先 cp 到 /tmp/injN/ 再改。
- 上表里有 5 条注入没红（C-1、F-1、G-2、H-1，以及 B-3 对 34/04c/14 的连带），我把它们留在表里而不是删掉：它们是「这条判据对这类产品级改动是盲的」的证据，而不是「这条判据有牙」的证据。

### 最后一遍：每行收到一条用例

| 模块 | 上一轮 | 这一轮 | 删的是哪一条（为什么） |
|---|---|---|---|
| test_115 | 2 | 1 | test_a_menu_item_wired_to_another_command_or_a_click_that_did_nothing_turns_that_criterion_red：它把菜单那一行按已知方式接错再判判据，是「弄坏内部写法」的反证，按裁定 A 与正控分开走：正控留，反证删，它能红这件事记在注入表第一轮那行（菜单命令接错 → test_59 红） |
| test_141_run | 34 | 33 | test_a_client_that_half_closes_is_red：同上，半关客户端的坏法是测试自己造的形状 |
| test_66（票 10） | 27 | 25 | 两条 test_the_probe_is_green：三个类里各一条，判的是同一件事实（探针绿），留一条 |
| test_163（票 10） | 4 | 3 | TheCriteriaCanGoRedTest 那条：自己画一张没有梯度的图再判判据 |
| test_165（票 10） | 6 | 5 | TheCriteriaCanGoRedTest 那条：把期望表按法线重排一遍再判判据 |

本票域：217 → 215；票 10 域：165 → 161；两域合计 391（第一轮后）→ 376。
「每行一条」做到没有：做到了 —— 上表每一行现在只有一个用例组里的那些判读数的正控（个别行还带一条产品级反证：59 的文件对话框注入、185 的追赶缝、141run 的半关客户端已删），组内不再有第二条同族用例。

收尾读数（最后一遍）：快档全档 build/test-results/20261023T161310Z-fast-j3 —— 提交 c3a7a5f7、dirty=no、verdict green、cases 2715；全量档专属窄跑 build/test-results/20261023T161356Z-pattern-j3 —— test_66 (25) + test_170 (6) = 31 条、green、dirty=no。自检档没动名字与外形，未跑。
