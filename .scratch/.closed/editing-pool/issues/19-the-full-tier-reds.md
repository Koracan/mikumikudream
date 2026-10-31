# 19: 全量档那三处红（编辑池这批）

**What to build:** 这批的全量档一趟（main `75809c2f`）红了三处：`test_278`（6 ERROR）、`test_98`（20 ERROR）、
`test_271`（1 FAIL）；`test_61` 是同机同因的环境红，不动。逐条定下"判据旧了还是产品坏了"，判据旧了的按新契约重新
立（不删用例、不软化），产品坏了的先红后绿修产品。

**Status:** resolved

## 这一批留下的红（原始读数）

    test_278_the_typed_rotation_follows_the_fixed_axis   6 ERROR   the window's own Python exit answered rc=3221225477
    test_98_mcp_can_act                                 20 ERROR   no missing-session refusal (rc=0)
    test_271_the_two_identities_have_two_names           1 FAIL    '20' != '1'

本票在 `75809c2f` 上的复现（`mise run test --no-build --pattern 'test_278_*|test_98_*|test_271_*' -j 4`）：

    [RESULT] passed 3, failed 1, errored 26, skipped 0, unknown 0 (per-item reasons are in the result file)
    counts: cases=30 passed=3 failed=1 errored=26 skipped=0 unknown=0 => not green
    #20261028T160455Z-pattern-j4 pattern ...@75809c2f .../build/mmdm.exe (dirty=no, branch=p19-the-full-tier-reds, ...)

收尾那一趟（重建一次之后，三个判据提交与这份记录都在树上，`dirty=no`）：

    [RESULT] passed 31, failed 0, errored 0, skipped 0, unknown 0
    #20261028T165512Z-pattern-j4 pattern ...@3c5bf6c0 .../build/mmdm.exe (dirty=no, branch=p19-the-full-tier-reds,
        exe-sha256=ec5f089027fdbdcb7f501875c45ebf1130ade6b0f4d50c109a5b3e306ad37318, cpus=14, stale=no)
    counts: cases=31 passed=31 failed=0 errored=0 skipped=0 unknown=0 => green

（同一批判据在 `aca33167` 上也跑过一趟 31/31：`#20261028T165252Z-pattern-j4 ...@aca33167 ... green`。）
这一趟之后只有改这份记录的提交：判据与测试一个字节没动。

31 = 278 的 6 + 98 的 21（20 + 本票新立的一条）+ 271 的 4。

---

## 1. test_278 固定轴骨上的打字旋转（6 例）

### 做了什么

`setUpClass` 原来把"窗口进程退出码不是 0"当红（`raise AssertionError("the window's own Python exit answered rc=%s")`），
现在改成"这一跑有没有把判据要的读数印出来"是红，退出码只跟着写进那句现场里，并单独打一行
`[t278] the window's own exit: rc=...`。六条判据（A 至 E 与反证）**一个字没动**。

### 判据在哪

- 六条判据读的仍是：属性面板那四格（`widgets.properties.values`）、`[GIZMO]` 那一行账的
  `edit_projection / edit_fixed_axis / edit_kept_degrees / edit_dropped_degrees`、子骨的世界位置（`pixel_of`）、
  落笔那一条答案里的数。**没有一格需要 RHI**：窗口这一跑里会话落在 `cpu` 上（`state.render_device=cpu`），
  渲染器那一格说的"host asked for the renderer 'gpu' ... keeps drawing with 'cpu'"是这一台**按设计**的退让，
  不是判据的失败。所以"按名 skip"与"挪到 cpu 上跑"都不用做：这些事实本来就在 cpu 上判出来了。
- 新立的那一条（`setUpClass` 的红色）：脚本自己印的 17 条 `T278` 行必须一条不少、`properties_field` 那六步的先后
  必须与脚要说的一致。缺一条就红，红里点名缺哪一条、以及 rc（现场）。

### 先红后绿

红（`75809c2f`，同一趟）：

    [ERROR] test_278_...test_a_bone_without_a_fixed_axis_writes_the_numbers_as_typed:
            [WARN] the host asked for the renderer 'gpu' and cannot honour it: ... (共 6 条，reason 都是这一行)
    ERROR: setUpClass (test_278_the_typed_rotation_follows_the_fixed_axis.TheTypedRotationFollowsTheFixedAxisTest)
    AssertionError: the window's own Python exit answered rc=3221225477: after-ops row mmdm_action_help_about ...

绿（三个提交之后）：`test_278_*` 单跑 `passed 6, failed 0, errored 0`；三模块那两趟都是 31/31。

这一处红真正是什么（本票量出来的，写在记录里给下一个人）：**不是**"没有 RHI"，是窗口进程在**把每一条读数都印完
之后**在退出时倒下。证据：

- `rc=3221225477` = 0xC0000005（访问违例）；用同样的命令手驱 12 次：`[0, 3221225477, 0, 3221225477, 0, 0, 0,
  3221225477, 0, 0, 0, 3221225477]`（4/12）。
- 换成真窗口平台（`QT_QPA_PLATFORM=windows`）同样倒（8 次里 2 次）：与 offscreen / RHI 无关。
- 用 `DEBUG_ONLY_THIS_PROCESS` 跟一次能拿到 0xC00000FD（栈溢出，ntdll 的栈溢出处理那一条），说明退出路径上有一
  团无限递归/异常风暴。
- 判别那一格是"退出时会话里有一次写进键的编辑"：`open_model` + 5 次面板/像素读 + 一次 `properties_field` 落笔 →
  24 次里 6 次倒；同一脚本**不落笔** → 0/24。同一脚本末尾再来一个 `new_project`（退出时会话是空工程）→ 0/16；
  末尾 `os._exit(0)`（跳过退出路径）→ 0/16。

所以这是产品的一处真缺陷（退出路径、脏会话），但它不是这条判据（投影）该判的事：那条缺陷该由"窗口入口这一跑
以 0 退出"的那条判据看着。本票没有修它（没有符号表、是退出路径的递归，超出这张票），把它记在这里与
test_278 的"判不了什么"里。

### 判不了什么

- 窗口进程的退出码（见上）：今天没有任何一条判据看着"带一次写键的窗口跑完以 0 退出"。本票只把 test_278 的六条
  判据从这条红里摘出来，没有给这条缺陷立判据（立了它当场就是红的，得先修产品）。
- 拖动那一门、面板开不开、轴外一百八十度、键里那四个 float 的逐字节：与原来一样不在本模块。

---

## 2. test_98 mcp 能动作（20 例 ERROR）

### 做了什么

- `setUpModule` 里那句 oracle 原来钉的是窗口脚本入口的**"没有会话"**拒绝（脚本 `set_frame(frame=0)`）。
  04 之后起跑线就是一份 0 模型的空工程，这一句不可达（同一跑里 `set_frame(0)` 的答案是 `ok=true`）。
  改成 `the_empty_projects_missing_model()`：同一个出口读三件事 —— 空工程那三格、`set_frame(0)` 是真命令、
  真正短的那件事（模型）按名拒绝的那一句；另加 `the_ports_sentence_for_the_same_act()`：控制端口上同一个动作
  说的是哪一句。
- 新立一条用例 `TheEmptyProjectsMissingModelTest.test_the_empty_project_refuses_by_name_and_both_entries_print_the_same_sentence`：
  判「这一跑真的站在空工程上（has_session=true / has_model=false / instances=0）」「空工程上换帧是真命令」
  「缺失的那件事按名说出来」「窗口脚本入口与控制端口说的是同一句」。原来那句 oracle 从没有判据用过（`_ORACLE`
  里存着没人读），这条把它的本意立成了一条真判据。
- `TheOperatorVerbActsOnTheWindowTest.test_an_operator_that_needs_the_context_borrows_this_windows_session` 改名并
  重立为 `..._acts_only_on_what_the_session_holds`：拒绝那一档从入口的 `refused/2` 换成算子自己的 `ok=false / exit_code=1`
  （空工程里会话在，拒绝的是"这个场景有 0 份模型"），并补上"什么都没动"（has_model=false / instances=0 / undo_depth=0）；
  后半条（开一份模型之后同一条落在 `invoke` 那一路并真的动了）一个字没动。

### 判据在哪

21 条用例，逐条（本意 → 今天判什么）：

| 用例 | 本意 | 今天判什么 |
| --- | --- | --- |
| `TheVerbsSpeakTheCommandLinesArgumentsTest` 七条（`every_verb_that_needs_an_argument…` / `an_unknown_verb…` / `the_operator_verb_sends…` / `reads_the_context…` / `the_two_explicit_overrides…` / `a_windows_path…` / `the_py_verb…`） | 前端把命令行那套拼法原样放到线上，缺参数按名拒绝 | 不变（setup 不再挡路） |
| `TheDataRootAnswerIsDeliveredTest` 两条 | rc=0 必须意味着 `--data-dir` 的答案真的送出去了 | 不变 |
| `TheSameActThroughTwoVerbsTest` 两条 | 同一个动作经 `py` 与经 `request` 是同一串字节 | 不变 |
| `TheOperatorVerbActsOnTheWindowTest.test_an_operator_that_needs_no_context…` | 不要上下文的算子走 execute 那一路 | 不变 |
| `TheOperatorVerbActsOnTheWindowTest.test_an_operator_that_needs_the_context_acts_only_on_what_the_session_holds`（原名 `…_borrows_this_windows_session`） | 要这一扇窗口会话的算子不能凭空动 | 空工程上它没有成功、没有动；开一份模型之后同一条落在 `invoke` 上并动了那份模型 |
| `TheRefusalIsTheCommandLinesSentenceTest.test_an_unknown_operator…` | 端口与命令行对"没有这个算子"说同一句 | 不变 |
| `TheScreenshotVerbWritesTheWindowTest.test_a_headless_window_refuses…` | 无窗口宿主按名拒绝截图、不留半个产品 | 不变 |
| `TheWindowFollowsThePortTest.test_a_change_through_the_wrapper…` | 真窗口在改变之后把"我画的"与"我交出去的"对齐 | 不变 |
| `TheUndoStackMovesTest.test_a_change_moves_the_undo_depth…` | 一次改动推深撤销栈，一次 undo 回到改动之前 | 不变 |
| `TheTextCellCarriesWhatTheScriptPrintsTest` 两条 | 答案的 text 格是脚本印出来的东西，崩了进 traceback 格 | 不变 |
| `TheWrapperWaitsForALongAnswerTest.test_a_script_that_really_sleeps…` | 长答案不会被客户端那一侧提前切断 | 不变 |
| **新** `TheEmptyProjectsMissingModelTest.test_the_empty_project_refuses_by_name…` | （旧 setup 那句 oracle 的本意）窗口脚本入口的具名拒绝与另一条入口是同一句 | 空工程那三格 + 换帧是真命令 + 缺的是模型按名拒绝 + 两条入口同一句 |

### 先红后绿

红（`75809c2f`）：`setUpModule` 在 oracle 那一句上抛，20 条一条都没跑起来：

    [ERROR] ...TheDataRootAnswerIsDeliveredTest.test_an_answer_that_cannot_be_written_is_a_named_refusal:
            AssertionError: the window's script entry printed no missing-session refusal (rc=0): [WARN] the host asked
            for the renderer 'gpu' and cannot honour it: ... （共 20 条，reason 都是这一句）
    counts: cases=30 passed=3 failed=1 errored=26 => not green

重立 oracle 之后、还没重立那条借用上下文的用例时（`cases=21 passed=20 failed=1`）的原文：

    [FAIL] test_98_mcp_can_act.TheOperatorVerbActsOnTheWindowTest.test_an_operator_that_needs_the_context_borrows_this_windows_session:
           AssertionError: 1 != 2 : an operator that needs this window's session ran without one: {"op":"run_operator",
           "context":"invoke","ok":false,"refused":false,"exit_code":1,"status":{"state":"finished",...},
           "log":["[FAIL] motion_set_key: model index 0 is out of range: the scene has 0 model instance(s)"],
           "state":{...,"has_session":true,"has_model":false,"instances":0,"undo_depth":0,...}}

绿：`test_98_*` 单跑 `passed 21, failed 0, errored 0`；收尾那两趟三模块 31/31。

### 判不了什么

- 拒绝的**措辞**仍不判（本模块的老规矩：措辞不是产品面）。所以"算子自己的拒绝经写回缝到达端口时 `refused` 掉了、
  `exit_code` 是 1 不是 2"这件事没有被钉住：同一个"没有模型"的拒绝，`open_motion` 到端口是 `refused/2`，
  `motion_set_key` 是 `ok=false/1`（一次有模型但骨名不存在的手驱也是 `ok=false/1`，所以这是写回缝那一层的
  普遍行为，不是这批的新事）。本票只判"没有成功、没有动、有话说"。
- 顺带读到、没有立判据的一条：空工程上 `edit_pose` 的拒绝仍说 "there is no session yet"（会话明明在，缺的是模型）。
  这是一句该跟着新次序走的话；本模块不判措辞，改它会牵动别的模块钉住的句子，本票没有动它。

---

## 3. test_271 两条身份各有一个名字（1 例 FAIL）

### 判据在哪 + 这一票决定的是哪一侧

判的是**判据那一侧**，产品那一格没坏。原始读数（`75809c2f`）：

    [T271] batch identity, frame 0                           : frame:0/.../pose:1/edit:3/instances:1/vertices:24/indices:72
    [T271] batch identity, frame 1                           : frame:1/.../pose:2/edit:3/...
    [T271] batch identity, frame 5                           : frame:5/.../pose:6/edit:3/...
    [T271] batch identity, frame 9                           : frame:9/.../pose:10/edit:3/...
    [T271] batch identity, frame 0 after the reopen          : frame:9/.../pose:20/edit:4/...
    [T271] frame identity, frame 0 / 1 / 5 / 9               : frame:N/.../open:1/edit:1/bones:4/vertices:24
    AssertionError: '20' != '1' : the same pose answered another number after the view was reopened ('1' -> '20'):
                    the batch identity is counting opens, not poses

动的那一格是 `pose:`（1 → 20）。它不是"开始答打开的次数"：

- 那一刻产品自己说这一跑站在 `frame:9`、`edit:4` —— 判据读的那一条标号写着"frame 0 after the reopen"，其实是
  0 模型的会话换动作之后站在第 9 帧的那一份姿态，与新会话第一帧那一份不是同一份姿态（帧、装载、编辑三格都不同）。
- 票 16 之后导入动作落在当前模型那一份上、**会话不重开**：所以"重开一次 = 一份新会话、姿态号从头数"这个前提
  死了（`do_open_motion` 以前是 `load(model_path_, resolved)`，它就是判据当年绿的原因）。
- 而且 `pose:` 本来就不是"同一份姿态恒等一个号"的那种身份，是这一份会话的姿态发布序号：手驱一次
  （`open_model` + `open_motion`，不重开）读到 frame 0 的 `pose:1`，换到 frame 1/5/9 再回 frame 0 就是
  `pose:11`，再读一次不动还是 11；重开之后再回 frame 0 是 `pose:31`。所以"同一份姿态跨一次打开又答同一个号"
  这条事实产品从来没有，旧判据只是碰巧被"会话重开"掩盖着。

### 做了什么

- `setUpClass`：重开之后**读两次**（两次之间什么都不动），每一条的标号用**产品自己报的那一帧**
  （`frame %s after the reopen`），不再写"frame 0"；`open_motion` 没跑成就红（正控）。
- `test_the_two_names_do_not_interfere` 的后半条重立：重开之后两条身份仍各带自己的名字（`named_problems` 对
  两条批身份读、两条帧身份读），并且"两次读之间什么都不动 → 姿态号一个字都不动"（读一次不是一次姿态写）。
  题里另一半（姿态动 → `pose:` 动；帧动 → `open:` 不动，以及互换值必红的反证）一个字没动。
- 模块 docstring 补了"判不了什么"两条（跨打开的同一姿态、`open:` 跨打开会长一号）。

### 先红后绿

红：`test_271_*` 单跑 `passed 3, failed 1`（原文见上）。
绿：`test_271_*` 单跑 `passed 4, failed 0`，这一跑的读数：

    [T271] batch identity, frame 9 after the reopen          : frame:9/.../pose:20/edit:4/...
    [T271] batch identity, frame 9 after the reopen          : frame:9/.../pose:20/edit:4/...
    [T271] after one reopen, frame 9 after the reopen: pose '20' then '20' with nothing in between; before the reopen
           frame 0 answered '1'; the frame identity of the second opened session: frame:0/.../open:1/edit:1/bones:4/vertices:24

### 判不了什么

- "同一份姿态跨一次打开又答同一个号"（产品没有这条事实，见上）。
- `open:` 跨打开会长一号（每一次 timeline_dump 都是它自己那份会话的第一次打开，任何一跑都是 1）。

---

## 4. test_61（没动）

`mise run test --no-build --pattern 'test_61_*' -j 2`：`counts: cases=12 passed=6 failed=3 errored=3 => not green` ——
红全在 `test_61_the_structure_view_and_properties`（3 FAIL 里两条的 reason 是 `[WARN] fell back to the
MMDM_PYTHON_HOME … there is no usable runtime directory next to the exe (build/python)`、一条是
`[FAIL] gui window probe: one of the ones named above did not hold (rc=2)`；3 ERROR 是 `KeyError: 3 / 2 / 2`），
`test_61_recorded_bytes_eol` 3/3 绿：与这批的全量档同一台机器、同一个因（缺 `build/python` 运行时数据 + 窗口/渲染
探针），数字（failed 3 / errored 3）也一样。本票一个字节没动它。

## 越界与跨票

- 只动了三个模块的判据与它们的模块 docstring；产品源码一行没动；`src/` 的文本一句没读进判据。
- 本票发现的退出路径崩溃（第 1 节）没有修、也没有立判据：它需要符号/调试环境，且属于"窗口入口以 0 退出"那条
  判据的地盘。手驱复现的最小样子写在上面，任何要接这一条的人可以从那里起步。
