# 08: 删判据

**What to build:** 删掉五个模块连同它们的反证（首按即显示、世界一直在跑、实时那几格的锚、窗口在被点名之前什么也不画、以及它的反证）；判据的判据那份名册与两条钉住死代码的字面量跟着改；窗口账本里按模块名编的启动预算跟删；导出预览"世界留在原处"那两条臂删；"一次调用恰好一次交画面"那条只在常驻拍关着的窗口上留，口径改写清楚。

**Blocked by:** 06, 07

**Status:** claimed

- [x] 五个模块文件不再存在，引用它们的辅助函数与反证一并消失
- [x] 判据的判据仍然绿，名册与活着的站点对得上，不再钉住任何一行死代码
- [x] 整档快速档绿且 skipped=0 unknown=0；自检档绿
- [x] 没有新增任何判据
- [x] 报告逐条写清：删了哪一条、原来拦什么、现在谁保证（或"没有东西保证，只有自证"）

## Report

### 落地

分支 `t08-delete-criteria`。`d20d3139` 是测试侧的全部改动（删五个模块、两条臂、名册与账本跟着走），`b69c9e1f` 领票；带这份 Report 的提交只改票面（`git diff --stat b69c9e1f HEAD -- src tests` 为空）。

交付那一跑量的 `build/mmdm.exe` 是命令行那一支（这一票一个字节的产品代码都没改，所以它的 sha256 从这一批第一笔起就是 `babf1305…`）；`mise run build` 与 `mise run portable-build` 都跑过，便携那份在场（`build/portable-build/mmdm.exe`），所以 test_379 那六条不是 skip。

### 映射：票面按句子点名，逐条对着模块自己核过

| 票面那句 | 模块 | 模块自己怎么写的 | 删除前它判的是 |
| --- | --- | --- | --- |
| 首按即显示 | `tests/test_110_first_press_shows_the_session.py`（类 `TheFirstPressShowsTheSessionTest`） | "一次按压那几格…今天七条各判一件产品事实"（05 改过两条臂的口径） | 挪一次游标之后第一次快门写的就是会话此刻那一份（同一状态两次快门逐字节相同）、画面跟着游标走、常驻那一拍真的在换字节、被驱动的交画面一次调用一次、视口那一批带着自己的像素 |
| 世界一直在跑 | `tests/test_114_the_world_keeps_running.py` | "在实时预览里世界按自己的拍走"（隐藏时停、回来不追补、导出预览不走、scrub/edit/undo/redo 不重置、一拍一次物理） | 同上；四段跨度是"名义秒数换算成端口答问次数"，就是"多久之内看得见"那一族 |
| 实时那几格的锚 | `tests/test_117_the_real_time_criteria_and_their_anchors.py` | "实时预览的判据与它们的锚：一条真的窗口进程，以及同一个脚本在两个预览下的两条入口臂" | 实时预览在跑（拍数、交接批变了、交接计数在涨）、世界站在游标那一帧、两条入口臂的 evidence 逐格相同 |
| 窗口在被点名之前什么也不画 | `tests/test_366_the_window_paints_nothing_until_the_appearance_is_named.py` | 05 改过口径："导出预览与实时预览各自把会话的那一批交出去：前者由调用收尾的跟上，后者由常驻拍自己交出" | 导出预览里开完夹具窗口手里就是这份会话的批次、400 次读数里那几格逐位相同；一次读数一格都不交；实时预览没人点名它也自己画、移动一帧之后继续画 |
| （后者的反证） | `tests/test_367_the_answer_that_says_it_painted.py` | "test_366 那个正控的反证" | 366 的判定在坏读数上必须红并点名；两臂画出来的字节逐位相同（cpu 光栅） |

没有一处 docstring 说的是另一件事：110/114/117 自己写的就是票面那三句；366/367 的 docstring 记着 05 把它们改成了"今天交画面只有一处"的口径，但留下的四条臂里有两条（实时预览没人点名自己画、移动之后继续画）等的是常驻拍的计数往前走 —— 那正是"会不会自己看见变化"；另外两条（导出预览"没人动它就一格不动"、"一次读数一格都不交"）是同一句话的另一面（没有变化时不画）。所以按票面删。

### 逐条：删了什么、原来拦什么、现在谁保证

- `test_110`（7 条）：拦"一次按压拍到的就是会话此刻的状态（两次逐字节相同）、画面跟着游标走、常驻那一拍在换字节、一次调用只交一幅"。现在：一次调用恰好一幅搬到 test_175（见下）；其余几条没有东西保证，只有 05 的 Report 里那两张六种走法的表与逐位相同的截图。顺带一句：这个模块"没人点名就没有画面"那半在 05 就退休了，它历史上多次因负载红绿摆动（closed 的几票记着），删掉它把那条噪声也一起带走。
- `test_114`（6 条）：拦"实时预览里世界按自己的拍走、藏起来停、回来不追补、导出预览不走、scrub/edit/undo/redo 不重置、一拍一次物理"。现在：没有东西保证 —— 只有 05/06/07 的 Report 里那些产品自报格（`real_time_world_advance` 的 calls、`beat_handovers`、`beat_count`）的读数，没有任何判据读它们。这是"多久之内看得见变化"这一族最典型的一条，按判据决定退场。
- `test_117`（6 条）：拦"实时预览在跑（拍数、交接批、交接计数）、世界站在游标那一帧、两条入口臂的 evidence 相同"。现在："世界站在游标上"仍由 test_107 / test_198 的移动帧臂判（形状见下）；"实时预览真的在跑"没有东西保证（只剩产品自报的相位与计数格）。
- `test_366`（5 条）：拦"导出预览里窗口手里就是这份会话的批次、没人动它就不动；一次读数一格都不交；实时预览自己画、移动之后继续画"。现在：导出预览那两条与 110 的同一条判的是同一件事的另一面，一起走了；实时那两条没有东西保证，只有 05 的 Report 里那两张表（driven / beat 与截图）。
- `test_367`（2 条）：拦"366 的判定在坏读数上会红并点名"与"两臂画同一批字节"。现在：它判的正控已经删了，所以没有东西保证，也没有东西可反证。
- 导出预览"世界留在原处"那两条臂（`tests/test_107_nothing_replays_unless_someone_names_it.py` 里那两处）：拦"这一帧由缓存作答时，世界一步没动也算过关"，一处是 `cursor_problems`（移动那一条），一处是 `named_run_problems`（点名那一条）。支撑它们的第三条断言 `stood_still`（要求这趟里至少有一次世界留在原处）跟着走。现在留下的是同一个方向：游标落在它点名的那一帧上，而**这一帧之前没在这趟里落过**（缓存答不了它）时世界必须被带到那里；点名交出来的仍是游标那一帧的那一份字节，同一帧两趟逐位相同，大位移那一格仍单独判。缓存答得了的那几帧"世界站在哪里"现在没有东西判（产品自己的判词 `the_world_and_the_cursor_text()` 还说着它，读者只剩人）。
- `tests/test_140_the_criteria_take_no_time.py` 的名册：见下一节。
- `tests/window_ledger.py`：五条的冷启预算与五条的宿主理由跟着删（两张表各 147 → 142 条，仍然一一对应）。没有改任何别的模块的预算 —— 这一票没有任何留下的模块的启动次数变化。
- 活注释两处（不是辅助函数，但会指着不在的文件）：`tests/test_59_window_wiring.py` 那句"现在由谁拦：test_56 / test_110 / test_117"改成 test_175（被驱动的交画面计数）+ test_185（flush 的上传账）；`tests/test_103_world_start_points.py` 的 docstring 里"与 test_114 的'世界继续走'重复"去掉了模块名。`.scratch/.closed` 里的历史账一字未动。

### 判据的判据：名册怎么改的

- `COUNT_SHAPED`：3 条 → 1 条。删掉的两条钉的是 test_114 里的 `if beats > expected * 2.5 + 5:` 与 `if beats >= elapsed * 0.6:`（那两行是死代码，随模块走）；剩下 test_167 那一处仍然钉着（它判的是"计数对计数"，不是时长上界）。
- `DoctoredCopyTest.VICTIMS`：3 个 → 2 个（test_122 / test_78）。`len(VICTIMS) == len(scanned)` 那条腿照旧成立（拷贝里只剩这两份判据）。
- `EXEMPT_SITES`（2 处具名豁免）、`MACHINE_HALF`（11 个模块）、`PAYLOAD_TREES`（3 棵树）、`TEXT_TRAPS`（4 处文本钉）一个字没动 —— 它们都不在被删的模块里，这一跑仍然是 0 violation / 0 registry problem，两处豁免各被用到一次。
- 它自己的问题没松动："a criterion takes no time of its own" 的规则、名字约定、扫描面（`tests/*.py` 去掉机器那半 = 438 个模块，地板 200）都没改。名册是按"活着的站点"缩的，不是放宽：少一条 test_114 的行就少一条，没有新增任何例外。

### "一次调用恰好一幅"搬到哪儿、句子怎么改

- 原来它活在两处：test_110 的 `test_a_cursor_move_hands_the_session_over_once_and_a_press_never`（换帧 +1、两次快门 0，臂内算术反证），与 test_175 的 `test_one_calling_operator_hands_the_scene_over_exactly_once`（同一条句子的另一条走法，05 已经把它切到导出预览）。
- 现在只有一处：`tests/test_175_the_batch_shares_the_asset_geometry.py` 的 `test_one_call_hands_over_exactly_one_picture`（同一个臂，名字按句子改）。它先断言这扇窗口真的在导出预览（常驻拍关着 —— 这就是它踩着的结构事实：被驱动那一格只由最外层调用收尾的跟上喂），然后一次改会话的调用恰好 +1、一次读数 +0，并把 test_110 那条算术反证一并搬进来（把两格写成"交了两幅"/"读数交了一幅"，同一判定各红一次并点名那两个数）。没有弱化成"计数动过至少一次"。
- 这条臂的句子说的是结构，不是速率：没有时钟、没有睡眠、没有"多少次读数之内"。

### 判据：没有新增

没有新模块、没有新判据。改动只有三类：删（5 个模块、2 条臂 + 1 条支撑断言）、改名（test_175 那一条）、跟着删（名册、账本、两处活注释）。test_175 那条臂自带算术反证（把读数改坏，不碰产品）；被删掉的东西按定义没有反证 —— 它们已经不在了，这正是这一票的判据决定。

### 验收逐条

1. 五个模块文件不再存在，引用它们的辅助函数与反证一并消失。`git rm` 五个文件；两次 grep：按模块名（在 `tests/` 里零命中，只剩 `.scratch/.closed` 的历史账）与按 41 个模块-local helper 名（`press_problems` / `same_bytes_problems` / `handover_problems` / `world_stays_put_problems` / `one_advance_per_tick_problems` / `wait_for_the_next_beat_hand_over` / `nothing_moved_before_the_naming_problems` / `said_it_painted_another_frame` …）：它们都是各模块自己的私有定义，随文件一起走；留下的同名者是别的模块自己的一份（`press_problems` 在 test_195 / test_370 / test_371 各有自己的、`relation_problems` 在 test_103 / test_198 各有自己的）。没有一处 `from test_110/114/117/366/367 import`。用例数 2405 → 2379（7 + 6 + 6 + 5 + 2 = 26）。
2. 判据的判据仍然绿。见上一节；self-test 那一跑 401/401。
3. 整档快速档绿且 skipped=0 unknown=0；自检档绿。两跑原文：

```
#20261101T112522Z-fast-j12 fast …\08-delete-criteria@b69c9e1f …\build\mmdm.exe (dirty=no, branch=t08-delete-criteria, exe-sha256=babf130510fc16858f3f3d4f0548296d03c9dc15d9e79b4a101b6a62beb6ca9f, cpus=14, stale=no)
counts: cases=2379 passed=2379 failed=0 errored=0 skipped=0 unknown=0 => green

#20261101T112810Z-self-test-j12 self-test …\08-delete-criteria@b69c9e1f …\build\mmdm.exe (dirty=no, branch=t08-delete-criteria, exe-sha256=babf130510fc16858f3f3d4f0548296d03c9dc15d9e79b4a101b6a62beb6ca9f, cpus=14, stale=no)
counts: cases=401 passed=401 failed=0 errored=0 skipped=0 unknown=0 => green
```

4. 没有新增任何判据。见上。
5. 报告逐条写清。就是这一份。

### 判不了什么

- 五个模块最后几次绿是 05/06/07 的 Report 里那些跑；我没有在删之前单独再跑一遍它们（它们判的正是这一批要退场的东西，重跑只能证明它们还绿，不能证明它们该留）。
- 真显示那条缝没再取读数：删掉的三条真窗口臂（test_110 / 366 / 367 起真显示窗口）之后，"窗口自己画"只剩 05 的 Report 里那两张表（六种走法各 +1、两张截图逐位相同）与实时那张表里的 beat 格。
- 缓存答得了那一帧时"世界站在哪里"现在没有判据；产品自己的判词还说着这件事，但它没有读者。任何一次变化之后世界站在游标上仍由 test_107（新形状：只判"这一帧之前没落过"的那几次移动）与 test_198 的移动帧臂判。
- `tests/test_198_frame_stepping.py` 的宿主臂 `relation_problems` 仍是弱形（"世界站在游标上，或者它一步没动"，它不读缓存与重放那两格 —— 脚本那条路的 state 里没有它们）。票面点的是两条臂（test_107 里那两处），这一处我没有动；如果下一趟要把这句话从全树删掉，它是剩下的一处。
- 没有跑 `--tier full`；这一票没有碰只在全量档里的模块。

### 机器状态

14 逻辑核，只有我一个在这台机器上跑；测试一律 `-j 12`，构建与测试从不同时跑；`mise run build`、`mise run portable-build` 各一次（后者让 test_379 那六条不是 skip）。两跑都是 `stale=no`、`dirty=no`，同一份 `build/mmdm.exe`（`babf1305…`）。

### 写的注释（每条的理由）

- test_175 那条臂的两行：为什么"一次调用恰好一幅"只在导出预览上成立（常驻拍自己也交画面，它一开这一格就数起两件事）；以及反证为什么放在臂里（坏法是改读数，不碰产品）。
- test_175 的 `hand_over_problems` 一行 docstring：它判的数从哪来（最外层调用收尾的跟上），不写的话下一个人会把它当成"计数动过就行了"。
- test_107 的 `cursor_problems` docstring（改写）：为什么只有"这一帧之前没在这趟里落过"时才判世界站在哪里 —— 缓存答得了的那几帧是另一件事，不写就会有人把那条豁免加回来。
- test_140 那一条 `COUNT_SHAPED` 的注释保留（它本来就解释那一处已知边界）。
