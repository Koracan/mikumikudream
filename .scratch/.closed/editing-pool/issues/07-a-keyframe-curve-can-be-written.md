# 07: 插值曲线的写入纵切

**What to build:** 一条通道一条曲线，能从算子写进去、能撤销、能存进工程、能导出；一个键一旦被改过，它带的那份 VMD 原块就不再留着——没碰过的键逐字节往返，碰过的键就是它自己的曲线。

**Blocked by:** 无

**Status:** resolved

- [x] 写下一条曲线之后，中间帧的采样值变了（读数），答案回报通道名与四条数
- [x] 这条键的 VMD 原块消失，导出的那 64 字节等于曲线的规范编码
- [x] 同一份文件里没碰过的键逐字节不变：除点名字节外整份文件相同
- [x] 撤销回到写之前，原块也回来（按记录原样恢复，不是重算）
- [x] 写下与原曲线逐格相同的四条数时整条拒绝并点名：不写、不涨撤销
- [x] 存盘再开：曲线四格与"改过没有"都在，往返逐字节相同
- [x] 播放中整条拒绝
- [x] 反证：把"清原块"那一句去掉，导出字节那条必红

## 今天的样子

曲线读进来、算进去、也写回去，但没有任何入口能改它；原块只在"读进来的块与规范编码不一致"时存在，而写出时原块优先——所以"能改曲线"与"逐字节往返"是同一件事的两个来源。

## 判不了什么

- 可拖的曲线控件不在本票；相机键的六条曲线不在这一批；形态键本来没有插值。
- "改过没有"对"从来没有原块的键"没有第二个来源，也不另立一个标志位：读进来时块就等于规范编码的键（本批的现场是 `content-rich.vmd` 里 `センター` 帧 0 那一类）一开始就不带原块，于是它被改过之后与改之前读法是同一个（都"没有原块"）。本模块把这件事当成一条判据判了（写下去之后盘上的四格变了、原块仍然没有、答案说 raw_block=0->0），但它答不了"这条键改过没有"——那个问题只对"带过原块"的键有答案。

## Comments

### 做了什么

- 新缝 `src/eval/motion_curve_edit.cpp`：`apply_bone_key_curve(ctx, BoneKeyCurveEdit)`，声明在 `src/eval/motion_edit.h`（`BoneCurveChannel` 四条通道、`kBoneCurveChannelNames` 那一份闭集、`BoneKeyCurveEdit`）。它拒绝四种情况并各自点名：没有场景 / 模型下标越界 / 这个名字不是模型的骨 / 负帧；再拒两种：这一帧没有这条骨自己的键（"曲线住在键上，这个写入者从不新建键"）、同一帧有两条以上记录（歧义）。四条数与这条键原来那一条逐格相同 → 整条拒绝并点名（不写、不涨撤销）。写下去：改写那条通道的曲线，然后 `key.raw_interpolation.clear()`——原块一没，导出就退回规范编码，"这条键被改过没有"于是只有这一个来源。撤销项是一整条 `BoneKeyframe`（before/after 都在里面，原块也在里面），走的是既有的 `EditDeltaKind::BoneKey` 与 `motion_restore_record`：撤销是 `slot = restore.record`，按记录原样放回，不重算。
- 会话侧写入路径 `AppSession::set_key_curve(bone, frame, channel, curve)`（`src/session/app_session_keys.cpp`）：与 `set_controller_value` 同一个形状——`scene_for_write_back()` + `ctx.journal = &undo_stack()` + 一条 `EditGesture`（一次手势一个事务）+ `refresh_after_edit` + `reevaluate_at_the_live_frame`。播放那一道闸读的是 `beat_runs_`，与回车（`keypose`）那条手势读同一格、同一句话（"the resident playback beat is RUNNING … NOTHING was written and the undo stack did not move"）。
- 算子面：会话声明表新增一行 `set_key_curve(bone, frame, channel, curve)`（`src/session/session_decls.cpp`、`src/session/session_rows.cpp`、`src/session/session_rows.h`、`src/session/session_action_door_internal.h`），参数表把它自己那份闭集（`kBoneCurveChannelNames`）与范围（0..255 的四个整数）写在声明里，拒绝路径照既有那一份 `before_touching_the_session` + 解析。算子名 = `set_key_curve`；答案有两半：答案那一句里 `channel=<通道名> curve=(x1,y1,x2,y2) bone='…' frame=N raw_block=<写之前>->0 …`，机读那半是既有的会话状态（`undo_depth` / `undo_cursor` 就在里面，所以"不涨撤销"读的就是这一次调用的答案）。
- 编辑面：本批只给数值与"这条键改过没有"这一句（答案里 `raw_block=?` 与"the key no longer carries its own VMD block"）；没有可拖的控件，相机键与形态键一概不碰。

### 判据在哪

新模块 `tests/test_276_a_curve_can_be_written.py`（27 例，全绿；其中 1 例起一个 offscreen 窗口）。无窗口那一半走 `tests/windowless_host_support.py` 的宿主（不链 Qt），读的都是产品自报的格子与产品写下的字节：`state` 的 undo_depth/undo_cursor、`digest(scope=edit_data)`、`evidence` 的 product_bytes/product_sha256、`export_baked_vmd` 答案里那一行 `materialised <bytes> bytes sha256=<sha>`、`dump_bones` 的产物（世界矩阵）、以及 `save_project` 盘上那份工程。样机是 `assets/fixtures/content-rich.pmx` + `content-rich.vmd`（13373 字节，16 条骨轨、106 个键带原块）；期望值来自资产自己的字节与 VMD 那 64 字节插值块的格式（通道顺序 = 平移 x / y / z / 旋转，每通道读 [0],[4],[8],[12]），不来自被测实现。

1. 第一格 → `TheSampleMovesTest`：写 `センター` 帧 480 的 `translation_y`（这个键是 0..480 这一段的右端键，VMD 的插值属于区间的右端键），帧 240 上这根骨的世界 y 从 `0.992198` 变到曲线的值，而帧 480（键自己）一格不动（正控：改的是插值，不是键上的数）；答案里 `translation_y` 与 `20` `90` `107` `110` 都在；同一次写入让编辑数据摘要（`digest(scope=edit_data)`）变了，撤销栈恰好 +1。
2. 第二格 → `TheRawBlockGoesAwayTest.test_the_edited_key_exported_as_the_canonical_encoding_of_its_curve`：导出的字节数仍是 13373，sha256 等于"源文件只把那一条记录的 64 字节换成这条曲线的规范编码"的 sha256（`a669e29c…` → 期望值由测试按格式算），`evidence` 那一格与导出行说的是同一批字节。
3. 第三格 → 同一个类的 `test_every_other_key_keeps_its_own_bytes`（盘上工程里 106 份原块，少掉的只有 `(センター, 480)`，其余每一份逐字节等于写之前那一份）与 `test_the_neighbouring_keys_of_the_same_track_are_untouched`（同轨 482 / 484 两个键整条记录不变）；"整份文件只有那 64 字节变了"由第二格那条 sha256 判（换掉别的任何一个字节都会换掉它）。
4. 第四格 → `TheUndoBringsTheBlockBackTest`：撤销之后导出又等于源文件那 13373 字节的 sha256；盘上工程里那条键的原块逐字节等于源文件里那份非规范块（重算会得到 `canonical_block(...)` 那一份，判词把两份都印出来），撤销栈游标回到写之前。
5. 第五格 → `TheSameNumbersAreRefusedTest`：从盘上工程读出这条键当前的 `iy`，原样写回去 → 被拒绝、点名通道与四条数、撤销栈/游标/导出字节/盘上工程一个都没动；正控是同一处换四条数就被接受（撤销栈 +1）。
6. 第六格 → `TheProjectRoundTripTest`：没碰过的工程存盘→开→存，整份文件 sha256 相同；改过的工程同样逐字节相同，重开之后四格还是写下的那四格、原块仍然没有；被改过而丢掉原块的只有那一条。
7. 第七格 → `ThePlaybackRefusesTheGestureTest`（一扇 offscreen 窗口）：`play_pause` 让驻留节拍跑起来，先在视口上按回车（这是产品里"节拍在跑"交给会话的唯一一处），回车被具名拒绝（RUNNING），紧接着 `set_key_curve` 同样被具名拒绝、撤销栈与游标一格不动；`play_pause` 停下、再按一次回车之后同一条 `set_key_curve` 立刻被接受并恰好落一条撤销项。
8. 第八格（反证）：见下面"先红后绿"里的产品级那一段；判据自己那一条是 `TheCriterionCanGoRedTest`（把期望字节换成另一条曲线的规范编码，那条 sha256 断言必红）。

### 先红后绿

先红（`set_key_curve` 还不存在的时候，同一份模块原样跑）：

```
mise run test --no-build --pattern "test_276*" -j 4
[INFO] tier=pattern jobs=1 (asked for 4, there are only 1 blocks to hand out, in 1 modules) pattern=test_276*.py elapsed=16.9s perf=0
[RESULT] passed 3, failed 2, errored 19, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_276_a_curve_can_be_written.ThePlaybackRefusesTheGestureTest.test_the_curve_write_while_the_beat_runs_is_refused_by_name: AssertionError: 'RUNNING' not found in 'UnknownOperatorError: [FAIL] unknown operator: set_key_curve' : 拒绝没有点名节拍在跑：'UnknownOperatorError: [FAIL] unknown operator: set_key_curve'
[ERROR] test_276_a_curve_can_be_written.TheRawBlockGoesAwayTest.test_the_neighbouring_keys_of_the_same_track_are_untouched: AssertionError: the translation_y curve of 'センター' at frame 480 was refused (exit_code=2): unknown operator: set_key_curve
[ERROR] test_276_a_curve_can_be_written.TheRawBlockGoesAwayTest.test_the_edited_key_exported_as_the_canonical_encoding_of_its_curve: AssertionError: the translation_y curve of 'センター' at frame 480 was refused (exit_code=2): unknown operator: set_key_curve
counts: cases=24 passed=3 failed=2 errored=19 skipped=0 unknown=0 => not green
```

产品级反证（只把 `key.raw_interpolation.clear()` 那一句注释掉，其他一个字不改，重新构建）：

```
mise run test --no-build --pattern "test_276*" -j 4
[RESULT] passed 20, failed 6, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_276_a_curve_can_be_written.TheRawBlockGoesAwayTest.test_the_edited_key_exported_as_the_canonical_encoding_of_its_curve: AssertionError: 'a669e29c70f729fefeda8be75bdfc5481e27bba1e8d8128980d10280c8d3d9a0' == 'a669e29c70f729fefeda8be75bdfc5481e27bba1e8d8128980d10280c8d3d9a0' : 改过一条曲线，导出的还是源文件那 13373 字节
[FAIL] test_276_a_curve_can_be_written.TheRawBlockGoesAwayTest.test_every_other_key_keeps_its_own_bytes: + [('センター', 480)] : 改一条曲线丢掉的原块是 []，而只有 ('センター', 480) 那一条被改过
[FAIL] test_276_a_curve_can_be_written.TheSampleMovesTest.test_the_project_holds_the_four_numbers_and_no_raw_block_there: AssertionError: b'2833\x00\x00<AFKpfwmdgjm3>I<...' is not None : 这条键带过原块，写完却还带着：'283300003c41464b7066776d64676a6d333e49...'
[FAIL] test_276_a_curve_can_be_written.TheUndoBringsTheBlockBackTest.test_the_export_is_the_source_bytes_again: AssertionError: 'a669e29c70f729fefeda8be75bdfc5481e27bba1e8d8128980d10280c8d3d9a0' == 'a669e29c70f729fefeda8be75bdfc5481e27bba1e8d8128980d10280c8d3d9a0' : 这一臂在撤销之前导出已经是源字节，撤销那一步判不到东西
[FAIL] test_276_a_curve_can_be_written.TheProjectRoundTripTest.test_the_four_numbers_and_the_edited_fact_survive_the_round_trip: AssertionError: … : 改过的键在盘上还带着原块：'28330000…'
[FAIL] test_276_a_curve_can_be_written.TheProjectRoundTripTest.test_the_untouched_key_still_carries_its_own_block_in_the_edited_project: + [('センター', 480)] : 被改过而丢掉原块的是 []，只有 ('センター', 480) 那一条被写过
counts: cases=26 passed=20 failed=6 errored 0 skipped 0 unknown 0 => not green
```

还原那一句之后（提交 `b29a31d9`，`dirty=no`，同一份产物），新模块与既有那批一次跑：

```
mise run test --no-build --pattern "test_276*|test_17_undo|test_20_project_file|test_03_motion|test_04c_camera|test_32_motion_edit|test_33_write_back|test_35_inserted_curve_rule|test_37_refuse_ik_solved_keys|test_63_export_baked_vmd|test_83_operator_declarations|test_122_operator_answer_carries_data|test_123_session_state_shape|test_145_one_row_is_a_declaration_and_its_implementation|test_148_the_session_actions_are_the_library_private|test_201_the_candidate_waits_for_the_return|test_257_the_morph_weight_becomes_something_you_can_write|test_264_the_morph_rows_can_be_selected_and_their_keys_deleted|test_269_a_key_can_extend_the_span|test_io_vmd_curve_semantics" -j 4
[INFO] tier=pattern jobs=4 pattern=test_276*.py|test_17_undo.py|…|test_io_vmd_curve_semantics.py elapsed=46.0s perf=0
[RESULT] passed 153, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T121516Z-pattern-j4 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p07@b29a31d9 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p07\build\mmdm.exe (dirty=no, branch=p07-curve-write, exe-sha256=70b321daaaca8c8ef2d58bf6c0c450a5f7495b6cea947f708bc5da5c4f542c45, cpus=14, stale=no)
counts: cases=153 passed=153 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

单独跑新模块（同一个提交）：

```
mise run test --no-build --pattern "test_276*" -j 4
[RESULT] passed 27, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T121601Z-pattern-j4 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p07@b29a31d9 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p07\build\mmdm.exe (dirty=no, branch=p07-curve-write, exe-sha256=70b321daaaca8c8ef2d58bf6c0c450a5f7495b6cea947f708bc5da5c4f542c45, cpus=14, stale=no)
counts: cases=27 passed=27 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

声明面、格式与端口那几条也跑了（新增一行会话声明会动 `test_32_invoke_identity.cpp` 那几张名单的边，`test_159` 判的是已提交那份源码树的格式）：

```
mise run test --no-build --pattern "test_159_the_source_tree_is_formatted|test_124_session_actions_are_operators|test_92_what_the_port_runs|test_141_the_command_line_declares_its_answers" -j 4
[RESULT] passed 39, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T121624Z-pattern-j4 pattern D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p07@b29a31d9 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\p07\build\mmdm.exe (dirty=no, branch=p07-curve-write, exe-sha256=70b321daaaca8c8ef2d58bf6c0c450a5f7495b6cea947f708bc5da5c4f542c45, cpus=14, stale=no)
counts: cases=39 passed=39 failed=0 errored=0 skipped=0 unknown=0 => green
```

整档快档没有跑：那是收尾那一步（调度者做）。

### 判不了什么

- 相机键的六条曲线、形态键、可拖的曲线控件：不在这一批（见上面"判不了什么"那两条）。
- "从来没有原块的键改过没有"：见上面那第二条；本模块只判"它写下去之后四格变了、原块仍然没有、答案说 raw_block=0->0"。
- 播放那一格的时效：产品里"驻留节拍在不在跑"只活在时间视图那一格，交给会话的唯一一处是回车（骨与形态两条手势也是在那一处判的）。所以第七格先在视口上按一次回车把这件事交过去，再问曲线那一笔；`play_pause` 之后直接问曲线（不经过回车）时 `beat_runs_` 还是上一次的旧值——这是既有的交接方式，本票没有另立第二个来源（另一个来源要改 `src/gui/shell.cpp`，那不是本票的地盘）。
- 时长：本模块不取钟、不判快慢。
- 导出字节判的是产品自报的 `materialised <bytes> bytes sha256=<sha>`（`export_baked_vmd` 的那一行，它报的就是这一份动作编出来的那批字节；烘焙出来的磁盘产物是重采样的 27k 字节，不是这份动作本身）。字节相等由这个 sha256 与测试自己按格式算出来的期望字节比较得出，不是"两处读数互相比"。

### 越界与跨票

- `src/eval/motion_edit.cpp` 已经 1499 行（上限 1500），所以新缝落在自己的翻译单元 `src/eval/motion_curve_edit.cpp`（`src/eval/CMakeLists.txt` 是 GLOB，不用改），声明仍写在 `src/eval/motion_edit.h`。概念上是"曲线这一笔"自己的拒绝面（四条数相同是整条拒绝，与骨键那种"unchanged 仍算 ran"不同），不是拆文件凑行数。
- `tests/window_ledger.py` 的 `WINDOW_COLD_START_BUDGETS` 与 `WINDOW_HOST_REASONS` 各加一条（本模块 1 次窗口启动，只有播放那一臂需要窗口）。
- 属性面板那四格 / 曲线输入框由 09 那一族接：它们要调的正是 `set_key_curve` 这一行，不要再造第二个写入点，也不要另立"改过没有"的第二来源（答案里 `raw_block=?` 与那条键的原块本来就是一回事）。
- 手柄与标记那一族（11）不碰；工程文件里 `raw_interpolation` 那个字段本来就被写、被读（`src/session/project_file_json.cpp` 一个字没改）。
- 相机键的曲线写入不在本票，`BoneKeyCurveEdit` 只管骨骼键。
