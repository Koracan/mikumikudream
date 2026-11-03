# 07: 只读一格取代两格

**What to build:** 声明里只剩一格 `readonly`：为真就是这一次调用不改会话。今天那两格删除；84 条幸存算子按严格口径重新归类（51 条改会话、33 条不改），可写场景与撤销手势由「不改会话」的反面派生。

**Blocked by:** 04, 05, 06.

**Status:** resolved

- [x] 声明里没有 `writes edit data`、也没有 `a reading`；只有一个布尔，且每条算子都写了它（没有默认值）
- [x] 归类与 spec 一致：只读的那 33 条里，写文件、动窗口、翻界面语言的那些仍然是只读；改会话的那 51 条里，选择、游标、预览、物理开关、工程路径与脏标、播放状态都算改
- [x] 只读的调用拿不到可写场景；改会话的调用拿得到，并且必然留下一个撤销记录（空手势不压栈这件事不变）
- [x] 一条只读算子里企图写场景的实现编译不过或不成立（借条那一侧就够不到），不是靠运行时判词
- [x] 判据：断言「读一行不写、做一次一行」的那族退出；判「只读算子不写会话」的那条以机读出口为输入

## Comments

做了什么：

- 声明只剩一格。`OperatorDeclaration` 里 `writes_edit_data` 与 `a_reading` 两格删除；一条算子带着哪一半答案由
  两处类型不同的实现位置说：`Operator::reads`（收借条的只读视图 `ReadingContext`）与 `Operator::does`（收
  `InteractionContext`）。`readonly` 由这一处派生（`Operator::readonly()`：带 `does` 的就不是只读的），机读出口
  每一行都报它 —— 没有第二处声明、没有缺省值。两半都带的声明装不上（`registration.cpp` 的装配检查点名它）。
- 借条拆两层：`InteractionContext` 现在继承 `ReadingContext`；可写场景、可写约束图、撤销栈这三格只活在后一层。
  `SessionBorrow` / `borrow_session_for_operator` 只给 `!readonly` 的调用摆这一层（只读的调用连
  `scene_read` 以外的场景指针都不拿）。
- 撤销手势由 `!readonly` 派生：脚本入口那层手势（`embedded_python_module`）按 `!readonly` 开；窗口与控制端口两侧的
  `begin_an_edit_gesture` / `end_an_edit_gesture` 改成"开 / 收"两个动作、不再握住那一份撤销栈。空手势不压栈
  （`EditStack::end_gesture` 未动），所以多开一次无代价。这一处同时修掉一个真实的悬垂：一次调用可以把整份会话换掉
  （`open_project` / `new_project`），原来那种"握一个 `EditGesture`"的写法会在析构时对已经释放的撤销栈调
  `end_gesture`，表现是窗口那一跑的 `0xC0000005`（访问越界）/ `0xC0000374`（堆被写坏）随机崩溃。现在收的时候问的是"现在这一份会话"。
- 界面层：仍按 `!readonly` 决定一次调用之后要不要把会话刷回控件（`end_a_scope` 那一条）。

量到的数字（`./build/mmdm.exe --api-json` = 57 条；`./build/mmdm_gui.exe --api-json` = 87 条）：

- 前：`writes_edit_data` 真 6 条，`a_reading` 真 12 条，两格都假 39 条。
- 后：`readonly` 真 16 / 假 41（57 条那一份）；窗口那一跑 87 条，真 32 / 假 55。每一条都有这一格，两栏已消失。
- 与票面/spec 的「84 条、51 改、33 不改、45 条重新归类」的差异：01–04 退场之后这一版只剩 57 条，同一套口径量到
  16 / 41，不是 33 / 51。按 `a_reading` 那一眼数，"重新归类"的正好是 45 条（6 条写编辑数据的 + 39 条两格都假的），
  12 条旧的读数全部仍是只读；新多出来的 4 条只读是旧两格说不出来的那 4 条（写文件、会话不动）：`dump_bones` /
  `export_baked_vmd` / `export_camera` / `generate_fixtures`。数字按代码重新推，没有为对上票面改产品。

归类表（57 条，逐条一句依据）：

| 算子 | readonly | 依据（一句话） |
|---|---|---|
| add_model | false | 往场景里追加一份模型：编辑数据与撤销栈都动 |
| appearance | true | 读装配出来的那一批字节：缓存之外不落一格 |
| build_controllers | false | 生成控制器并写进时间线的轨道（一条撤销记录） |
| build_ik_graph | false | 派生并装上约束图：会话持有的那份图变了 |
| cancel_export | false | 让这一跑正在进行的导出在下一个帧边界停下（导出状态在会话上） |
| collapse_controllers | false | 把控制器折成纯 FK 的键：编辑数据与撤销栈 |
| content_digest | true | 算内容摘要：缓存之外不改 |
| controller_value | true | 读一个控制器键的值 |
| delete_key | false | 擦掉一个键：编辑数据与撤销栈 |
| delete_model | false | 从场景里拿走一份模型：编辑数据与撤销栈 |
| digest | true | 读编辑数据的内容摘要 |
| discard_candidate_pose | false | 丢掉会话握着的候选姿态（那一帧回到键给的姿态） |
| dump_bones | true | 把骨读数写成一个文件：写文件，会话一格不动 |
| edit_morph | false | 写形态权重：编辑数据与撤销栈 |
| edit_pose | false | 写一个骨姿态分量：编辑数据与撤销栈 |
| evidence | true | 读这一版产品的六格证据 |
| export_baked_vmd | true | 烘焙并把一份 VMD 写成文件：写文件，会话不变 |
| export_camera | true | 把相机轨写成文件：写文件，会话不变 |
| generate_fixtures | true | 生成 fixtures 目录：写文件，而且没有会话这一半 |
| ik_graph | true | 读约束图 |
| ik_takeover | false | 给控制器打上这一帧的键：编辑数据与撤销栈 |
| keypose | false | 打一帧的姿态键：编辑数据与撤销栈 |
| model_usage | true | 读求值器自己那本用量账 |
| motion_delete_key | false | 删一个骨键：编辑数据与撤销栈 |
| motion_restore_morph_record | false | 把一条形态键记录放回去：编辑数据与撤销栈 |
| motion_restore_record | false | 把一条骨键记录放回去：编辑数据与撤销栈 |
| motion_set_key | false | 写一个骨键：编辑数据与撤销栈 |
| motion_set_morph_key | false | 写一个形态键：编辑数据与撤销栈 |
| move_camera | false | 动会话持有的编辑相机那一格（不写编辑数据、不进撤销栈） |
| move_model | false | 挪场景里模型的次序：编辑数据与撤销栈 |
| new_project | false | 换成一份空工程：会话、撤销栈、选择全清 |
| open_camera | false | 把一份相机轨装进场景：编辑数据 |
| open_motion | false | 把一份动作装到模型上：编辑数据 |
| open_project | false | 换掉整份会话：编辑数据、工程路径与脏标 |
| phases | true | 读相位表（测量处那一本，不在会话上） |
| pick | false | 投一条射线并选中骨：选择 |
| redo | false | 走撤销栈 |
| render_display | false | 改会话持有的显示开关与骨骼叠加层那两格（不写编辑数据、不进撤销栈） |
| render_frame | true | 把一帧画成一个 PNG：写文件，会话不变 |
| reset_physics | false | 重置物理世界 |
| row_model | true | 读行模型：缓存之外不改 |
| save_project | false | 写工程文件并更新工程路径与脏标 |
| select_bone | false | 改选择 |
| select_key | false | 改键选择与游标 |
| select_model | false | 改当前模型 |
| select_row | false | 改选择与游标 |
| set_controller_value | false | 写控制器值：编辑数据与撤销栈 |
| set_frame | false | 挪游标 |
| set_key_curve | false | 改一个键的插值曲线：编辑数据与撤销栈 |
| set_preview | false | 换预览 |
| set_render_device | false | 换渲染设备 |
| state | true | 读会话状态 |
| step_frame | false | 挪游标 |
| toggle_panel | false | 改会话持有的面板可见性那几格（不写编辑数据、不进撤销栈） |
| toggle_physics | false | 动物理开关 |
| undo | false | 走撤销栈 |
| version | true | 报版本：没有会话这一半 |

窗口那一跑另外那 30 条（同一口径，表不重复列）：只读 16 条 —— `window` / `screenshot` / `set_language` /
`structure_display` / `structure_key` / `time_display` / `divider` / `window_focus` / `pixel_of` /
`viewport_ledger` / `widgets` / `flush` / `time_view` / `structure_view` / `capability_table` / `keymap`；
其余 14 条改会话（`view_mouse` / `gizmo_mouse` / `viewport_key` / `structure_row` / `time_cell` / `time_key` /
`time_frame` / `properties_field` / `trigger_action` / `console` / `window_key` / `play` / `play_pause` /
`close_window`）。

结构保证（不是运行期判词）：

- 类型：只有只读那一半拿得到 `ReadingContext`，它上面根本没有可写场景、可写约束图与撤销栈这三格；`reads` 这一格的
  函数类型是 `std::function<OperatorResult(const Params &, ReadingContext &)>`，所以把一段收 `InteractionContext &` 的
  实现赋进去编译不过。
- 借条：可写的那一层由 `SessionBorrow` 按 `!readonly` 摆（`session_borrow.cpp`），只读的调用连这一层都不摆。
- 撤销记录：手势只在 `!readonly` 的调用外面开（脚本入口一处、窗口与控制端口两处），而写进编辑数据的实现都通过
  `ctx.journal`（只在手势里成立）记录；空手势不压栈。
- 编译期反证（原始输出，改 `src/session/row_model_operator.cpp` 一条只读算子，build 之后还原）：
  ```
  ..\src\session\row_model_operator.cpp(15,9): error: no member named 'scene' in 'mmdm::ReadingContext'
  1 error generated.
  ```
  把一段收 `InteractionContext &` 的实现放进只读那一格，同样是编译错误：
  ```
  ..\src\session\row_model_operator.cpp(52,14): error: no viable overloaded '='
  1 error generated.
  ```

判据的处置（判已删格子的整份删，判 `readonly` 的改写）：

- 删掉那一颗断言（判的是已删的 `writes_edit_data`，主题"看法不是编辑数据"不再有格子）：`tests/test_146_the_window_paths_are_whitelisted.py`、
  `tests/test_150_the_view_state_names_are_operators.py`、`tests/test_154_the_display_switches_are_operators.py`。
- 改写（判的是留下来的那一格或读数形状）：`tests/test_184_the_window_takes_input_and_acts.py`（八条窗口动作 → `readonly=false`）、
  `tests/test_185_the_window_readings_and_the_catch_up_seam.py`（四条窗口读数 → `readonly=true`）、
  `tests/test_211_the_structure_columns_can_be_dragged.py`、`tests/test_212_the_divider_between_the_viewport_and_the_time_view.py`
  （栏宽与分隔是窗口自己的格 → `readonly=true`，反证臂把那一格翻成 false 仍必须红）、
  `tests/test_378_the_registry_ignores_the_reading_arm.py`（比较的格子换成 `readonly`）、
  `tests/test_382_the_phase_table_is_a_reading_operator.py`、
  `tests/test_182_the_internal_operator_list_ships.py`（夹具与"缺这一格要点名"的反证臂改用 `readonly`）。
- 器械那一行跟着换（`writes_edit_data` → `readonly`，格数不变）：`tests/test_142_operators_install.cpp` 与
  `tests/instrument_self_report.py`；判据自己造的两条算子跟新的构造签名：`tests/test_122_operator_answer_carries_data.cpp`、
  `tests/test_380_the_python_side_grows_three_cells.cpp`。
- 随包文本的渲染器读的正是被删的两栏，不改就渲染不出来（一行取代两行，schema 号与散文正文仍归 13）：
  `tools/api_doc.py`、`tools/api_doc_internal_prose.md`、`tools/portable_common.py` 的描述。
- 没有一条判据为了判 `readonly` 而新读 `src/` 下的文本；输入仍是 `--api-json`。

验收跑的命令与读数：

- `mise run build`：`[OK] build/mmdm.exe`。
- `./build/mmdm.exe --api-json`：57 条，每条都有 `readonly`，`writes_edit_data` / `a_reading` 两键一条都没有。
- `./build/mmdm_gui.exe --api-json`（Qt 在 PATH、offscreen）：87 条，每条都有 `readonly`，两键一条都没有。
- `mise run test --tier fast -j 4`（HEAD 745f5087，dirty=no）：
  `[RESULT] passed 1093, failed 0, errored 0, skipped 6, unknown 0`；
  `counts: cases=1099 passed=1093 failed=0 errored=0 skipped=6 unknown=0 => green`。
