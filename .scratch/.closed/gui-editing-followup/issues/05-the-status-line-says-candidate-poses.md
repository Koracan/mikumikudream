# 05: 状态行说 candidate_poses=n，不说散文

**What to build:** 拿着候选姿态时，状态行现在挂两句散文：`this drag moved N bones`，以及 `N bones hold candidate poses that waits to be keyed: Return writes it, Esc drops it`（后者由 `AppSession::finish` 拼进 `product_summary`）。要改成：状态行只说**机器可读的那几格**，其中新增一格 `candidate_poses=<整数>`（此刻有几根骨握着候选，没有候选就是 `0`）；那两句散文从状态行里退场。

**Status:** resolved

- [x] 会话状态多一格 `candidate_poses`（整数；没有候选是 0，不分单复数、不拼句子）
- [x] 状态行的那几格从四个变五个（`undo_depth` / `undo_cursor` / `physics` / `preview` / `candidate_poses`），顺序固定、每次只印这几格
- [x] 拖一根骨但还没回车：状态行里 `candidate_poses=1`；拖三根：`candidate_poses=3`；回车之后（键写下去）：`candidate_poses=0`
- [x] 那两句散文不再出现在状态行里（判据读整条状态行，逐句断言它们不在了）
- [x] 状态行之外的那两处（动作结果的 `product_summary`、日志行）里也不许再拼候选那句散文；`this drag moved N bones` 那句留着，但不进状态行
- [x] 抬起来、拒掉（物理骨 / IK 链头 / 没选中）的每一次，`candidate_poses` 都回到它该有的数
- [x] ADR-0051 加修订（状态行说哪几格）、索引摘要一句、词汇表的状态行那一条跟着改

## Comments

### 读数（先红 → 再绿，同一台机，-j 3）

1. 旧产品上先红（判据先改，产品未改）：
   `mise run test --pattern 'test_126_*|test_203_*|test_210_*' --no-build -j 3`
   -> `build/test-results/20261025T110358Z-pattern-j3.txt`：`cases=25 passed=20 failed=5`。
   红里点名的原文要点：
   - `test_126_the_account_and_the_front_end_record.TheTwoAccountsTest.test_the_status_bar_can_be_read_for_the_most_recent_thing`：
     `'candidate_poses=' not found in 'session:undo_depth=1 undo_cursor=1 physics=off preview=export'`。
   - `test_203_a_drag_moves_the_selected_group.ADragMovesTheSelectedGroup.test_H_the_status_line_says_how_many_candidate_poses_are_held`：
     `before the drag: the status line reads candidate_poses=None, expected 0`；`one dragged bone before the Return: ... expected 1: 'session:undo_depth=0 undo_cursor=0 physics=off preview=export; this drag moved 1 bone; 1 bone holds a candidate pose that waits to be keyed: Return writes it, Esc drops it'`；
     `three dragged bones before the Return: ... expected 3: '... ; this drag moved 3 bones; 3 bones hold candidate poses that waits to be keyed: Return writes it, Esc drops it'`；
     `after the Return wrote the keys: ... expected 0`。
   - `test_210_the_status_line_and_the_star.TheStarFollowsTheSavePointTest.test_a_held_candidate_is_not_an_edit`：
     `the candidate_poses cell reads None while gesture_bones holds ['支点']`。
   - `test_210...TheStatusLineSaysFiveCellsTest.test_a_successful_line_names_exactly_the_five_cells`：
     `op #11 prints ['undo_depth', 'undo_cursor', 'physics', 'preview'] where the status line says only ['undo_depth', 'undo_cursor', 'physics', 'preview', 'candidate_poses']`。
   - `test_210...TheStatusLineSaysFiveCellsTest.test_the_five_cells_follow_the_session`：
     `the candidate_poses cell went None -> None over one drag frame while no key was written`。
2. `mise run build`：绿（`[OK] ... build/mmdm.exe`；`compiler cache: 72 requests: 3 hit / 69 miss (4.2%)`）。
3. 同一串再跑：
   `mise run test --pattern 'test_60_*|test_65_*|test_126_*|test_201_*|test_203_*|test_210_*' --no-build -j 3`
   -> `build/test-results/20261025T111725Z-pattern-j3.txt`：`cases=66 passed=66 failed=0` => green。
   邻近模块另跑一趟（机读状态与状态行的那几个读者）：
   `mise run test --pattern 'test_60_*|test_63_*|test_65_*|test_67_*|test_71_*|test_92_*|test_112_*|test_123_*|test_130_*|test_153_*|test_180_*|test_201_*' --no-build -j 3`
   -> `build/test-results/20261025T111232Z-pattern-j3.txt`：`cases=196 passed=196 failed=0` => green。

### 产品读数

- 五格：`undo_depth undo_cursor physics preview candidate_poses`。`candidate_poses` 是整数，0 = 没有候选，1 / 3 = 此刻握着候选的骨数；它先出现在会话状态文本里，状态行按格名挑出来。
- 旧产品在释放那一步的状态行原文：`session:undo_depth=0 undo_cursor=0 physics=off preview=export; this drag moved 1 bone; 1 bone holds a candidate pose that waits to be keyed: Return writes it, Esc drops it`。
- 新产品同一步：`session:undo_depth=0 undo_cursor=0 physics=off preview=export candidate_poses=1`；拖三根那步 `candidate_poses=3`；回车之后 `candidate_poses=0`；Esc 之后回到 0。
- `this drag moved N bones` 仍留在动作结果的 `product_summary` 里（`app_session_edit.cpp`），但状态行不再接 `product_summary`，所以它不进状态行；候选那句散文在 `AppSession::finish` 里不再拼。
- 机读状态（`state` 算子 / 探针的 `state=`）也多了 `candidate_poses`，与 `gesture_bones` 同一个事实的两个读数。

### 按设计改了的既有判据（点名）

- `tests/test_126_the_account_and_the_front_end_record.py`：`STATUS_CELLS` 从四格加到五格（加 `candidate_poses`）。不是弱化：原来逐格判“状态行那一格 == `[STEP]` 的 `state_fields` 那一格”，现在第五格照同一条规矩判，仍然逐格相等；期望值仍来自产品自己的另一条读数。
- `tests/test_201_the_candidate_waits_for_the_return.py::test_B`（票 04）：原来判状态行里有 `Return` / `Esc` / `1 bone` 那一句散文；那句散文按这一票退出状态行，改为判 `candidate_poses=1` 在场、切模型清空之后 `candidate_poses=0`、整串状态行里没有候选/拖拽散文。正控（`=1`）与反控（`=0`、散文为零）都还在，没有改成什么都不判。
- `tests/test_203_a_drag_moves_the_selected_group.py::test_H`（票 04）：原来判状态行里有 `this drag moved 1/3 bones`；改为按脚本位置判 `candidate_poses` 的 0 / 1 / 0 / 3 / 0 五个读数，并逐条状态行判两句散文不在；另加 `[STEP]` 日志行里那三句片段不在。反证是坏读数（三根那步填 1、某一臂接上散文、日志行接上散文）与空读数都必须红。同一模块的 A/B/C/E/F/G 顺带把机读 `candidate_poses` 与 `gesture_bones` 对齐（拖三根 = 3、拖一根 = 1、回车 / 切模型 = 0；物理骨那两臂不拖 = 0；IK 那两臂握着 = 2、拒绝后仍 = 2、拿掉链头写下去之后 = 0）。
- `tests/test_210_the_status_line_and_the_star.py`（票 09）：`STATUS_CELLS` 四格改五格；`test_the_five_cells_follow_the_session` 加 `candidate_poses 0 -> 1`；`test_a_held_candidate_is_not_an_edit` 加机读 `candidate_poses == len(gesture_bones)`；新增 `test_neither_sentence_is_in_the_status_line`（整串状态行逐句找两句散文，带坏读数反证）。
- `tests/test_60_file_actions.py` / `tests/test_65_physics_in_the_window.py`：复查过，只判 `session:` 前缀与 `physics=on`，五格里仍有 physics，未改也不该改。

### 判不了什么

- 动作结果的 `product_summary` 这一格没有打印出来的读数（探针不印它，状态行这一批之后也不读它），所以“它里面还有没有拼候选那句散文”判不了；判得到的是 `[STEP]` 那一行日志与状态行。产品侧已把 `AppSession::finish` 里拼那一句的代码删掉。
- 后加的日志行那一臂在旧产品上本来就是绿的（那一句从来没有进过日志行），它的反证是坏读数（把那一句写进一条 `[STEP]` 行）；`candidate_poses` 的计数臂在旧产品上按 `None` 必然红，红读数里的同形点名见上（test_210 的 `reads None while gesture_bones holds ['支点']`）。
- 状态行那一行是不是真的画在屏幕上（离屏那条路没有屏幕）：判的是窗口自己的 QLabel 文本（`[STATUS]` 的 statusbar）。
- 没跑 `--tier full` / `--tier self-test` / `mise run pack`（按这一批的规矩由集成方收尾）。

### 其他

- `mmdm.api` 未动：新格是会话状态的一份增量，版本号由批末统一升。
- 没有新起窗口的模块：`tests/window_ledger.py` 不动（test_201 / test_203 / test_210 的预算不变）。
- 本票的文件在基于 main 的工作树里不存在（main 上 `.scratch/gui-editing-followup/` 是未跟踪的），所以这次提交带上了本票这一份；`spec.md` 仍留在 main 上，没有复制进这次提交。
