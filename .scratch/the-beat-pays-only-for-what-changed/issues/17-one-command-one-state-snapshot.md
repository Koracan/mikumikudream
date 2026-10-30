# 17: 一条命令只算一次会话状态

**What to build:** 会话状态按版本号命中，每个写点推进同一个版本号；面板、标题、状态行读同一份。今天一条命令里状态被连要两次，形态下标每次还被算两遍。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [ ] 一条 doing 命令（控制端口 `edit_pose`）的 `state_and_log.calls` 降到 1（起点是 10，见下面“主控改的票面一处”）。
- [ ] 答案里那几格与改前逐字相同：选中骨与选中形态、脏位、账行数、帧、预览档、undo 深度与游标、当前模型。
- [ ] 保存点与账行数进键：改保存点或写一行账之后，下一次状态必须是新值。
- [ ] 反证：注入"不推进版本"，第二次取状态拿到旧值那一臂必红。

## 判不了什么

只判命令路径，不判窗口里"面板各要一次"是否真的消失（那要 GUI 侧计数）。不判装配与 GPU 侧。

## Report

分支 bp-front2（基线 0129cdb3），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 第 1 条，一条 doing 命令只算一次会话状态。做法：`AppSession::state()` 变成"按版本命中"的取快照入口。
   - 值的算法原样搬进 `AppSession::make_the_state()`：一格都没改（形态那两格见第 5 条）。
   - `AppSession::the_state_stamp()` 说清这份快照由哪几个号做出来，每一格都是它那个主人已有的版本号：
     `session_generation_` / `save_point_edit_version_` / `account_.size()` / `session_ != nullptr`（会话自己那四格），
     `scene().models.size()` / `edit_version()` / `session_sequence()` / `gesture_version()` / `display_frame()` /
     `world_frame()` / `world_results_are_stale()` / `undo_depth()` / `undo_cursor()`（会话那九格），
     `gizmo_.has_session()` / `gizmo_.model_index()` / `selection().bones` / `selection().morphs`（选择那四格），
     `preview_` / `render_device_` / `project_path_`。没有新立第二个计数器：每一格本来就只有一个推进点。
   - `the_held_state_still_answers()` 逐格比；命中就直接交上一份；未命中才开 `PhaseTimer(Phase::StateAndLog)` 算一次。
     于是相位记账这一格的含义是"算了几份快照"：一份版本算一次，读多少次都一样。
   - `finish()` 里原来两处 `state()`（计时之外一处、计时之内一处）收成一处，`PhaseTimer` 也不再在 `finish` 那一层记一次。
     答案里那一份与 log 行那一份是同一份快照；唯一差的那一格是这次调用自己写下的那一行账 —— log 行按改前的样子
     写"写之前有几行"，答案按改前的样子写"写之后有几行"，所以 `note_the_account_line_this_call_wrote()` 把快照上
     那一格跟着挪一格，而不是再算一份（挪与算是同一件事：这一格只读 `account_.size()` 一处）。
   - 读数：不开窗口的宿主上，一条 `edit_pose` 命令的 `state_and_log.calls` 从 10 降到 1；一次 `state` 读从 7 降到 0
     （第四节有逐条的表）。
   - 票面这一句与现场不符，记在这里不改票面：票面写"从 2 降到 1"。2 是 `finish` 里那两次计时的数，`state()` 自己
     那一处计时（原来每调一次记一格）没有算进去；改前一条 doing 命令实测是 10 格（八次 `state()` 加 finish 那两格），
     改后是 1。方向与目标都对，起点那个数不对。
2. 第 2 条，答案里那几格与改前逐字相同。证据两处：
   - 同一串 21 条命令（开门、选骨、编辑、切帧、撤销、存盘、点形态行、切预览档、连读两次、state+切帧+state）
     在改前与改后的两枚 exe 上各跑一遍，逐条比 `ok` / `refused` / log 行 / `state` 那一份：21 步 0 处不同
     （第四节的表）。这一串点到的正是票面点名的那几格：选中骨与选中形态、脏位、账行数、帧、预览档、undo 深度与游标、当前模型。
   - 判据侧：`test_330` 里判"那几格是资产与命令给的那几个值"的那一条，在改前的产品上就是绿的（RED-A 那一跑
     12 条里有 6 条绿，它是其中一条），改后仍绿。也就是说它判的不是"这一票做了什么"，正是"什么都没变"。
3. 第 3 条，保存点与账行数进键。`account_lines` = `account_.size()`、`save_point` = `save_point_edit_version_` 都在戳里；
   它们的两处写点（`finish()` 落一行账、存盘那道门里 `save_point_edit_version_ = session_->edit_version()`）之后，
   下一次 `state()` 拿到的就是新的一份。判据是 `test_331` 的前两条（第二次连续存盘那一枪：除那一行账之外没有任何一格移动）。
4. 第 4 条，反证。产品级注入 `$MMDM_STATE_VERSION_STUCK_ON_WRITES=1`：账行数与保存点这两个写点不再动版本号
   （其余每一格照旧），产品自己在第一次用到它时打一行 `[WARN] ... TEST INJECTION ...`。注入之后 `test_331` 的
   第三条必红并点名判什么 / 期望什么 / 实际拿到什么（原话在第三节），控制臂同一份判据是绿的（否则这一枪空转）；
   两臂的其余每一格逐字相同（`[T331] E`）。
5. 票面 What to build 的第二件事：形态下标每次算两遍。`make_the_state()` 里原来 `selected_morph_names()`（它自己
   又走一遍形态表）与 `selected_morph_indices()` 各走一遍；现在先算下标、再由 `the_morph_names_of(indices)` 按下标取名字，
   一次状态只走一遍形态表。值不变（同一次状态里 `selected_morphs` 还是那几个名字、`selected_morph` 还是最后一个；
   `test_330` 的第三组与第四节那 21 步都读这一格）。
6. 一处产品自述跟着改了：`src/control/control_port_declaration.cpp` 里 `state_and_log` 那一格的话补了一句
   "一份版本只做一次快照，找到已经做好的那一份时这一格不付钱"。这一格的含义确实窄了（一次读不再记一格），
   那句自述是产品对它的唯一一处说法，留着旧话就是一份过期的副本。
7. 判据三支，号段 330–332：
   - `tests/test_330_one_command_one_state.py`（4 条）：一条 doing 命令只算一次；写完之后立刻读一次长 0 且那几格相同；
     那几格与资产（`inspect` 读同一份 pmx）和下的命令对得上；改答案里的值必红。
   - `tests/test_331_the_writes_are_in_the_key.py`（5 条）：账行数与保存点各进键；注入两臂必红；两臂其余格逐字相同；
     注入那一行在产品自报里。这个模块起两个窗口（两臂各一个），所以它照既有规矩在 `tests/window_ledger.py` 里
     登记了一笔预算（2）与一条"为什么留在有窗口的宿主上"的理由（注入那一行只有窗口程序的 stderr 读得到；
     不开窗口的宿主把会话跑在一个分离的进程里，它的 stderr 没有人读）。
   - `tests/test_332_one_snapshot_per_version.py`（3 条）：读一份版本不付钱；七种写点各推进一次、各算一次快照、
     答案里那一格是新值；改答案里的值必红。

写下的注释（三处，理由）：

- `src/session/app_session.h`（`AppStateStamp` 那一段）：说清这份快照由哪几个号做出来、以及为什么不另立第二个计数器。
  这两件事读代码只能看出"往戳里抄了哪几个值"，看不出"为什么就是这几个"。
- `src/session/app_session.h`（`note_the_account_line_this_call_wrote`）：说清为什么这一格是就地挪而不是重算
  （log 行写"写之前"、答案写"写之后"，两个值都是改前的样子）。没有这一句，那一行看起来像在改缓存。
- `src/session/app_session.cpp`（注入那一格）：说明它冻的是什么、其余每一格不变。这一族注入每一处都有这样一句。

### 二、改判据的清单与理由

- 没有改形任何一条既有判据，也没有删任何一条。这一片（相位账、会话状态那几格、选择与形态行、窗口缝）的既有
  消费者都在原来的格子上判，全绿：`test_102` / `test_109` / `test_114` / `test_115*` / `test_124` / `test_126` /
  `test_127` / `test_129` / `test_133` / `test_134` / `test_153` / `test_180` / `test_183` / `test_185` / `test_190` /
  `test_202` / `test_264`（读数在第四节）。
- 有一处读数含义变了，必须点名：`state_and_log` 原来是"每读一次会话状态记一格"，现在是"每算一份快照记一格"。
  今天没有任何判据钉着它的数（`test_102` 与 `test_109` 只按名字读那九格，判形状不判值），所以没有一条要改；
  这一格的第一个读者就是这一票的 `test_330` / `test_332`。同一提交里把产品对它的那句自述补齐了（上一节第 6 条）。
- `test_102` 里"两格窗口相位与未命名带"那条算术仍然是绿的：它判的是那两格 ms 与未命名带的关系，与这一格无关
  （这一票让 `state_and_log` 的 ms 变小，未命名带跟着变大，那条算术按定义仍成立）。

### 三、反证那一枪的原始红输出

RED-A（改前的产品：同一批三支判据在它上面）—— 12 条里 6 红 6 绿；红的是三条"只算一次"的判据，绿的是
"那几格还是原来那几个值"的那几条（第 2 条的证据）：

    [FAIL] test_330...test_one_doing_command_charges_the_state_once: ... one edit_pose command: state_and_log ran 10
           time(s) inside one doing command; this command computes the session state once and hands that one snapshot
           to its accounting line and to its answer (expected 1, got 10)
    [FAIL] test_330...test_the_reading_after_a_write_pays_for_no_second_snapshot: a state read after the save: the
           read charged state_and_log 7 time(s); the snapshot the command before it made is still the one this
           version answers with (expected 0, got 7)
    [FAIL] test_331...test_the_injection_leaves_the_two_writes_out_of_the_version: AssertionError: [] is not true :
           an accounting line that does not move the version is still judged as one more accounting line
    [FAIL] test_331...test_the_product_says_the_injection_is_on: AssertionError:
           'MMDM_STATE_VERSION_STUCK_ON_WRITES' not found in '[WARN] the host asked for the renderer ...'
    [FAIL] test_332...test_a_read_moves_nothing_and_pays_for_nothing: a second state read: state_and_log ran 7
           time(s) inside a read that moved nothing; the snapshot the version already has is the one it answers with
           (expected 0, got 7)
    [FAIL] test_332...test_every_write_point_moves_the_version_once: a set_preview command: state_and_log ran 10
           time(s) inside one command that moved one version; one version is one snapshot (expected 1, got 10)
    counts: cases=12 passed=6 failed=6 errored=0 skipped=0 unknown=0 => not green
    （改前那一枚：build/test-results/20261030T055420Z-pattern-j3.txt，exe_sha256=52a89b95...b3793）

RED-B（产品级注入 `$MMDM_STATE_VERSION_STUCK_ON_WRITES=1`：账行数与保存点不再动版本号）。产品自己那一行（stderr，第一次用到时一次）：

    [WARN] $MMDM_STATE_VERSION_STUCK_ON_WRITES=1 is injected: this is a TEST INJECTION (the counter-proof of 'an
    accounting line and the save point are part of what the state is made from'), not a normal path - those two
    writes leave the version where it was, so every read after them answers with the snapshot from before them.

同一份判据在注入臂上的两处红（判什么 / 期望什么 / 实际拿到什么）：

    the injected run: one doing command moved account_lines 5 -> 5; it writes exactly one accounting line, and the
    state it hands to its own answer is the one that has it (expected 6, got 5)

    the injected run: after saving, the state's dirty cell reads True where this reading expects false: the save
    point is part of what the state is made from, so the next state is the new one (expected false, got True)

同一份判据在不注入的那一臂是绿的（`[T331] A` / `[T331] B`），所以红的不是判据本身；两臂的其余每一格逐字相同
（`[T331] E: 10 point(s) identical in both arms once account_lines and dirty are left out`）。

### 四、关键读数与验收读数（这一趟真跑的）

一条命令 / 一次读的 `state_and_log.calls`（不开窗口的宿主，控制端口；同一串命令先后跑在改前与改后的 exe 上）：

    door                    20 ->   5        select-morph-0           11 ->   1
    select_bone-0           10 ->   1        state-6                   7 ->   0
    state-1                  7 ->   0        select-model-row         10 ->   1
    edit_pose-py            10 ->   1        state-7                   7 ->   0
    state-2                  7 ->   0        set-preview-real-time    10 ->   1
    set_frame-5             10 ->   1        state-8                   7 ->   0
    edit_pose-rz            10 ->   1        state-frame-state        14 ->   1
    undo                    10 ->   1
    save_project            10 ->   1

同一条串上逐条比 `ok` / `refused` / log 行 / 答案里那份 state：21 步 0 处不同
（改前 exe_sha256=52a89b95...b3793，改后 exe_sha256=16a10b1b...71c880）。

判据自己的读数（原样行）：

    [T330] A: one edit_pose command charged state_and_log 1 time(s) (every other phase: {'evaluation_replay': 2,
              'outline_and_live_range': 2, 'state_and_log': 1})
    [T330] B: three reads after a write charged state_and_log [0, 0, 0] and carried the same cells as the answers
              they follow
    [T330] C: bone '操作中心' / morph 'まばたき' / frame 5 / preview 'real-time' / dirty False -> True -> False /
              undo 2 -> 1 / account 4 -> 11
    [T331] A: account_lines read 3 / select 4 / read 4 / edit 5 / save 6 / save again 7
    [T331] B: dirty edit True -> save False -> read False / edit True -> save False -> read False
    [T331] C: injected account_lines 5 -> 5 -> ...
    [T331] D: injected dirty edit True -> save True -> ...
    [T331] E: 10 point(s) identical in both arms once account_lines and dirty are left out
    [T332] A: two reads of one version charged state_and_log 0 and 0
    [T332] B: set_frame command=1, select_bone command=1, morph row=1, edit_pose command=1, undo command=1,
              save_project command=1, set_preview command=1
    [T332] C: frame 11 / bone 'センター' / morph 'まばたき' / dirty True -> False / undo cursor 1 / preview 'real-time'

验收命令与读数：

- `CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build` -> `[OK] build/mmdm.exe`
  （`exe_sha256=16a10b1be7ddee92204c45413e0752188b5e9d25fd7f36502729d7150a71c880`，下面所有判据都跑在这一枚上）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_330*|test_331*|test_332*|test_102*|test_109*|test_126*|test_127*|test_183*|test_185*|test_153*|test_190*|test_202*|test_264*|test_124*|test_129*|test_114*|test_115*|test_108*|test_118*|test_133*|test_134*|test_180*'`
  （三支新判据加这一片读数面的全部既有消费者）-> `counts: cases=156 passed=156 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T100944Z-pattern-j3.txt`）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_331*'`（登记预算之后又跑一遍）
  -> `cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green`，`[MODULE] ... window_cold_starts=2 window_cold_start_budget=2`
  （`build/test-results/20261030T101347Z-pattern-j3.txt`）。
- `mise run test --tier self-test --no-build -j 3 --pattern 'test_run_all*'`（这一票改了测试机器的两张登记表）
  -> `cases=149 passed=149 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `mise run lint` -> `[lint] $ python scripts/lint/source_hygiene.py --all`，一条命中也没有。
- `mise exec -- clang-format --dry-run --Werror`（改过的四个 .cpp/.h）-> 一句也不说。
- 先红后绿走了两遍：改前那一枚（`git stash push -- src` 之后重建）上三支判据 6 红 6 绿（RED-A）；
  `git stash pop` 加 `touch` 源文件、重建之后转绿（上面那条 156 的计数）。

### 五、留了什么旧账与判不了什么

- 键是人工列举的（这一票最大的一处结构性风险）：`AppStateStamp` 那二十来格是"AppState 的每一格都读得出它的来源
  推进哪个号"这件事的一次抄写。以后往 `AppState` 加一格、而它的来源没有进戳，那一格就会陈旧，而今天没有判据抓得住
  "漏了一个写点"——判据只抓得住它点名的那几个（这一票点的是账行数与保存点，另有七种写点各一条）。给后来的人：
  加一格 `AppState` 时先问"它的来源推进哪个号"，把那个号抄进 `the_state_stamp()`。这不是第二个计数器
  （每一格仍是它主人那一个号），但它是"一份清单"。
- 账行数那一格是"就地挪一格"而不是重算：这是这份快照里唯一一个写完之后就地动的格。它成立的前提是"状态里只有
  `account_lines` 读会话的账本"——`make_the_state()` 里读 `account_` 的只有那一处，这两处要在同一次改动里看。
- `state_and_log` 的 ms 不再与"一条命令的收尾"对齐：一条读命令现在 0 格 0 ms，一条 doing 命令是"算那一份快照"的钱。
  要判"一条命令的收尾花多少"就没有这一格可读了（那要另立一格）。
- 不判窗口里"面板、标题、状态行各要一次"是否真的消失（票面"判不了什么"那一条）：这一票让它们读到同一份，
  但 GUI 侧到底读了几次一格也没有；真窗口那一路只有 `test_331` 的两臂与既有的 `test_102` / `test_185` 覆盖。
- 不判装配与 GPU 侧；不判墙钟（这一票一格钟都不取、不 sleep）。
- 不判"以后新加的写点也进键"，见第一条。
- 没有改 `docs/`、没有写 ADR、没有勾 `checklist.md`、没有动别的票、没有碰 `.scratch/performance/` 那两份依据。


## 主控改的票面一处（随 17 落地）

原第 1 条写“从 2 降到 1”。那个 2 只数了 `finish()` 里那两次计时，没算 `state()` 自己那一处计时（它原来每被调一次就记一格）：
一条 `edit_pose` 的起点实测是 10（八次 `state()` + `finish` 两格），改后 1。判据按实测判，票面按实测改：
其余三条与 What to build 的意图不变。

### 六、随整档抓到的回退（已在同一分支修好）

主控在主检出跑整档快档（`20261030T141046Z-fast-j14`）时，这一票的判据抓到一个真回退：`test_264` 的
`test_a_write_that_bypasses_the_seam_is_named` 红在 `KEYS after` 读到 `[[]]`、期望 `[[0]]`。
这正是上面第五节点名的那个风险第一次发生：**有一条门只改数据、不走推进点**。

根因（与票 18 的行模型记忆化一起暴露）：`src/session/edit_seam.cpp` 里"绕开写回缝"那四条路
（骨写 / 形态写 / 骨 restore / 形态 restore）把数据直接写进 Motion，然后 `outcome.ok = false`（这是那一条
判据要的：答案必须点名 bypassed），而调用方看到"被拒"就照旧不去 `refresh_after_edit` —— 于是那一笔
**改了编辑数据，编辑数据版本却没动**。改前每次现算读数看不出来；按版本命中的读者（这一票的会话状态、
票 18 的行模型）就交出了写之前的那一份。

修法：`edit_seam.cpp` 里加一个帮手 `the_bypassed_write_moves_the_edit_version(TimelineSession &, model)`，
它只调 `note_edit_data_may_have_changed(model)`（编辑数据版本那唯一一处推进点），在四条绕过路径的
`if (outcome.bypassed)` 里各叫一次。不动的东西：答案仍是 `ok=0` 且点名 bypassed；撤销栈一格不涨
（这一支本来就不建 `EditGesture`、不碰 journal）；不给 `note_the_edit` 写那一条 touch —— 那一格是
"这一次 refresh 该问物理哪一根骨"，而绕过的这一笔后面没有 refresh，留在那儿会被下一次 refresh 误认领。

- 没有改任何既有判据（`test_264` 一个字都没动），也没有新立判据：`test_264` / `test_257` / `test_33` 本来就在判这件事。
- 原始红（改前的产品，本工作树复现，`git stash` 之后重建）：`AssertionError: Lists differ: [[]] != [[0]]`
  （`tests/test_264_...py`, line 678，与整档同一处）。
- 转绿：`--pattern 'test_264*|test_330*|test_331*|test_332*|test_355*|test_356*|test_102*|test_109*|test_121*|test_122*|test_119*'`
  -> `cases=54 passed=54 failed=0 errored=0 skipped=0 unknown=0 => green`
  （`build/test-results/20261030T142433Z-pattern-j3.txt`，exe-sha256=e42b9ae0...f902）。
- 一处副产物：在 gizmo 那条路上，一次绕过写会让版本号走两格（这一处加完，`fill_range_after_edit` 那一处
  refresh 还会再走一格）。版本号只被按"变没变 / 单调"读，没有判据钉它的确切步数。
- 仍未做的（与第五节点名的旧账同一条）：绕过那一支只推进版本，不重算 live range、不把世界标成陈旧 ——
  这些派生量仍只由真正的 refresh 推。这一支是反证门，不是真编辑路；若哪天它被扶成真路，那些也必须跟着做。
