# 10: 删旧路

**What to build:** 删掉已经没有引用者的类型与函数。这一步的编译面必须是零：开始这张票时树就该编译通过，如果编译不过，说明前面某张批票留了东西，回到那张票修，而不是在这张票里补一层。

**Blocked by:** 07, 09

**Status:** resolved

- [x] 这张票开工时全树编译通过（若不然，回到对应的批票修）：开工那一棵是 `ddadd2db`，构造与快档 1474/1474 全绿
- [x] 借条的第二份、会话下转、两半缝、旧的四条入口（常驻拍、flush、刷新控件、口上的监听者）换成 beat_viewport 与 refresh_widgets 之后剩下的空壳、会话上那些"收敛"全删（点名：`refresh_after_edit`、`recompute_the_range`、`write_the_asked_edit` 的收尾、`load_motion_into` 的收尾、`move_the_model` 手清 `derived_.frames`/`derived_.records`；以及 `go_to` 的 `scratch_` 引用、`clear_gesture_override` 的 republish、`drop_the_gesture`——账本批 02 的 B 五行与 E 三行）：点名的那几样都删了（`refresh_after_edit` 与 `recompute_the_range` 那两个门、`recompute_the_numbers` 那一对永远相等的数字、两处收尾、`move_the_model` 的两格手清、`go_to`/`advance` 的 `scratch_`、`clear_gesture_override` 的 republish 与 `drop_the_gesture`、`AppSession::refresh_after_edit` 那条公开的门、`reevaluate_at_the_live_frame`/`reevaluate_after_edit`、`it_may_write` 与 `a_writing_implementation`/`a_call_that_writes_ran`）。第三遍把票面那张表里属于这一票的五行走完了（`inputs.md:293-297`）：`the_world_and_the_cursor_text`（连它读的 `standing_of` 与 `the_frame_is_cached`）、`set_named_frame_checks` 与 `named_frame_checks_`（连它多判的那两条与它们写的两个格子）、`the_load_is_finished_` 与 `finish_the_load`/`check_the_injected_frames`、`inject_world_input_*` 与 `apply_world_input_injection`（连它穿过的那一格 `inject_world_inputs`）、`hand_the_batch_in` 与 `handed_batch_`/`has_handed_batch_`。还差那张表里的 298、299 两行（`the_picture_is_the_one_in_hand` 与 `assemble_the_view` 那一族）：那是画面那一族，归票 22，这一遍没有勾也没有碰。
- [x] 没有新增任何别名、转发函数或兼容重载（删除处只留调用点自己的那一句读数：live range 现在在一个地方读一次 `timeline_end()`）
- [x] 旧名字在全树不存在：`refresh_after_edit`、`recompute_the_range`、`recompute_the_numbers`、`MotionRange`、`reevaluate_at_the_live_frame`、`reevaluate_after_edit`、`drop_the_gesture`、`it_may_write`、`a_writing_implementation`、`a_call_that_writes_ran`、`scratch_`（`TimelineSession` 上那一格）全树 0 处；`flush` 只剩 stdio 的 `std::fflush` / `flush()` 与 Python 的 `flush` 方法（逐条见报告）

## Comments

落地（`mig/d10`，并入 main `d86be724`）：**会话上那些收敛全删**——`refresh_after_edit`、`recompute_the_range`、`recompute_the_numbers`、`struct MotionRange`（那一对 before/after 是编辑之后才读的，永远 `5 -> 5`，本身是假读数）、两处收尾、`move_the_model` 手清派生缓存、`AppSession::refresh_after_edit`、`reevaluate_at_the_live_frame`、`reevaluate_after_edit`；手势那一族 `drop_the_gesture` 与 `clear_gesture_override` 的 republish 也删了；`go_to`/`advance` 交值不交引用（`TimelineSession::scratch_` 删掉）；`it_may_write` / `a_writing_implementation` / `a_call_that_writes_ran` 三格全删，窗口的跟上改成读它自己展示的那几格值加"这一条调用留下了它自己那一份结局"。读数：那四个名字各 0 处；`--api-json` 两跑 111 / 71 与 `writes` 分布未动（这一票没碰注册表）。

四框现状：第 1、3、4 勾；**第 2 框不勾**——票面自己那张表还有 7 行在树上。分流：画面那一族 3 行（`the_picture_is_the_one_in_hand`/`picture_version_`/`assemble_the_view` 那条）进**票 22**；另 4 行（`the_world_and_the_cursor_text`、`set_named_frame_checks`/`named_frame_checks_`、`the_load_is_finished_`/`finish_the_load`/`check_the_injected_frames`、`apply_world_input_injection` 与环境变量、`hand_the_batch_in`/`handed_batch_`）留给**这一票的第三遍**。

它标的两件我裁定：①`test_104` 从 `>= 1` 翻成 `== 0` 认——那条编辑不碰物理，重放世界本来就是白付；碰物理的那一面由 `test_417` 的 `rebuilds 2 -> 3` 判，两条不重叠。②删掉 `reevaluate_at_the_live_frame` 之后**没有补游标夹取**是真漏洞，单独立**票 21**（三种形状先量再选），不许悬着。

## Report

状态：第三遍完成。分支 `mig/d10b`（基 `d86be724`），收尾 `git rebase main`，没有 merge。第 2 框这一遍勾上了（表里 293–297 五行全空）；上面那条 Comments 记的是第二遍当时的现状。产品 11 个文件、判据 1 个文件、清单与账本 3 处改动。

### 一、这一遍删了什么（表里 293–297 五行）

| 表行 | 删掉的名字 | 删完之后没有引用者、跟着一起删的 | 原来那件事今天谁答 |
| --- | --- | --- | --- |
| 293 | `the_world_and_the_cursor_text` | `standing_of` 与 `FrameStanding`（`TheWorldProducedIt` 从来没有人返回过）、`the_frame_is_cached`（只有 `standing_of` 一个读者） | 两处调用点只留自己的读数：`set_frame(N)`、`step_frame(N): the step went from frame A to frame B (...)`；这一帧算过没有由 `state` 的 `frame`/`world_frame`/`world_results_stale` 与 `world_diagnostics` 答（`test_298` 就是这么读的） |
| 294 | `set_named_frame_checks` 与 `named_frame_checks_` | `go_to` 里那两条判定（缓存交回了另一帧、水印与第一次不同）与它们写的两格：`TimelineFrameSample::frame_mismatch`（唯一写者就是它）、`TimelineSession::violation_` 与 `violation()`（唯一写者就是这两条；`inputs.md:273` 那一行本来是批 09 的删除项，这一遍替它收尾）。`cache_mismatch` 留着：世界重放那一路还在写它 | 前者由 `test_297` 的逐位比对在判据那一侧拦，后者由世界重放那一路的 `cache_mismatch` 与 `test_358` 那一族拦 |
| 295 | `the_load_is_finished_`、`finish_the_load`、`check_the_injected_frames` | 三个调用点：`open()` 尾、`app_session_load.cpp` 的开动作门、`open_and_load()` 尾（这一处现在直接 `return true`） | 装载这件事由那几条门自己的返回值答；没有装载期的检查了，因为要检查的那一格注入已经不在 |
| 296 | `apply_world_input_injection`、`$MMDM_TIMELINE_WORLD_INPUT_FROM_ENV`/`_FRAME`、`inject_world_input_mode_`/`inject_world_input_frame_`/`injected_world_input_` | 它穿过的 `PhysicsStepper::inject_world_inputs` 与 `PhysicsWorldInputSwap`（声明、Bullet 那一份实现、`physics_stepper_impl.h` 的 override）——这一族的唯一调用者就是它 | 世界输入只从编辑数据与物理档来（`wanted_world_key()` 那一把键） |
| 297 | `hand_the_batch_in`、`handed_batch_`、`has_handed_batch_` | `assemble_the_scene` 最前面那条早退、`note_the_picture_is_in_hand` 的第二个条件 | `assemble_the_scene` 是装配的唯一一条路，会话不再收外面装好的批次 |

### 二、改的判据与为什么不是放松

只有一条：`tests/test_379_the_artifact_claims_no_test_injection.py`。它原来判 `交付的三份产物字节里没有那 7 个判过的注入名`（外加 14 字节的 `TEST INJECTION` 自称）；现在名单多两条：`MMDM_TIMELINE_WORLD_INPUT_FROM_ENV` 与 `MMDM_TIMELINE_WORLD_INPUT_FROM_ENV_FRAME`。

为什么不是放松：名单只增不减，四支臂一支没动 —— A 臂逐份产物判这份名单、B 臂把 14 字节塞进副本必红、B2 臂逐名各塞一次必红并点名名字与偏移、C/C2 臂证明这把尺子只认名单（塞一个留下来的产品旋钮名仍绿）。这一族的对应判据就是它：产品里不许留为判据存在的注入，交付产物的字节里也不许出现它的名字 —— 同一件事的两面。

红（B2，篡改的副本，原样）：

    [T379] B2: mmdm-name-mmdm_timeline_world_input_from_env-at-4817920.exe -> the doctored copy mmdm-name-mmdm_timeline_world_input_from_env-at-4817920.exe is 9635874 byte(s) long and carries 1 judged switch name hit(s): the switch name MMDM_TIMELINE_WORLD_INPUT_FROM_ENV at offset 4817920: b'...'

绿（三份产物的正控，原样）：

    [T379] A2: 9635840 bytes of ...\build\mmdm_gui.exe, not one of the 9 judged switch names is among them
    [T379] A: 7155200 bytes of ...\build\portable-build\mmdm.exe, not one of them says 'TEST INJECTION'

单独一趟：先 `mise run portable-build`，再 `cd tests && python -m unittest test_379_...`：`PIPE_RC=0`（四支臂全绿）。

### 三、其余判据：一条都没红

- 删前这 9 个标识符在 `tests/` 里 0 命中（见第四节），所以没有判据因为删它们变红。票 05 那趟改这族名字时点过的十个模块（`test_111`/`test_290`–`292`/`test_303`/`test_344`–`346`/`test_357`/`test_358`），指着这条旋钮的臂在 hook 批（08）已经连臂删掉，今天同样 0 命中（`grep -rn 'MMDM_TIMELINE_WORLD_INPUT' tests` 空）。
- 一条算子都没被删：这一遍删的全是会话内部的格子，所以 `--api-json` 两跑与 `writes` 分布不动（见第四节）。
- `test_198`（步进）、`test_298`（世界站在别处）、`test_144`（游标停在哪一帧）这些读移动帧那几条答案的模块：它们读的是 `state`/`time_view` 的格子，不读答案里那句话，全绿。

### 四、读数

（一）4 行那 9 个标识符，`src/` 与 `tests/` 的命中数（删前 = `d86be724`，删后 = 这一遍）：

| 名字 | 删前 src | 删前 tests | 删后 src+tests |
| --- | --- | --- | --- |
| `the_world_and_the_cursor_text` | 4 | 0 | 0 |
| `set_named_frame_checks` | 1 | 0 | 0 |
| `named_frame_checks_` | 4 | 0 | 0 |
| `the_load_is_finished_` | 4 | 0 | 0 |
| `finish_the_load` | 5 | 0 | 0 |
| `check_the_injected_frames` | 3 | 0 | 0 |
| `apply_world_input_injection` | 3 | 0 | 0 |
| `hand_the_batch_in` | 2 | 0 | 0 |
| `handed_batch_`（8 处里有 4 处是 `has_handed_batch_`） | 8 | 0 | 0 |
| 合计 | 34 | 0 | 0 |

全树只剩 `.scratch/.closed/**` 里那些已关闭的历史票面还在提这些名字（历史，不改）。

（二）跟着删的那些名字（同一把尺子，删前 → 删后）：`standing_of` 3 → 0、`FrameStanding` 7 → 0、`the_frame_is_cached` 3 → 0、`has_handed_batch_` 4 → 0、`violation_` 6 → 0、`violation()` 1 → 0、`frame_mismatch` 2 → 0、`inject_world_input`（含 `_mode_`/`_frame_`/`s` 那一族）19 → 0、`PhysicsWorldInputSwap` 5 → 0。

（三）`--api-json` 两跑（`writes` 是每一条算子的那一格）：

- `build/mmdm_gui.exe --api-json`：111 条；`writes` 分布 `{}` 58、`{document}` 26、`{view}` 19、`{document, view}` 8（合计 111）。
- `build/mmdm.exe --api-json`：71 条；`writes` 分布 `{}` 28、`{document}` 26、`{view}` 12、`{document, view}` 5（合计 71）。
- 与账本记的 `{}` 56 / `{view}` 19 / `{document}` 26 / `{document, view}` 8 只差 `{}` 那两格（56 → 58）：那是批 17 装进 `derived_store` 与 `derived_store_budget` 的两行（账本自己在文末记了这一笔）。这一遍一个算子都没加也没删，所以 111/71 与分布都不动。

（四）三样绿加 lint：

- `mise run build` 绿（`build/mmdm.exe`，exe-sha256 `494c0eec…`）。
- 快档：`counts: cases=1474 passed=1474 failed=0 errored=0 skipped=0 unknown=0 => green`（`build/test-results/20261109T183756Z-fast-j8.txt`，`dirty=no`；这一趟之后树里只改过本页，产品与判据一个字节没动）。
- 自检档：`counts: cases=402 passed=402 failed=0 errored=0 skipped=0 unknown=0 => green`（`20261109T184007Z-self-test-j8.txt`，同一棵树、同一个 exe-sha256）。
- `mise run lint` rc=0。

### 五、口径不合的两处（照账本做）

- 票面说这一遍 4 行，账本表里是 5 行：`inputs.md:294` 与 `:295` 在票面合成一条。我按表删，5 行全空。
- 票面说画面那一族 3 行，账本表里是 `:298`、`:299` 两行（`:299` 一行里三个名字）。这两行一行没碰：`the_picture_is_the_one_in_hand`/`picture_version_`/`the_picture_version_is_held_`、`assemble_the_view`/`the_view_of_this_call`/`the_view` 全在树上，进票 22。
- `writes-checklist` 的 G12 早就是 `[x]`（0 行、来处是编辑之后那条刷新门），这一遍没有改它；`writes.md:268` 那句 `kFlushOperatorName 的四个读者还在` 是旧形状（名字与四个读者上一遍就删了），改成 `0 条`。
- 新判据的号（426 起）这一遍没有用掉：没有新东西要判 —— 删掉的全是会话内部的名字，唯一对外的面是产物字节，那一片由 379 加上这两个名字守住。

### 六、判不了什么、最可能被推翻的一个决定

- 那两条自证今天在产品里没有：`同一帧第二次到达必须交出同一份字节`（原来只有 `named_frame_checks_` 打开时才判）与 `缓存交回的必须是这一帧`。前者判据那一侧由 `test_297` 的逐位比对拦，后者由世界重放那一路写的 `cache_mismatch` 与 `test_358` 那一族拦；没有判据去开那个开关，因为开关已经不在。
- `世界输入只从编辑数据与物理档来` 这一句没有判据：从外面伪造不出来（产品里没有第二条改世界输入的路），由结构保证。它是 `test_379` 名字名单之外的另一半：名单判名字的字节，不判分支在不在。
- 最可能被推翻的一个决定：把 `violation_` 与 `frame_mismatch` 连同那一族一起删。它们是批 09 表上的删除项，这一遍只是替它收尾（那条分支是它们唯一的写者）；另一种读法是那两条自证该常开、不该连格子一起删 —— 那样产品里会多一格永远为真、只有判据在乎的自证，而这张票要删的正是为判据存在的旋钮。我选删，记在这里。

第三遍（`mig/d10b`，并入 main `c7ef8834`）：账本 293–297 五行全空——`the_world_and_the_cursor_text`（连带 `standing_of`/`FrameStanding`/`the_frame_is_cached`）、`set_named_frame_checks`/`named_frame_checks_`（连带 `frame_mismatch`、`violation_`）、`the_load_is_finished_`/`finish_the_load`/`check_the_injected_frames`、`apply_world_input_injection` 与两个环境变量（连带 `PhysicsStepper::inject_world_inputs` 与 `PhysicsWorldInputSwap`）、`hand_the_batch_in`/`handed_batch_`。`test_379` 的名单 7→9（加上那对旋钮名，臂一支没动）：红 `carries 1 judged switch name hit(s): the switch name MMDM_TIMELINE_WORLD_INPUT_FROM_ENV at offset 4817920`，绿 `not one of the 9 judged switch names is among them`。

**结票口径**：本票的 4 框已完成（第 2 框标的是表里 293–297 五行）；剩下 298、299 两行（"手里那一张画面"那一族）已搬进**票 22**，不留在本票。`批 10` 在清单里仍是 10 行里落 8 行，尾句写明那两行进票 22。

裁定：`violation_` 与 `frame_mismatch` 连带删掉是对的——它们是"永远为真、只有判据在乎"的自证，而这张票要删的正是为判据存在的旋钮。

