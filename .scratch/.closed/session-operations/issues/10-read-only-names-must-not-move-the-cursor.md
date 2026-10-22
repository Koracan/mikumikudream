# 10: 只读的名字不许挪游标（欠账钉子）

**What to build:** 一条判据：走「只读」路径（像素投影那一族）前后，会话的游标不变。它钉住一个已知缺陷而不去修它 —— 修实现不在本次范围。

**Blocked by:** None（可以立刻开始）

**Status:** done（三条复选框全绿；欠账钉子的形状、反证读数与验收计数见下面的 Comments）

- [x] 在「手柄请求的那一帧 ≠ 此刻游标」的局面下，只读路径跑完游标不动
- [x] 反证：故意让那条路径推进求值，判据必须红并点名前后两个帧号
- [x] 判据里写清这是欠账钉子（修好之后它继续绿）

## Comments

### 做了什么

- 新判据模块 `tests/test_144_the_cursor_parks_on_the_old_frame_or_the_named_one.py`（WINDOW-MODULE，
  一次窗口冷启），并在 `tests/window_ledger.py` 的 `WINDOW_COLD_START_BUDGETS`（预算 1）与
  `WINDOW_HOST_REASONS`（`[window-run]`）各登记一行。
- 第一格的字面要求（「跑完游标不动」）**没有**照字面判：判的是一条**欠账钉子**的不变式 ——
  走只读路径（pixel-of 那一族）之后，会话游标只许停在**两处之一**：跑之前那一帧，或答案自己
  点名的那一帧（`[PIXEL-OF]` 行里的 `frame=`）；停在**第三处**就红，并把三个帧号（原帧 /
  点名的帧 / 落到的帧）都点名说出来。
- 为什么这样判：spec 的 Out of Scope 第 5 条明说 `pixel_of` 会挪游标这个缺陷**这一程不修**
  （正经修法要另开一份求值，动的是全局共享的那一份 world），所以「跑完游标不动」今天就是红的；
  而「每张票必须自己全绿」不许红着交。于是判据判一条**今天成立、修好之后仍然成立**的不变式，
  这件事与它的射程（只判游标落在哪儿，不判求值出来的数值）写在模块 docstring 里。
  今天绿在「答案点名的那一帧」那一支；修好之后绿在「没动」那一支，判据一个字都不用改。
- 一次跑读三样，全部来自**同一台窗口的同一串 op**（`open-model` / `open-motion` / `frame:5` /
  `pixel-of:0` / `frame:2` / `pixel-of:0`）：跑之前的游标 = 设游标那条 op **自己**的 `[STEP]`
  行里 `state=` 那一格的 `frame=`（探针是在这条 op 返回**之后**才印这一行的，所以那一格是
  「跑完之后」的状态）；答案点名的帧 = `[PIXEL-OF]` 行的 `frame=`；跑之后的游标 = 只读那条 op
  自己的 `[STEP]` 行的同一格。两次判读放在同一跑里，是为了让同一条判据在两个不同的原帧上各判一次
  （5 与 2），而不是把两次实验摊成两次窗口冷启。
- 判法只有一份（`cursor_verdict` / `cursor_problems`），窗口那一跑与反证喂的是同一个函数。
  空表、缺格、被拒的答案一律是红：`cursor_problems([])` 就是一条问题（`nothing was judged`）。

### 反证怎么跑的（全部一条窗口都不起）

1. `cursor_verdict(5, 0, 7)` → `third-place`，读数原文：
   `the cursor came to rest at frame 7, which is neither the frame it was on before this read
   (frame 5) nor the frame the answer named (frame 0)` —— 三个帧号都点名。
   `cursor_problems([("op 3 (pixel-of:0)", 5, 0, 7)])` 给出同一条问题。
2. 用**这一跑自己的**两个帧号再问一次（`test_a_third_landing_place_would_be_red_on_this_runs_own_numbers`）：
   把落点换成 `max(原帧, 点名帧) + 1`，判定必须红并点名三个数。这一条答的是「这条判据接上产品
   之后会不会红」；只在一组编出来的数上问，答的是那个函数的性质，不是判据的性质。
3. 缺格 / 被拒 / 空表：`(None, 0, 0)`、`(5, None, 5)`、`(5, 0, None)`、`(5, 0, "5")` 全是
   `unreadable`（`a cell that was not read is RED, it is not 'the cursor stayed put'`）；
   `cursor_problems([])` 是一条问题。
4. 读数那一半还有一条盲区反证：一行**真形状**的 `[STEP]` 上同时有 `upload=frame:99` /
   `viewport=frame:99` / `upload_frame=99` 三个帧号，`cursor_after` 必须只认 `state=` 那一格里的
   `frame=5`。读错格子时这条判据会**永远**停在「没动」那一支（绿得毫无意义），所以这一条反证是
   必要的。

### 今天的事实（我自己在这棵树里量的）

`build/mmdm_gui.exe window_probe` + 上面那串 op：

```
op2 -> op3: before=5 named=0 after=0 => named-frame
    the cursor came to rest at frame 0 - the frame the answer itself named (it was on frame 5 before the read)
op4 -> op5: before=2 named=0 after=0 => named-frame
    the cursor came to rest at frame 0 - the frame the answer itself named (it was on frame 2 before the read)
problems(real): []
```

两次判读都绿在「答案点名的那一帧」那一支（已知欠账：装载那一刻定下了手柄请求里那一帧，而
`pixel_of -> gizmo_.project_bone_pixel -> ensure_frame -> evaluate_at(request_.frame) -> timeline().go_to`
去求值它）。修好之后它们会绿在「没动」那一支。

### 验收

- `CMAKE_BUILD_PARALLEL_LEVEL=5 mise run build` → rc=0（`[OK] ...build/mmdm.exe`）。
- `mise run test --no-build -j 5 --pattern "test_144*.py"` →
  `counts: cases=11 passed=11 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `mise run test --no-build -j 5 --pattern "test_144*.py|test_66*.py"` →
  `counts: cases=43 passed=43 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `mise run test --no-build -j 5`（整个快档）→
  `counts: cases=2857 passed=2857 failed=0 errored=0 skipped=0 unknown=0 => green`
  （读数：`build/test-results/20261018T060929Z-fast-j5.txt`）。

### 按纪律做的判断

- 复选框第一格的字面措辞与判据实际判的东西**有意不同**（见上「做了什么」第二条）。票面那一句写的是
  修好之后的样子，而 Out of Scope 第 5 条不许这一程修实现。判据钉的是「不许停到第三处」，两边都成立。
- `[STEP]` / `[PIXEL-OF]` 两行的形状与「要清掉哪几个注入」不在这里另抄一份，从
  `tests/test_66_viewport_navigation.py` 借（这一条判据读的就是那一族的读数）。
- 窗口冷启预算批 1：整串 op 打在同一台窗口上；反证那一族（含读数盲区那一条）一条窗口都不起。
- 判据只有一批窗口跑出来的读数，没有为了「两个不同的原帧」再起第二次：两次判读是同一条会话自己的
  两段历史，第二次启动会是另一条会话。

### 相邻缺陷（**没有修**，按纪律记在这里）

- `state=` 那一格是 `key=value` 文本（`AppSession::state_text()`），与会话状态**文档**那份 JSON
  （`session_state_text()`）不是同一个形状；读数的人很容易以为 `"frame":` 也在那一格里。
  我第一版就是这么写错的，靠真跑一次探针才发现。这两份形状谁该是唯一一份，不在本票射程内。
- `pixel-of` 那条 op 的账是 `account_delta=0 record_delta=1`：它只进前端记录、不进会话账，
  而它**确实**改了会话游标（`frame:5` 那条 op 是 `account_delta=1`）。账与游标两处说的不是
  同一件事 —— 这大概是 Out of Scope 第 5 条那条欠账的另一半，同样不在本票射程内。
