# 14: 批身份与帧身份各得一个名字

**What to build:** 两个共用 `sequence:` 前缀的身份分开命名：批身份说"第几份不同的姿态"，帧身份说"第几次打开"；一次切换，全部解析点同步。

**Blocked by:** 无

**Status:** resolved

- [x] 批身份的前缀改成 `pose:`，值仍是"第几份不同的姿态"（姿态逐位不变就不涨）
- [x] 帧身份的前缀改成 `open:`，值仍是每次打开加一
- [x] 同一跑里两者同时出现、各答自己的来源：`pose:` 随姿态走（同一个姿态两次答同一个号），`open:` 不随帧走（一次打开里每一帧答同一个号）（正控；"重开一次 `open:` 长一号"这一半产品今天摆不出来 —— 每次打开都新造一份会话，见"判不了什么"第 1 条）
- [x] 全部解析点一次切换：仓库里不再有 `sequence:` 这个前缀（测试、工具里的正则一并换）
- [x] 反证：把两个值互换，判据必红

## 今天的样子

同一个前缀下住着两个不同源的身份，一个来自姿态序号，一个来自打开序号；照旧例数"九个解析点"会漏，实际是十个，另有两个模块经同一个正则间接读。

## Comments

### 做了什么

改的是名字，不是值：两个 `text()` 里那一个字面量各换一处，取值一行没动。

- 批身份（`src/session/viewport_scene.cpp` 的 `ViewportBatchIdentity::text()`）：`"/sequence:"` → `"/pose:"`，值仍是 `evaluator().pose_serial()`（第几份不同的姿态：姿态逐位不变就不涨）。
- 帧身份（`src/session/timeline_digest.cpp` 的 `TimelineFrameIdentity::text()`）：`"/sequence:"` → `"/open:"`，值仍是 `session_sequence_`（这一份会话的第几次打开）。

十个解析点一次切换，全在 `53d99c33` 一个提交里：

1. `src/session/viewport_scene.cpp:408`（产品，批身份的拼写）
2. `src/session/timeline_digest.cpp:565`（产品，帧身份的拼写）
3. `tests/control_port_support.py:112-114` `BATCH_IDENTITY`
4. `tests/test_15_timeline.py:43-45` `FRAME_IDENTITY` / `EDIT_VERSION`
5. `tests/test_59_window_wiring.py:113-114` `BATCH_IDENTITY`
6. `tests/test_62_viewport_timeline_binding.py:39,40,105-107` `IDENTITY_CELLS` / `IDENTITY_NUMBERS` / `BATCH_NUMBERS`
7. `tests/test_106_the_appearance_leaves_the_ordinary_answer.py:35-37`
8. `tests/test_107_nothing_replays_unless_someone_names_it.py:63-67`
9. `tests/test_110_first_press_shows_the_session.py:53-55`
10. `tests/test_175_the_batch_shares_the_asset_geometry.py:47-48`
11. `tools/window_batch.py:13` `IDENTITY_RE`（顺手把同一段 docstring 里"会话侧序号"改成"姿态序号"：那一格早就是姿态序号）

"另有两个模块经同一个正则间接读"的那两个（`tools/check_portable.py`、`tools/check_portable_window.py`）与另一批间接读者（`test_185` / `test_92_window_follows_the_port` 经 `control_port_support`，`test_61` / `test_65` / `test_66` 经 `window_batch`）读的就是上面那两处正则，跟着换了；它们里面只有 `tools/check_portable_window.py` 的一句 note 散文顺带把这一格的名字从 "session sequence" 改成 "pose"（见"越界与跨票"）。

`sequence:` 这个前缀现在仓库里一处不剩：`grep -rn 'sequence:' src tests tools scripts benchmarks docs mise-tasks` 只剩 `Consequence:` 那几句散文（`src/core/instance_transform.cpp`、`src/gpu_render/viewport_rhi.cpp`、`src/physics/bullet_physics_stepper_assembly.cpp`）与 `tests/test_15_timeline.py:231` 的 "due sequence"（说的是节拍表，不是这一格）。

### 判据在哪

新模块 `tests/test_271_the_two_identities_have_two_names.py`（4 例，全绿）。判的是产品自报的两条身份串，不起窗口、不读产品源码文本：

- 批身份：无窗口宿主（`mmdm.exe --session start`，`tests/windowless_host_support.py`）控制端口上 `appearance` 算子答的 `upload_identity`；
- 帧身份：命令行算子 `timeline_dump` 写出来的 `frame_identity`（它自己开一份会话）。

期望值全部来自产品自己的读数（没有一处写死常数、没有一处读 `src/` 的文本）。

1. 第一格 → `test_the_batch_identity_says_which_pose`：名字是 `pose:`；同一份姿态（中间什么都不动）两次读答同一个数，换帧就答另一个数；`sequence:` 不许再出现。这一跑读到 `{"frame 0": "1", "frame 1": "2", "frame 5": "6", "frame 9": "10"}`。
2. 第二格 → `test_the_frame_identity_says_which_open`：名字是 `open:`；一次打开的那一份会话里，每一帧都报同一个数（它答打开，不答帧）。这一跑读到 `['1', '1', '1', '1']`（帧 0 / 1 / 5 / 9）。
3. 第三格 → `test_the_two_names_do_not_interfere`：同一跑里两条身份同时读，各说各的 —— 姿态动了的那一处动的是 `pose:`（1 → 6），帧动了的那一处 `open:` 不动；重新打开一次之后，同一份姿态又答同一个 pose 号（1 → 1），第二份会话的帧身份又是它自己的第一次打开（`open:1`）。正控的方向见"判不了什么"第 1 条。
4. 第五格（反证）→ `test_swapping_the_two_values_makes_the_judge_go_red`：把两个值互换（批身份拿 open 的值、帧身份拿 pose 的值），两半判据都必红（3 处 + 1 处，原文见下）—— 判的是"哪一个值答哪一个源"，不是"名字对不对"。

### 先红后绿

一、改之前（产品回到 `dc20f60f` 的两处字面量，新模块已在树上）：

```text
mise run test --no-build --pattern 'test_271_*' -j 3
[RESULT] passed 0, failed 4, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); this run produced no verdict ...
#20261028T103243Z-pattern-j3 pattern ...@dc20f60f .../build/mmdm.exe (dirty=yes, branch=p14-identity-names, ...)
counts: cases=4 passed=0 failed=4 errored=0 skipped=0 unknown=0 => not green
[FAIL] test_271_the_two_identities_have_two_names...test_swapping_the_two_values_makes_the_judge_go_red:
       AssertionError: False is not true : this arm has no open value to swap with: {0: None, 1: None, 5: None, 9: None}
[FAIL] test_271_the_two_identities_have_two_names...test_the_batch_identity_says_which_pose:
       the batch identity of frame 9: the identity carries no 'pose:' name
       ('frame:9/start:0/preview:start-frame/sequence:10/edit:1/instances:1/vertices:24/indices:72'),
       and that is the name this counter has to say: 'pose'
[FAIL] test_271_the_two_identities_have_two_names...test_the_frame_identity_says_which_open:
       the frame identity at frame 9: the identity carries no 'open:' name
       ('frame:9/start:0/preview:start-frame/sequence:1/edit:1/bones:4/vertices:24'),
       and that is the name this counter has to say: 'open'
[FAIL] test_271_the_two_identities_have_two_names...test_the_two_names_do_not_interfere: (同上，帧身份那一句)
```

二、反证（绿跑里那一臂自己打印的原文：两个值互换后两半判据各红在什么上）：

```text
[T271] the swap, batch side: ["frame:0/start:0/preview:start-frame/pose:1/edit:1/instances:1/vertices:24/indices:72",
 "frame:0/...pose:1/...", "frame:1/...pose:1/...", "frame:5/...pose:1/...", "frame:9/...pose:1/..."]
[T271] the swap, frame side: ["frame:0/start:0/preview:start-frame/open:1/edit:1/bones:4/vertices:24",
 "frame:1/...open:2/...", "frame:5/...open:6/...", "frame:9/...open:10/..."]
[T271] the swapped batch identity is red on 3 count(s):
frame 0 and frame 1 carry the same 'pose:' number '1', yet they are two different poses: the batch identity does not
answer 'which distinct pose'
frame 0 and frame 5 carry the same 'pose:' number '1', yet they are two different poses: ...
frame 0 and frame 9 carry the same 'pose:' number '1', yet they are two different poses: ...
[T271] the swapped frame identity is red on 1 count(s):
one opened session answers 4 different open numbers ({"1": [0], "10": [9], "2": [1], "6": [5]}): the frame identity
moves with the frame, so it does not answer 'how many times this session opened'
```

三、改之后（`53d99c33`，`dirty=no`，一次跑把我改过正则的模块与新模块一起判）：

```text
mise run test --no-build --pattern 'test_15_timeline|test_59_window_wiring|test_60_file_actions|test_62_viewport_timeline_binding|test_106_the_appearance_leaves_the_ordinary_answer|test_107_nothing_replays_unless_someone_names_it|test_110_first_press_shows_the_session|test_175_the_batch_shares_the_asset_geometry|test_239_the_default_path_computes_no_content_digest|test_271_the_two_identities_have_two_names' -j 3
[RESULT] passed 99, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
#20261028T104006Z-pattern-j3 pattern ...@53d99c33 .../build/mmdm.exe (dirty=no, branch=p14-identity-names, exe-sha256=b446812ad7c2925aa82e833d612ad46823821b79cf2dc56d7f3523d240eaf648, cpus=14, stale=no)
counts: cases=99 passed=99 failed=0 errored=0 skipped=0 unknown=0 => green
[OK] tests
```

同一提交上，新模块单独一跑：

```text
mise run test --no-build --pattern 'test_271_*' -j 3
[RESULT] passed 4, failed 0, errored 0, skipped 0, unknown 0
counts: cases=4 passed=4 failed=0 errored=0 skipped=0 unknown=0 => green
```

同一提交上，经那两个正则间接读的模块（它们一个字节没改）：

```text
mise run test --no-build --pattern 'test_61_*|test_65_*|test_66_*|test_92_*|test_177_*|test_178_*|test_180_*|test_182_*|test_185_*' -j 3
[RESULT] passed 169, failed 0, errored 0, skipped 0, unknown 0
counts: cases=169 passed=169 failed=0 errored=0 skipped=0 unknown=0 => green
```

### 判不了什么

1. **"open: 变了而 pose: 没变"这个方向在本产品上做不到**（这是这一票最要紧的一条，写给下一个读者）。产品的每一次打开都新建一份
   `TimelineSession`（`src/session/app_session_load.cpp` 的 `load_request` / `load_project` 都是 `make_unique<TimelineSession>`
   再 `open`），而 `session_sequence_` 是那份会话自己的成员、从 0 起算 —— 所以任何产品面上帧身份的 `open:` 都是 1，
   重新打开一次它**又是 1**（本模块把它读出来并打印：重开之后同一帧的批身份 `pose:1`、帧身份 `open:1`）。于是这一票的第三格
   判的是"同一跑里两条身份同时出现、各说各的、互换值必红"（姿态动 / open 不动的那一半），不是"open 会长"。要让 `open:` 真的
   一次打开加一，得让会话对象跨打开复用（那是产品行为改动，票里写的是"值不变"，也出了本票边界）。
2. 帧身份的 `open:` 因此在真实 GUI 上跨打开也是 1：它今天读的是"这一份会话的第几次打开"，不是"这个进程第几次打开"。
3. `tools/check_portable_window.py:531-533` 那句 note 的散文没有判据看着（它是写给人读的对账话，没有正则读它）：这一票把
   那一句里的 "session sequence" 改成 "pose"，但它与产品是否一致不由任何用例回答（那一格自从上一批 18 号票起值就是姿态序号，
   这一票只是把名字换对）。
4. 帧身份那一侧只判了"一次打开一份会话、这一份会话里它不随帧动"；它跨会话的**大小**（1、2、3…）在本产品上量不出来，
   同第 1 条。
5. 像素与真实窗口的上传账不在本票（`test_110` / `test_177` / `test_178` 判）。

### 越界与跨票

- `tools/window_batch.py` 只改了 `IDENTITY_RE` 与同一段 docstring 里的一个词（"会话侧序号" → "姿态序号"）：那一段说的就是
  这一格，名字换了它不能还叫旧的。
- `tools/check_portable_window.py:531-533` 只改了一句 note 里的一个词（"session sequence" → "pose"），散文、没有正则；
  没有一份被钉的字节因此改动（被钉的是 saba harness 那六份、`profiles/stable.json`、`scripts/mmd_oracle_collect.py`，pin 没动）。
- 没碰 GUI / `project_file*` / gizmo / motion，也没碰 `tests/window_ledger.py`：新模块用的是无窗口宿主（`mmdm.exe --session start`）
  与命令行算子 `timeline_dump`，一个窗口进程都没起，所以它不需要 `WINDOW_COLD_START_BUDGETS` / `WINDOW_HOST_REASONS` 的条目
  （那两张表只校验自己列出的模块）；如果后面谁给它加一条起窗口的臂，那两张表要跟着加。
- `.scratch/editing-next/` 与 `.scratch/.closed/` 里那些 `sequence:` 是上一批的账，按票的口径是历史，没动。
