# 04: 剩下的会话侧注入与三个恒定的读数格

**Status:** claimed

合入 02 之后主检出是**红的**：`test_337_the_overlay_is_a_template_and_an_instance::test_a_camera_move_expands_at_most_three_records_per_bone` 读到 `expanded 0 vertices for 4 bone(s)` —— 因为 `bone_overlay_expanded_vertices` 这一格在删掉 `$MMDM_OVERLAY_EXPAND_EVERY_DRAW` 之后**恒为 0**，而那条判据还在读它。这一票先把主检出修绿，再把会话侧剩下的注入删干净。

## 一、先修红（最高优先）

三个"删掉注入之后恒定的读数格"必须连生产者与消费者一起消失，不许留一个永远报同一个值的格子：

1. `bone_overlay_expanded_vertices`（`BoneOverlayReading::expanded_vertices` 一路：`src/gpu_render/bone_overlay_layer.*` → `src/gpu_render/offscreen_frame.cpp` → 账本/答案行 → 判据）。`test_337` 读它的那条臂（"a camera move expands at most three records per bone"）整条删掉，并写清它原来拦什么、为什么现在没有可读的东西拦它。
2. `edit_bypassed` / 答案里的 `bypassed` 键（`src/session/edit_seam.*` → `src/gui/session_executor.cpp` → `src/session/app_session_edit.cpp`）：现在恒 `false`。把这一格连声明、连消费者一起删；判据里读它的臂一并删或改判"绕过的写仍被点名"这一件还在的事（若那件事已无产品面，就整条删）。
3. `let_this_call_lose_its_line` 现在是空方法，只剩 `src/gui/session_executor.cpp:675` 一个调用者：把方法与调用一起删。
4. `test_337` 里 `the_run(injected=...)` 那第二跑已经与第一跑逐字相同（白跑）：拆掉那个参数与它的调用。

## 二、再把会话侧剩下的注入删掉

这些是 02 没做完的（`grep -rn 'TEST INJECTION' src/session` 还剩 20 处）：

- `gizmo.cpp`、`gizmo_session_controllers.cpp`、`gizmo_session_ops.cpp`：`$MMDM_GIZMO_DRAW_ALL_HANDLES`、`$MMDM_GIZMO_HIT_NEAREST`、`$MMDM_GIZMO_FLIP_AXIS`、`$MMDM_GIZMO_IGNORE_CONSTRAINT`——连着 `GizmoHandleHit.injected/violation` 与 `injected_seams` 那一路一起走。
- `timeline.cpp/.h`、`timeline_edit.cpp`、`timeline_frame_cache.cpp`、`timeline_world.cpp`：`$MMDM_TIMELINE_CACHE_CORRUPT`、`$MMDM_TIMELINE_WRITE_EDIT`、`$MMDM_TIMELINE_SHRINK_LAST_FRAME`、`$MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD`、`$MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE`、`$MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT`、`$MMDM_MODEL_IDENTITY_FROM_POSITION`、`$MMDM_PROJECT_PAD_AN_EMPTY_SCENE`、`$MMDM_CACHE_COUNTS_FROM_THE_BATCH`、`$MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY`；`$MMDM_TIMELINE_INJECT_WORLD_INPUT` / `_FRAME` 与 `$MMDM_TIMELINE_TIME_BASE` 要先判（大概率分别是"造一个世界输入"与"配置时间基准"，留下并写理由）。
- `viewport_scene.cpp`：`$MMDM_VIEWPORT_CORRUPT_VERTEX`、`$MMDM_VIEWPORT_POSE_IDENTITY`、`$MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH`、`$MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH`。
- `app_session_load.cpp` 的 `$MMDM_EXPORT_HOLD`：判它是不是"让导出慢下来以便走到取消/进度那一步"的外部模拟；若是，留下并写理由；票面要求它变成产品面的，写清没做与为什么。

规矩同前：反证只能从外面伪造；伪造不出来的，**整条判据连正控一起删**并写清原来拦什么、现在由结构保证什么。

## 三、验收

`mise run build` 绿；`test_337*`、`test_16*`、`test_33*`、`test_256*`、`test_257*`、`test_264*`、`test_295*`、`test_311*`、`test_62_*`、`test_090*`、`test_319*`、`test_361*`、`test_363*`、`test_364*` 全绿；`grep -rn 'TEST INJECTION' src/session` **零命中**（你判"留"的那几条若仍打印它，Report 点名并说明为什么不删）；`mise run lint` 绿。

判据号若确实要新增，用 **374、375、376**。

## 边界

- 你可以动 `src/session/**`、以及上面那三个恒定格在 `src/gui/session_executor.cpp`、`src/gpu_render/*` 里的消费者行；**不要动 `src/physics/**`（另一条道在跑）、不要动 `src/gui` 里那几条注入（下一张票管）。**
- 不要动 `tests/test_110*`。
- 分多次提交：先"修红 + 删三个恒定格"，再"删注入"，再"判据"，最后 Report。

## Report

状态：完成。主检出那条红修绿了；会话侧剩下的注入删到只剩三条"留"的（下面点名，它们各自的警告行里今天仍然写着 TEST INJECTION）。

提交（分支 `hook-session2`）：

- `f57efaa4` 修红 + 三个恒定格（同一个提交里带上了 gizmo 那四条注入：它们与恒定格共用 gizmo_run / gizmo_session_ops 两个文件，拆不开）
- `f48cecd5` 会话侧其余注入（timeline / asset key / edit digest / viewport）
- `0b267714` 判据里指着它们变红的臂
- `ce1219df` 把一次块删除顺手吃掉的两段模块级赋值放回去（test_111 的 `EDIT_SCRIPT`、test_200 的 `GAUGE`/`PIXEL_OF`/`LAUNCHES`）
- 带这份 Report 的那个提交

### 一、main 上那条红怎么处置

`test_337::test_a_camera_move_expands_at_most_three_records_per_bone` 判的是 `bone_overlay_expanded_vertices`，而那一格在 02 删掉 `$MMDM_OVERLAY_EXPAND_EVERY_DRAW` 之后只剩 0。**判定没有放宽**：那一格连生产者（`BoneOverlayReading::expanded_vertices`）、消费者（render_frame 的答案行与 JSON、viewport_ledger 的 JSON 与那一句散文、窗口账的 `overlay_expanded_vertices`）与读它的臂一起删了 —— 一个永远报同一个值的格子不是读数。那条臂里还有一条不读它的（镜头动了 rebuilds 涨），单独留成 `test_a_camera_move_rebuilds_the_stream`；`test_338` 里同形的那一条按同样办法处理（同样改名，CELLS 从四格变三格）。

`edit_bypassed` / 答案里的 `bypassed` 键：声明、JSON 键、窗口探针那一列（`edit_bypassed=%d`）、三处 `!bypassed` 合取、以及读它的两处（`test_16` 的 `assertFalse(edit["bypassed"])`、`test_160`/`test_61` 的探针正则）一起删。

`let_this_call_lose_its_line`：声明、空方法、唯一调用者（`src/gui/session_executor.cpp`）一起删。

`the_run(injected=...)`：第二跑与第一跑逐字相同，参数、`write_injected_script`、`picture(name, injected)`、两跑缓存一起拆掉。

### 二、删/留表

删 = 为了让判据变红而在产品里留下的**错误逻辑分支**（把真的写成假的 / 两个来源互换 / 省下的那份改成每次都付 / 该早退的不早退）；读它的代码、它分出去的路、它打的那一行 `[WARN] ... TEST INJECTION ...` 一并删。

| 名字 | 判 | 为什么 |
| --- | --- | --- |
| $MMDM_GIZMO_HIT_NEAREST | 删 | 判词忽略容差、恒返回最近的手柄 = 把没命中写成命中。连同 `GizmoHandleHit.injected` / `violation`、偏离判词与 `parse_bool_env` / `decision_text` 一起走 |
| $MMDM_GIZMO_DRAW_ALL_HANDLES | 删 | 一根骨都做不到也把两族都画 = 把真的写成假的。`forced` 参数、`handles_injection_noted_`、`env_bool` 一起走 |
| $MMDM_GIZMO_FLIP_AXIS | 删 | 把手柄轴取反 = 把真的写成假的。`flip_axis` / `flip_the_axis` / `expected_axis` / `injected_seams` / `GizmoDragOutcome.violation` / `drag_violated_` 一起走 |
| $MMDM_GIZMO_IGNORE_CONSTRAINT | 删 | 约束恒当 Axis = 把手势的两条路换成一条。`ignore_constraint` 与 `effective_constraint` 里那一支一起走 |
| $MMDM_TIMELINE_CACHE_CORRUPT | 删 | 三个值分别把查表键挪一格 / 交回别人的姿态 / 编辑数据动过的条目照样作答 = 缓存交出别的水。`the_cache_is_injected`、`cache_lookup_key` 一起走 |
| $MMDM_TIMELINE_WRITE_EDIT | 删 | scrub 往动作里写一个键 = 换帧写了编辑数据。`write_edit_frame` / `write_edit_done_` / `write_edit_record` 与 `TimelineFrameSample.wrote_edit` 一起走 |
| $MMDM_TIMELINE_SHRINK_LAST_FRAME | 删 | 装载时删掉末帧的键，唯一调用者就是这个开关；它不模拟任何外部输入，只把"停在哪一帧"那一格改坏。`shrink_last_frame_keys` / `shrink_line` 一起走 |
| $MMDM_TIMELINE_ALWAYS_TOUCHES_THE_WORLD | 删 | 每一次编辑都判成碰到世界 = 把闭包退成不判 |
| $MMDM_TIMELINE_RERUN_THE_SAME_FRAME_EVERYWHERE | 删 | 同帧重跑搬到实时预览 = 把"只属于导出预览"这一条拿掉 |
| $MMDM_TIMELINE_WEAKEN_REBUILD_JUDGMENT | 删 | 重建判决被削弱 = 该重建的不重建（`ExportWorldPolicy::weakened_` 一起走） |
| $MMDM_MODEL_IDENTITY_FROM_POSITION | 删 | 身份按位置算 = 把一份模型的身份换成它的位置 |
| $MMDM_PROJECT_PAD_AN_EMPTY_SCENE | 删 | 存盘为 0 份模型凭空补一份 = 存盘发明模型 |
| $MMDM_CACHE_COUNTS_FROM_THE_BATCH | 删 | 两格改报整批一个数 = 两个来源互换 |
| $MMDM_FRAME_CACHE_FORGETS_THE_WHOLE_ENTRY | 删 | 一条编辑作废整条条目 = 省下的那份改成每次都付 |
| $MMDM_ASSET_KEY_FROM_PATH_ONLY | 删 | 资产按路径认 = 把"盘上那份文件的身份"换成它的名字（票面没点名，但它在 `src/session` 里打 TEST INJECTION） |
| $MMDM_EDIT_DIGEST_FORGOTTEN | 删 | 每次点名都重算 = 每次都付（同上） |
| $MMDM_VIEWPORT_CORRUPT_VERTEX | 删 | 在产品里把一个顶点改坏 = 把读数改坏。解析器、`ViewportSceneRequest::corrupt_vertex`、两处读它的人（`viewport_dump_operator`、`src/gui/viewport_cli.cpp`）、越界与语法拒绝一起走 |
| $MMDM_VIEWPORT_POSE_IDENTITY | 删 | 冻住这一拍的姿态身份 = 把"它变了"写成"它没变"（`viewport_pose_identity_is_frozen` / `the_frozen_bone_stream_version` 一起走） |
| $MMDM_VIEWPORT_POSE_IDENTITY_FROM_THE_BATCH | 删 | 逐实例身份退回整批那一个号 = 两个来源互换 |
| $MMDM_BONE_STREAM_VERSION_FROM_THE_BATCH | 删 | 逐实例版本退回整批摘要 = 两个来源互换（`warn_about_the_injection` 一起走） |
| run 的 `warn_codes` / `note_warning` / `warned_` | 删 | 那一格唯一的写入者就是上面 cache-corrupt 那一行；留着就是一个永远空的 JSON 数组 |
| $MMDM_TIMELINE_TIME_BASE | 留 | 产品自己的配置旋钮（时间基准）：`--time-base` 收同一组值，两条入口都走它 |
| $MMDM_TIMELINE_INJECT_WORLD_INPUT / _FRAME | 留 | 世界输入的模拟：让某一帧上的一份世界输入（gravity / profile 身份）变一下，产品没有第二条路在中途改它 |
| $MMDM_EXPORT_HOLD | 留 | 只把导出停在第一帧的进度边界上等一个 `go` 文件；它自己那一行写着"不改答案、不改字节、不改退出码"，判据靠它走到取消与进度 |
| $MMDM_FILE_DIALOG_ANSWERS / $MMDM_RHI_BACKEND / $MMDM_MODEL_THREADS* | 不动 | 外部输入模拟 / 产品旋钮（02、03 判过），不在本票射程 |

留的那三条仍在打 TEST INJECTION，一共四行：`app_session_load.cpp` 一行（EXPORT_HOLD）、`timeline.cpp` 两行（TIME_BASE 与 INJECT_WORLD_INPUT）、`timeline_world.cpp` 一行（INJECT_WORLD_INPUT 落点）。它们留着是因为它们属于"外部与用户输入的模拟 / 产品配置旋钮"，不是产品自己写错的逻辑分支；删它们会把正常取读数的路一起删掉（比如时间基准那一格就没有别的入口）。代价写进第五节。

### 三、因删而消失的臂（原来拦什么 / 现在谁保证）

| 模块 | 消失的臂 | 原来拦什么 | 现在谁保证 / 删掉之后没人拦什么 |
| --- | --- | --- | --- |
| test_337 | `test_a_camera_move_expands_at_most_three_records_per_bone` | 模板加实例被退回成每 draw 现展开 | 那条路在产品里不存在了（`build_the_stream` 只写记录、顶点流就是模板）；没人拦"以后有人再加一条现展开的路" |
| test_338 | 同形的那一条里读 expanded 的两条 | 同上 | 同上；rebuilds 那一半留下 |
| test_14 | `ViewportInjectionTest`（三条） | 一个顶点被挪坏之后摘要必须变 / 坏语法与越界必须按名拒绝 | 产品里没有改顶点的那条路（`write_vertex_stream` 只写资产自己的静止网格）；没人拦"以后有人加一条按请求改顶点的路"。`test_bad_instance_spec_is_refused_by_name` 挪回 `ViewportDataPathTest` 留着 |
| test_15 | `test_write_edit_injection_is_caught`、`test_corrupted_cache_returns_the_previous_frame_and_is_caught` | scrub 写了编辑数据 / 缓存交出别的帧 | 前半：`test_scrub_writes_no_edit_data` 的 digest 前后相同仍在判；后半：只剩正面臂（命中交回的字节与重算逐位相同），"交出别的帧"由结构保证（查表键就是帧号、条目身份与 beat 比对） |
| test_17 | `test_6_the_write_edit_injection_...`、appendix 2 里 shrink 那一跑 | 同上 + "装载时那一次编辑进了撤销栈" | 同上；撤销栈那一半由 appendix 1/2 的其余臂判 |
| test_16 | `test_flip_axis_injection_is_caught_and_named` | 轴被取反必须红并点名 | 产品里没有取反的路（`gizmo_handle_axis` 一处答案）；没人拦"以后有人加一条取反" |
| test_200 | `test_G_the_arm_that_flips_the_axis_does_not_answer_like_the_correct_one` | 同上（从数字上看） | 同上 |
| test_40 | `test_J1_failure_path_flip_axis_makes_the_gesture_fail` | 同上（整条手势拒绝） | 同上 |
| test_18 | `test_injection_that_always_returns_the_nearest_is_caught_and_named` | 没命中被写成命中 | `decide_handle_hit_core` 只剩一条判法（容差只有那一个比较）；没人拦"以后有人把容差比较拿掉" |
| test_274 | `test_the_counter_arm_that_always_draws_both` | 做不到的手势也画出来 | `the_families_to_draw` 只有一处答案；没人拦"以后有人把它写成恒真" |
| test_111 / test_292 | 削弱那三条 + 两条 weakened 跑 | 重建判决被吞掉 | `ExportWorldPolicy::rebuild_reason` 只有那三条答案；没人拦"以后有人加一条削弱" |
| test_277 | `test_8_putting_the_pad_back_makes_the_round_trip_red` | 存盘为 0 份模型补一份 | `doc->models.resize(scene_.models.size())` 一处；没人拦"以后有人加补一份" |
| test_280 | `AnIdentityComputedFromAPositionIsCaughtTest`（整类） | 身份按位置算 | `model_identity_cell` 读 `scene_.models[index].identity` 一处；没人拦"以后有人按位置算" |
| test_324 | 编辑那一趟（A 的编辑半、C 整条）+ 注入反证两臂 + 改坏读数的反证 | 一次编辑让哪一份模型的条目失效 | `tests/test_357`（一次 `--edit-key` 编辑之后逐模型失效）与 `test_305` 判同一件事；逐模型那两格在静的那一趟仍由 A/B 判 |
| test_327 | `TheSingleModelProjectKeepsItsBytesTest`（整类） | 逐实例摘要与整批摘要逐字节相同 | 整批那一支在产品里不存在了，两臂的比较没有对象 |
| test_344 | `TheAlwaysTouchesInjectionIsRed`（整类） | 编辑闭包被换成"永远触到" | `the_edit_at_hand_reaches_the_world` 只有 stepper 那一条答案 |
| test_352 | 整模块 | 同帧重跑搬到实时预览 | `the_same_frame_rerun_is_the_export_previews` 只剩 `start == StartFrame` 一处；导出预览那一半仍由 `test_111`、`test_351` 判 |
| test_336 | 整模块（02 留下的） | 写回之后每一份模型都重跑 FK | `test_335` 的正面臂仍在判"只付该付的那一份" |
| test_362 | 整模块（02 留下的） | 蒙皮号被冻住（每一读者都自己蒙一遍） | `test_361` / `test_325` 的正面臂仍在判"同一份蒙皮只付一次钱" |
| test_331 | `TheStuckVersionIsRedTest`（02 留下的） | 两件事被从版本里拿掉 | `test_331` 的正面臂（记账行 / 保存点都推进版本）仍在 |
| test_357 | `TheWholeEntryInjectionIsRedTest`（整类） | 没碰到物理的编辑作废整条条目 | `recompute_the_range` 里 `the_whole_entry_goes = reaches` 一处 |
| test_307 / 308 / 309 / 310 / 326 | 各一条 batch-identity 反证 | 逐实例姿态身份退回整批那一个号 | `the_pose_identity_of` 只读 `evaluation.pose_serial` 一处 |
| test_327 / 328 | 各一条 batch-version 反证 | 逐实例版本退回整批摘要 | 版本那一支在产品里不存在了 |
| test_34 / test_239 | 各一条"缓存交出别的帧" | 同 test_15 后半 | 同上 |
| test_62 / test_36 | `test_the_live_end_follows_the_edit` / `LiveEndBoundaryTest`（整类） | 一次删掉末帧键的编辑让 live 末尾跟着走、而装载记录不动 | 构造这两格不同需要"删末帧键"那条路，今天产品面里没有；判不了 |
| test_178 | `test_the_stuck_pose_identity_freezes_the_picture...` | 姿态身份拿错一格 | `InstancePoseIdentity` 只从 `evaluation.pose_serial` 取号一处 |
| test_103 | `warned()` 与 `describe()` 里的 `warn_codes` | 那一格（现在没有生产者） | 删掉之后没有这一格 |
| test_20 / test_59 | `SHRINK` 造出来的 edited 工程、trigger-all 那一跑 env 里的 SHRINK 键 | — | 前者本来已经没有读者；后者那一跑不靠它 |

### 四、跑过的命令与原样读数

    $ mise run build
    [OK] D:\...\build\mmdm.exe                      每一次改动之后都跑过，绿
    $ mise run lint
    [lint] $ python scripts/lint/source_hygiene.py --all
    EXIT=0
    $ grep -rn 'TEST INJECTION' src/session
    src/session/app_session_load.cpp:803 … (EXPORT_HOLD)
    src/session/timeline.cpp:493 … (TIME_BASE)
    src/session/timeline.cpp:516 … (INJECT_WORLD_INPUT)
    src/session/timeline_world.cpp:137 … (INJECT_WORLD_INPUT)      4 行，不是零命中：三条"留"的

验收里点名的 pattern（`mise run test --tier fast -j 4 --no-build --pattern …`）：

    test_3[36]*  counts: cases=73 passed=73 failed=0 errored=0 skipped=0 unknown=0 => green   (含 test_337 6 条 / test_338 5 条)
    test_16*     counts: cases=63 passed=63 … => green
    test_256*    counts: cases=4  passed=4  => green
    test_257*    counts: cases=8  passed=8  => green
    test_264*    counts: cases=6  passed=6  => green
    test_295*    counts: cases=3  passed=3  => green
    test_311*    counts: cases=3  passed=3  => green
    test_62_*    counts: cases=12 passed=12 => green
    test_090*    counts: cases=0            (这个模块不存在：tests/ 下没有 test_090*)
    test_319*    counts: cases=9  passed=9  => green
    test_361*    counts: cases=7  passed=7  => green
    test_363*    counts: cases=3  passed=3  => green
    test_364*    counts: cases=5  passed=5  => green

改动波及的其余模块（同样窄跑）：

    test_14_* 19/19   test_15_* 11 passed / 7 skipped（跳过的是缺模型资产那几条，门票之前就 skip）
    test_17_* 8/8     test_18_* 10/10   test_20_* 9/9    test_34_* 18/18   test_36_* 3/3
    test_40_* 16/16   test_59_* 15/15   test_103_* 4/4   test_111_* 9/9    test_141_* 67/67
    test_178_* 4/4    test_200_* 7/7    test_239_* 14/14 test_274_* 6/6    test_277_* 7/7
    test_280_* 13/13  test_289_* 10/10  test_292_* 3/3   test_307_* 3/3    test_308_* 4/4
    test_309_* 3/3    test_310_* 4/4    test_324_* 2/2   test_325_* 3/3    test_326_* 3/3
    test_327_* 3/3    test_328_* 3/3    test_331_* 2/2   test_344_* 2/2    test_357_* 3/3

修红之前与之后：

    [FAIL] test_337…test_a_camera_move_expands_at_most_three_records_per_bone:
           "the camera moved and that beat expanded 0 vertices for 4 bone(s)"      用户给的原始红
    之后：test_337 / test_338 各条全绿

### 五、判不了什么 / 风险

- 删掉的产品代码只在 `mise run build` + `mise run lint` + 上面那串窄跑上验过；**没有跑全量档**（整档留给主控）。
- 有两处越了票面给的边界，原因是编译：`src/gui/timeline_cli.cpp` 与 `src/gui/viewport_cli.cpp` 读 `request.cache_corrupt` / `args.scene.corrupt_vertex`，字段删了它们不编译 —— 只删了那两段读，src/gui 里别的注入一条没动。另外 `src/gui/shell.*`、`src/gui/interface_reading_operators.cpp`、`src/gui/window_probe.cpp`、`src/render/*`、`src/cpu_render/renderer.h` 改的都是那三个恒定格的消费者行。
- 票面没点名、但按同一条规矩一并处理的：02 留在 `src/session` 里的 `$MMDM_ASSET_KEY_FROM_PATH_ONLY`、`$MMDM_EDIT_DIGEST_FORGOTTEN`，以及 `test_331` / `test_336` / `test_362` 那三条指着 02 已删注入的臂（验收里的 `test_33*` 原本就是红的）。`test_336` 与 `test_362` 整模块删，`test_331` 删一个类。
- 三条"留"的注入仍然打印 TEST INJECTION（四行），所以 spec 里那条"exe 里不许出现这个字面量"的守门判据今天立不了：要么先把它们写成产品面（进 `--help` 与文档），要么改写那一行。这一步本票没做。
- `test_324` 丢掉"一次编辑让哪一份模型的条目失效"这一半：构造它需要那条"scrub 写一个键"的注入，产品面里没有等价的构造（`--edit-key` 是另一条门，判同一件事的是 `test_357` 与 `test_305`）。
- `test_62` / `test_36` 丢掉"live 末尾跟着删末帧键的编辑走、而装载记录不动"：产品面里没有删末帧键的路，判不了。
- 判据文件里那些 `INJECTIONS` 元组（"跑之前先清掉这些名字"）我没有逐个清理：清一个不存在的环境变量是无操作，但那些表已经变成清单式的历史；要不要清由下一张票或主控定。
- 提交 `ce1219df` 是一次`test_111`/`test_200` 的补救：删方法时那段脚本按"删到下一个 def/class"执行，把紧邻的模块级赋值一起吃掉了；两段原样放回，两个模块重跑绿（9/9、7/7）。
