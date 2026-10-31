# 19: 编辑摘要按版本记住

**What to build:** 编辑摘要按版本号记忆化，键覆盖让它变化的那几样（时间轴、场景对象、相机、逐模型编辑版本），值一个字都不改。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [ ] 首次点名摘要 = 1 次调用；同一版本再点名 = 0 次。
- [ ] 编辑推进版本之后的下一次点名 = 1 次。
- [ ] 摘要值与改前逐位相同（既有那几条"摘要只在该动时动"的判据语义不改）。
- [ ] 反证：注入关掉记忆化，第一条必红；两臂的值必须逐位相同。

## 判不了什么

不改算法（"只记忆化不改算法"那条在射程外，本票只改算几次）。相机与对象版本的键覆盖面只在既有样机上证明。


## Report

分支 bp-front2（开工前 `git merge main` 一次，之后 HEAD=235fd93e，没有再 merge），本票一次提交：实现 + 判据 + 本报告。

### 一、做了什么（逐条对验收点）

1. 第 1 条，一个版本算一次。`TimelineSession::edit_digest_now()`（`src/session/timeline_digest.cpp`）先取键
   `edit_digest_key()`：那个唯一的编辑版本号 + 场景里的模型数 + 逐模型编辑版本那一串。键与上一份相同、
   且记忆没被注入关掉时直接交出上一份；只有未命中才开 `PhaseTimer(Phase::EditDigest)` 并整份算一次。
   于是 `edit_digest.calls` 的含义从"被点名几次"变成"算了几份"：同一版本第二次点名涨 0。
   读数（无窗口宿主，同一串命令，改前 / 改后）：第二次点名 1 -> 0；第二次编辑之后那一次点名 1 -> 1。
   值的算法一个字节没动：`scene_edit_digest()` 与 `edit_graph_slot()` 的喂法与次序原样，摘要的版本字面量
   （`mmdm.edit-digest.session/1` / `mmdm.edit-digest/2`）也没动 —— 值没变，变的只是"算几次"。
2. 第 2 条，编辑推进版本之后的下一次点名 = 1。编辑走 `refresh_after_edit` -> `recompute_the_range` ->
   `note_edit_data_may_have_changed(model)`（唯一推进点），键变 -> 未命中 -> 算一次。读数 [T341] / [T342]。
3. 第 3 条，值逐位相同。两处证据：
   - 同一枚新 exe 上，注入臂（每一次点名都重算 = 改前的行为）与正常臂交出的值逐位相同（[T343] C）。
   - 改前那一枚 exe 上 `timeline_dump` 交出的 `edit_before_sha256` = `922f2b9c775455baf916d59bb03cfd7d1e3403bca2543fee8f009cc9df41e418`；
     新 exe 上同一趟 dump 还是那一份，会话自己第一次点名也是那一份（[T343] E）。既有的那几条"摘要只在该动时动"
     的判据（`test_15` / `test_16` / `test_17` / `test_33` / `test_40` / `test_121` 的值那三条）语义一字未改，全绿。
4. 第 4 条，键覆盖。逐条写清每一个数从哪儿来（没有新立第二个计数器：两处号都由唯一推进点
   `note_edit_data_may_have_changed()` 动）：
   - 时间轴（`scene_.timeline.fps/start/end`）：写点是 `recompute_the_range`（编辑之后）与 `load_camera_track`
     （镜头轨能把末尾推后）；它进的是 `edit_version_`。判据：把动作换成更短的一份，产品自报的
     `state.end_frame` 从 7191 变到 30，值变了、下一次点名算一次（[T342] "the timeline span"）。
   - 场景对象（`scene_.objects`）：只有工程文件能带进来（`open_project` 那一路，装载时 `open()` 推版本）。
     产品里没有任何一条门创建一个对象，所以这一半判不了，见第五节。
   - 相机（`scene_.camera_keyframes`）：唯一写点 `load_camera_track`。这一处原本不推版本（它只改场景的
     镜头轨与末尾，没走 `note_edit_data_may_have_changed`）—— 记忆化会因此交出陈旧的摘要。这一票在那一处补上
     唯一的推进点（票面之外非改不可的一处，见第五节）。判据：装 `camera-only.vmd` 之后 `end_frame` 一字不差、
     值变了、下一次点名算一次（[T342] "the camera track"）。
   - 逐模型编辑版本（`model_edit_versions_[i]`）：由 `note_edit_data_may_have_changed(model)` 推。判据：
     `edit_pose` 之后产品自报 `model_usage` 那几行里 model 0 的 `edit_version` 从 2 涨到 3，值变了、
     下一次点名算一次（[T342] "an edit"）。
5. 第 5 条，反证。产品级注入 `$MMDM_EDIT_DIGEST_FORGOTTEN=1`：每一次点名都重算（= 把这一票的改动退回去），
   产品自己在第一次用到它时打一行 `[WARN] ... TEST INJECTION ...`（stderr，一次）。
   注入之后 341 那条"同一版本再点名 = 0"必红并点名判什么 / 期望什么 / 实际拿到什么（[T343] B，原话在第三节）；
   两臂的值逐位相同（[T343] C）；注入那一行在产品自报里（`timeline_dump` 的 log 与 stderr，[T343] D）。
6. 产品自述跟着改了两处（与票 17 同一类，都是"这一格的含义窄了，旧话是过期的副本"）：
   - `content_digest` 那一行 `[OK]` 原来写 "computed because this request names it"，命中时那句是假的；
     改成 "named by this request ... and the edit-data scope answers a version this session has already digested
     without computing it again"。`scope=edit_data value=<hex>` 那个形状没动（`test_276` 读的是它）。
   - 控制端口对 `edit_digest` 那一格的自述补一句"一份版本只算一次"。
7. 判据三支，号段 341–343：
   - `tests/test_341_the_edit_digest_is_computed_once_per_version.py`（2 条）：五条括号（首次 1、同版本 0、
     什么都不动 0、编辑 + 首次 1、那一版本再点名 0），两对同版本的括号逐位相同、编辑前后不同；另一条把同一份
     判据喂三份被改过的读数（calls 1、值换掉、编辑前后的值不动）各必红。
   - `tests/test_342_the_edit_digest_key_covers_what_moves_it.py`（2 条）：三扇门（逐模型编辑版本 / 相机 /
     时间轴）各动一处，前置读数（`undo_depth`、`model_usage` 的 `edit_version`、`state.end_frame`）说它真的动了
     那一半，判据是"值变了 + 下一次点名算一次"，最后一次什么都不动再点名 0；另一条喂被改过的读数必红。
   - `tests/test_343_the_edit_digest_memory_holds_the_value.py`（5 条）：控制臂绿、注入臂红（点名那一格与
     期望）、两臂的值逐位相同、注入那一行在产品自报里、dump 的值与两条臂及会话自己第一次点名逐位相同。

写下的注释（四处，理由）：

- `src/session/timeline.h`（`edit_digest_now` 上头，英文）：说清"同一版本只算一次"这件事成立在什么之上
  （值是那两个号做出来的），读代码只能看出"比了一个字符串"，看不出"为什么这个键够"。
- `src/session/timeline.h`（`edit_digest_key()` 声明）：逐个说清键里那几样是从哪个号来的 —— 这是本票唯一的
  一份清单，代码本身只看见两次 `to_string`。
- `src/session/timeline.h`（四个 mutable 成员）：说清那一对（键、值）是放在一起的、以及"记住"这件事是就地存，
  不是第二处真相。
- `src/session/timeline.cpp`（`load_camera_track` 里那一行推进点）：镜头轨与末尾都是编辑数据 —— 这一句说的是
  "为什么这扇门也要推版本"，而读代码只看见它在改 `scene_`。

### 二、改判据的清单与理由

- `test_121`（票面点名的那一条，`test_the_phase_ledger_counts_it_inside_that_bracket_only`）：
  - 原来判什么：那条括号里点名一次编辑数据摘要 = `edit_digest` 涨 1；另一条括号（什么都不动的命令）涨 0。
  - 改成判什么：这一条会话在括号之前已经答过这个版本（前面那两条点名），所以"the digest request"那条括号
    期望 0；另加一条括号"一次编辑 + 它之后那一次点名"，期望 1。三句话的"为什么是这么多次"写进判词
    （`NOTHING_TO_DIGEST` / `ALREADY_ANSWERED` / `FIRST_NAMING`）。
  - 为什么不是弱化：旧判据抓得住"重复算"，抓不住"没记住"——"同一版本第二次点名不付钱"这个形状在它眼里是红的
    （实测见第三节 RED-C：0 次被它判红）。新判据两个形状都判；"普通命令不许顺手算一份"那一半仍由那条 0 的
    括号判着。新加的那条括号用自己的一笔编辑（`BRACKET_EDIT_VALUE = 3.25`），与后面 `EDIT_VALUE` 那一笔
    （`test_one_changed_byte_changes_every_scope` 的编辑）不同，否则"编辑推不动值"会把那条判红。
- `test_119`（票面没点名，但它是这一格读数的消费者：它读 `edit_digest` 的 calls）：
  - 原来判什么：一次编辑那一括号里两次点名（编辑前后各一次）= 恰好算 2 次。
  - 改成判什么：一次点名最多算一次、至少算一次（1..2）；另加一条整臂的账 —— 这些点名里至少有一次是从记忆里
    答的（这条脚本里上一括号的 after 那一份就是下一括号的 before 那一份）。
  - 为什么不是弱化：旧的"恰好 2"把今天这个形状钉死了（票 19 之后实测是 2 / 1 / 1，后面两括号在旧判据眼里是红的，
    见第三节 RED-C）。新判据仍抓得住"顺手多算一份"（超过上限就红），也多判了一件旧判据看不见的事：记忆真的命中了。
    另：用它自己交出来的值反推期望（"这个值上一条点名是不是已经交过"）会把"版本动了但字节没动"那种合法的保守
    失效判红，所以取的是上界加整臂的地板，不是逐括号的精确数。
- `test_104`（票面点名"口径不变"）：一条都没改，绿。它的三条括号期望 0 原样成立；它的两条 named 括号
  （编辑前后各点名一次）印出来的数从 2 与 2 变成 2 与 0 —— 那个数今天没有任何判据读（`bracket()` 把 `wanted`
  记下来，但 `edit_digest_count_problems` 只喂那三条 0 的括号）。第二条变成 0 的原因不是记忆化多算了，
  而是那一笔 `edit_pose` 写的是同一个值、产品自己短路了（`undo_depth` 不动、版本不动）：两次点名之间
  根本没有编辑。这是票面那一句"两次之间隔着编辑"在第一括号成立、第二括号不成立的地方，记在这里不改票面。
- 没有删任何一条判据。

### 三、反证那一枪的原始红输出

RED-A（改前那一枚 exe，`exe_sha256=ba74548744a14c3114355a00f651a511d84931e89b67b2ce2c7454c0d234a1ba`，
本票三支新判据在它上面）：9 条里 7 红 2 绿，绿的两条正是"值逐位相同"那两条（值这一半在改前改后都成立）：

    counts: cases=9 passed=2 failed=7 errored=0 skipped=0 unknown=0 => not green
    [FAIL] test_341...test_a_version_is_computed_by_its_first_naming_and_remembered_after_it: the version the
           edit made, named again: the edit-data digest was computed 1 time(s) inside this bracket; one version
           is digested once, so the first naming of a version computes it and any later naming of that same
           version hands the value over without computing (expected 0, got 1)
    [FAIL] test_342...test_every_door_that_moves_the_bytes_moves_the_value_and_costs_one_computation: the same
           version named again: nothing moved and the naming computed the edit-data digest 1 time(s)
           (expected 0): the version this session already answered is handed over without computing
    [FAIL] test_343...test_the_control_arm_holds_one_computation_per_version: (与 test_341 同一句)
    [FAIL] test_343...test_the_injection_takes_the_memory_away_and_that_criterion_goes_red: the control arm is
           not green: the counter-proof would spin on nothing
    [FAIL] test_343...test_the_injection_line_is_the_product_s_own: AssertionError: [] is not true : the
           injected run names no [WARN] ... TEST INJECTION line at all
    [PASS] test_343...test_the_two_arms_hand_over_the_same_digests
    [PASS] test_343...test_the_dump_hands_over_the_value_the_session_remembered
    （build/test-results/20261030T105450Z-pattern-j3.txt）

RED-B（产品级注入 `$MMDM_EDIT_DIGEST_FORGOTTEN=1`，同一份判据在新 exe 上）。产品自己那一行（stderr，第一次用到时一次）：

    [WARN] timeline: $MMDM_EDIT_DIGEST_FORGOTTEN=1 is injected: every naming of the edit-data digest computes it
    again, so the second naming of one version costs what the first one did. This is a TEST INJECTION (the
    counter-proof of 'one version is digested once'), not a normal path.

同一份判据在注入臂上的红（判什么 / 期望什么 / 实际拿到什么），以及两臂的 calls：

    [T343] A: the control arm's calls [1, 0, 0, 1, 0]
    [T343] B: injected calls [1, 1, 1, 1, 1] -> the same version named again: the edit-data digest was computed
           1 time(s) inside this bracket; ... (expected 0, got 1)
    [T343] C: plain ['922f2b9c775455ba', '922f2b9c775455ba', '922f2b9c775455ba', '91f7dbe4085ff068',
             '91f7dbe4085ff068'] / injected [与前者逐位相同]

RED-C（两条被改形的既有判据在新产品上的原始红，改形之前那一跑）：

    [FAIL] test_121...test_the_phase_ledger_counts_it_inside_that_bracket_only: the digest request: the
           edit-data digest was computed 0 time(s) inside this bracket; the contract says 1 for this shape ...
           : {"calls": 0}
    [FAIL] test_119...test_the_premise_is_the_two_declared_copies_and_commands_that_really_edited: the export
           arm: the edit request at frame 600 computed the edit-data digest 1 time(s) and not exactly the 2 this
           criterion names itself ... the two named requests are the only ones that may compute it
    counts: cases=20 passed=17 failed=3 errored=0 skipped=0 unknown=0 => not green
    （build/test-results/20261030T104657Z-pattern-j3.txt）

### 四、关键读数与验收读数（这一趟真跑的）

判据自己的读数（原样行，`exe_sha256=d37808ed544d26381e9e29443c17aa684d140625007dff3f38fb8fbb4e99bf41`）：

    [T341] the first naming of this version: edit_digest +1 (expected 1) value=922f2b9c775455ba
    [T341] the same version named again: edit_digest +0 (expected 0) value=922f2b9c775455ba
    [T341] a command that moved nothing: edit_digest +0 (expected 0) value=922f2b9c775455ba
    [T341] an edit and the first naming of the version it made: edit_digest +1 (expected 1) value=91f7dbe4085ff068
    [T341] the version the edit made, named again: edit_digest +0 (expected 0) value=91f7dbe4085ff068
    [T341] A: calls [1, 0, 0, 1, 0]
    [T342] the first naming of the opening version: edit_digest +1 value=922f2b9c775455ba
    [T342] an edit and the naming after it: edit_digest +1 value=d7269bb323e14e88
    [T342] a camera track and the naming after it: edit_digest +1 value=9adc1533ade25d28
    [T342] another span and the naming after it: edit_digest +1 value=60fe6d44a5622f0d
    [T342] the same version named again: edit_digest +0 value=60fe6d44a5622f0d
    [T342] A: calls [1, 1, 1, 1, 0]; end_frame 7191 -> 7191 -> 7191; model 0's edit version 2 -> 3 -> 3
    [T343] D: [WARN] timeline: $MMDM_EDIT_DIGEST_FORGOTTEN=1 is injected: ... TEST INJECTION ...（原行见第三节）
    [T343] E: the dump's edit_before_sha256 = 922f2b9c775455ba (both arms, and the session's own first naming)
    [T121] the edit_digest delta of the three brackets: {"nothing": 0, "named again": 0, "a new version": 1}
    [T121] edit_data digest=922f2b9c775455baf916d59bb03cfd7d1e3403bca2543fee8f009cc9df41e418 matches_today=True
    [T119] 两条点名之间的 edit_digest calls（帧 6 / 300 / 600）= 2 / 1 / 1，
           两对值 922f2b9c775455ba -> 9acd5bd3ae5d5cf1 / 9acd5bd3ae5d5cf1 -> f7a632b2bfd58d9b /
           f7a632b2bfd58d9b -> 4ab6814c091f68d7
    [T104] bracket one edit (named twice): edit_digest calls=2 /
           bracket the same value again (named twice): edit_digest calls=0（理由见第二节）

验收命令与读数：

- `git merge main`（开工前一次）-> 235fd93e，之后没有再 merge。
- `CMAKE_BUILD_PARALLEL_LEVEL=3 mise run build` -> `[OK] build/mmdm.exe`
  （`mmdm.exe d37808ed544d26381e9e29443c17aa684d140625007dff3f38fb8fbb4e99bf41`、
  `mmdm_gui.exe 33d0e5bd28537a77b6d0c49bb6a2ed824bc33aadb8b6ac20f22c25827a718673`）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_341*|test_342*|test_343*|test_104*|test_119*|test_121*|test_102*|test_109*|test_125*|test_127*|test_132*|test_15_timeline|test_16_selection|test_17_undo|test_33_write_back|test_40_ik_grab_gui|test_276*|test_264*|test_283*|test_282*|test_105*|test_153*|test_20_project_file|test_115_switching_and_resetting|test_116*|test_117*'`
  （三支新判据 + 这一格读数面的全部既有消费者）-> `counts: cases=200 passed=200 failed=0 errored=0 skipped=0
  unknown=0 => green`（`build/test-results/20261030T105728Z-pattern-j3.txt`）。
- `mise run test --tier fast --no-build -j 3 --pattern 'test_119*'`（补印那一行之后又跑一遍）->
  `cases=3 passed=3 ... => green`。
- `mise run lint` -> `[lint] $ python scripts/lint/source_hygiene.py --all`，一条命中也没有。
- `mise exec -- clang-format --dry-run --Werror`（改过的五个 .cpp/.h）-> 一句也不说。
- 先红后绿：改前那一枚（把 `src/` 五个文件退回、重建，`exe_sha256=ba7454…a1ba`）上三支新判据 7 红 2 绿（RED-A），
  改动放回来 `touch` 重建之后转绿（上面那条 200 的计数）。
- 整档留给主控（这一票没有跑 `--tier full`、没有跑 `--tier self-test`：`tests/window_ledger.py` 与 tier 登记表
  一个字节没动，三支新判据不开窗口 —— `window_cold_starts=0`）。

### 五、留了什么旧账与判不了什么

- 键是人工列举的（两处已有号）：`edit_version_` + `model_edit_versions_`。判据抓得住这一票点名的三扇门
  （逐模型编辑、相机、时间轴），抓不住"以后新加一条只改场景字节、却不走 `note_edit_data_may_have_changed` 的门"
  —— 它会交出一份陈旧的摘要。这一票已经抓到并修掉一处这样的门（`load_camera_track`，原本不推版本：改前它不影响
  值，因为每次都重算；有了记忆它就是陈旧值的入口）。给后来的人：写场景的编辑数据之前先走那个唯一的推进点。
- 场景对象那一半判不了：`scene.objects` 只有工程文件能带进来，产品里没有任何一条命令创建一个对象。
  它读的是同一个号（装载走 `open()`，那里推版本），但没有证据。票面也写着"相机与对象版本的键覆盖面只在既有样机上证明"。
- 不判一条摘要里是哪一半字节把值挪了（摘要只有一个值）：每条判据只判"前置条件说的那一半动了 + 值动了"。
- 不改算法（票面射程之外）：`scene_edit_digest()` 每次仍然整份走场景字节（模型源字节、骨架、顶点、材质、形态、
  刚体、关节、软体、动作、镜头轨、时间轴），只是不再每次点名都走。
- `timeline_dump` 的 before/after 自证（"这次 scrub 一个字节没写"，`edit_unchanged`）现在跟着版本走：
  写点不走推进点的话它也会说"没变"—— 与第一条是同一个风险的两个面（既有的正控 `test_15` / `test_16` /
  `test_17` / `test_33` / `test_40` 都在，注入写编辑数据那几条仍把它判红，因为它们走的是同一个推进点）。
- 一处票面之外的改动，请主控确认：`test_119` 那一格 calls 的改形（第二节）。它是 `edit_digest` 这一格读数的
  消费者，票面没点名，但不改它这一片就红。
- 不判"关掉记忆化省了多少钱"（注入臂只证明"拿掉记忆化这一条会红、值不变"）；代价要 bench 去记，这一票一格钟都不取。
- 没有改 `docs/`、没有写 ADR、没有勾 `checklist.md`、没有动别的票、没有碰 `.scratch/performance/` 那两份依据。
