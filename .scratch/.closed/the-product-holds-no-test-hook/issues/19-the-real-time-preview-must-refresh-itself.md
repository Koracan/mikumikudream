# 19: 实时预览必须自己刷新（紧急）

**Status:** claimed

用户实测：**实时预览不实时了**——移动帧之后必须点一下视口，画面才继续刷新。这是产品的一大主要功能不可用。

元凶是我上一轮修 `test_110` 时派的那张票（bp-start）留下的那条门，`src/gui/the_catch_up_seam.cpp` 的 `resident_world_beat()`：

```cpp
if (!session_.resident_world_beat())
    return;                              // 实时预览才推世界
if (!the_appearance_was_named_)
    return;                              // ← 没人点过名，就一拍画面也不交
hand_over_the_beat();
```

实时预览的本义就是"看着它动"：它不该等有人先点名外观。`the_appearance_was_named_` 这条旗是**为了让一串判据（110/366/367）能说"没人点名之前窗口一位字节都没有"**而立的，而那条判据连**实时**窗口也这么要求——于是产品被改成了实时预览不刷新。

## 用户的话

> 这个问题非常严重，产品的一大主要功能不可用了。必须立即解决，哪怕 test_110 整个删掉

## 要做

1. **实时预览恢复自刷新**：`resident_world_beat()` 不再问那条旗——世界推了，就把手里那一批交出去。第一笔画由这一拍自己给出。
2. **导出预览保持"没人点名就一位字节都没有"**：那一半今天是**结构**保证的（导出预览没有常驻拍，`resident_world_beat()` 与 `resident_loop_wanted()` 都写着 `preview_ != kPreviewRealTime → false`，而画画的入口只有被点名的那几条路），不靠一条旗。
3. 因此 `the_appearance_was_named_` 这条旗**整条删掉**（`shell.h` 的字段 + `the_catch_up_seam.cpp` 的 4 处 + `shell.cpp:1141` 那处开机密门），让结构去保证。删完 `grep -rn the_appearance_was_named_ src/` 必须零命中。
4. **判据跟着改**（用户已授权删）：
   - `test_110`：它判的是"没人点名之前窗口一位字节都没有"。改成**导出预览**窗口来判（"打开一份夹具，`appearance` 之前 `viewport.identity` 空、instances 0、handovers 0；`appearance` 之后有一批"）——这在导出预览上是结构事实，不看机器忙闲。**若它的夹具根本设不到导出预览，就整条删掉**，Report 写清删了什么、原来拦什么、现在谁保证。
   - `test_366` / `test_367`：同一条前提，改成导出预览窗口；并**新增一臂判用户刚撞到的这个回归**——**实时预览窗口在没人点名的前提下自己画出画面**（`handovers` 从 0 涨起来），以及**移动一帧之后不点任何东西，画面继续刷新**（`handovers`/`viewport_beat_present` 继续涨）。这一臂必须能在忙机器上稳（用产品自己的计数格与有界轮询，不取钟、不 sleep）。
   - 这三条谁改谁留，Report 逐条写清"原来判什么 / 改成判什么 / 为什么不是弱化"。
5. 不许在产品里加任何 `$MMDM_*` 开关或 `TEST INJECTION` 字面量（三份交付产物由 `test_379` 的 A2 守着）。

## 边界

- 工作目录 `.dsh/wt/rt-preview`（分支 `rt-preview`，基于最新 main）。开工前不要 merge；主检出只读；不要 `worktree`/`push`/`rebase`/`amend`/`stash`。
- 可动：`src/gui/the_catch_up_seam.cpp`、`src/gui/shell.{h,cpp}`（只许删那条旗及它那处开机密门）、`tests/test_110*`、`tests/test_366*`、`tests/test_367*`、`tests/window_ledger.py`。别的一律不动。
- 判据不读 `src/` 文本、不取钟、不 sleep；`mise run lint` 绿；`-j 4`。
- 一次提交（产品改动 + 判据 + 票面 Report；Report 只追加，不改 Status）。

## 验收

`mise run build` 绿；`mise run portable-build` 绿；**真窗口出图**：实时预览窗口在**没有任何点名、没有任何点击**的前提下，连出两张相隔若干拍的 `screenshot(path)`，第二张必须与第一张不同（画面在动），把两张图的路径、`handovers`、`viewport.identity` 前后读数报上来；整档 `mise run test --tier fast --no-build -j 4` 绿且 `skipped=0 unknown=0`；`mise run lint` 绿。

## 判不了什么

写清："导出预览没人点名就没有画面"今天由哪一条结构保证（不再靠旗）、谁在判它；实时预览那条自刷新靠什么判；以及删掉的那条旗原本守的东西现在还有没有读者。

## Report

落地：分支 `rt-preview`（父 = `01900271`），一个提交（提交号见 `git log`：把号写进这份票就等于又改了一次这份票）。

### 产品改了什么

- `MainWindow::resident_world_beat()`（`src/gui/the_catch_up_seam.cpp`）：前 `if (!the_appearance_was_named_) return;`（在 `hand_over_the_beat()` 之前）；后：世界推了就直接 `hand_over_the_beat()`，第一笔画由这一拍自己交出去。
- `the_appearance_was_named_` 整条删掉：`src/gui/shell.h` 那个字段（连同它两行注释）、`src/gui/the_catch_up_seam.cpp` 三处 `= true`（`sync_viewport_to_session` / `show_the_session_now` / `hand_over_the_beat`）与那一处早退、`src/gui/shell.cpp` 那个开机密门 `&& !the_appearance_was_named_`。开机那一拍仍然只让控件跟上（`the_window_just_came_up` 这个条件还在），不装配、不交画面。
- `grep -rn the_appearance_was_named_ src/` 零命中。产品里没有加任何 `$MMDM_*` 开关，没有 `TEST INJECTION` 字面量（`test_379` 的 A2 绿）。

### 判据：逐条"原来判什么 / 改成判什么 / 为什么不是弱化"

**test_110**（`tests/test_110_first_press_shows_the_session.py`）——留下，前提改在导出预览上。

- 原来判什么：导出预览窗口里，"点名之前 `viewport.identity` 空串、`instances` 0、`handovers` 0"。
- 改成判什么：同一扇导出预览窗口，点名之前 `instances` 0（这一份夹具的一位字节都还没装配），并且隔着 400 次读数那四格逐位相同（`handovers` / `viewport.identity` / `viewport.batch_sha256` / `time_view.beat_count`）。
- 为什么不是弱化：`identity` 空串与 `handovers` 0 只有靠那条旗才成立。一扇真窗口开在实时预览上，切到导出预览之前常驻拍已经把它手里那份空工程（0 个实例）自己画过几拍——这是产品的正确行为，也正是这一票要恢复的那件事。导出预览里没有常驻拍：`beat_count` 在那 400 次读数里一格不动，就是"没有常驻拍"这件事自己的读数；`instances` 0 判的仍是"打开夹具一位字节都没装配"。判的还是产品自己的计数器，不读钟、不睡。

**test_366**（`tests/test_366_the_window_paints_nothing_until_the_appearance_is_named.py`）——留下，前提本来就写着导出预览（`opening_the_fixture_in_the_export_preview()`），这次改的是那前提里点错的两格，并新增第三条臂。

- 原来判什么：导出预览的两条臂（先空着 / 同一条请求里点名）+ 点名之前 `identity` 空串、`instances` 0、`handovers` 0。
- 改成判什么：那两条导出臂保留（点名之后两臂的 `identity` 与 `batch_sha256` 逐位相同），前提换成 `the_fixture_is_not_in_the_viewport_problems`（`instances` 0，身份进消息）与 `nothing_moved_before_the_naming_problems`（隔着 400 次读数 `handovers` / identity / `batch_sha256` / `beat_count` 逐位相同）；新增第三条臂、两条判据：
  - `test_the_real_time_preview_paints_itself_with_nobody_naming_it`：不切预览（真窗口缺省就是实时预览）、打开夹具、没有一次 `appearance`、没有一次 `screenshot`、没有一次点视口，窗口自己那一格 `handovers` 从第一次读数涨起来，手里那一批是这一份会话的（`instances` 1、身份合 `BATCH_IDENTITY`、帧号 = 会话站的帧）。
  - `test_the_real_time_preview_keeps_painting_after_the_frame_box_moves`：用窗口自己的帧号框移动一帧（`time_frame`，就是用户拖时间轴走的那一条 scrub），读一次；然后一拍都不点，`handovers` 继续涨，手里那一批换成移动之后那一帧的。
  - 每一条都带算术反证（把"还没画"的读数换进"画了"那一格、把移动之后那一份当成"又交了一批"，判定函数必须红并点名那个数）。
- 为什么不是弱化：导出那一半从"窗口什么都没有"变成"这一份夹具没有、而且没人点名那几格一格都不动"——前者靠旗，后者靠产品自己的计数器与那一批的身份，而且多判了一条"导出预览里常驻拍没装"（`beat_count` 不动）。实时那一半是新加的：它判的正是用户撞到的那件事，旧判据里一个字都没有。等的是窗口自己的两格（`handovers`、`beat_count`）往前走，读几次为界（`EXPORT_READINGS = 400` / `REAL_TIME_READINGS = 4000`），不读钟、不睡。

**test_367**（`tests/test_367_the_answer_that_says_it_painted.py`）——留下，反证跟着改。

- 原来判什么：把"先空着"那条臂点名之前的那份读数换成点名之后那一份，test_366 的前提判定必须红并点名那一批的 identity；两臂画出来的字节逐位相同。
- 改成判什么：同一件事，但喂的是 test_366 的新判定函数（`the_fixture_is_not_in_the_viewport_problems` + `nothing_moved_before_the_naming_problems`）：那一份被改成"打开就交过一批"的读数必须在两处都红，并且消息里点着那一批的 identity；两臂的 `render_frame` 图与快门图仍然逐位相同。
- 为什么不是弱化：坏法仍然由产品自己的两份真读数拼出来（点名之前那一份 + 点名之后那一份），不是本文件凭空造的字符串；两处红各判一件事（夹具的实例进去了 / 那几格动了）。

### 真窗口出图（没有任何点名、没有任何点击）

一条真窗口进程（`QT_QPA_PLATFORM=windows`），开一份 `single-joint-pendulum`，整条路上没有 `appearance`、没有点视口；之间只有 `widgets` 读数与两次快门：

| 读数 | handovers | viewport.identity |
|---|---|---|
| 开窗之后、打开夹具之前 | 1 | `frame:0/start:0/preview:start-frame/pose:0/edit:1/instances:0/vertices:0/indices:0/poses:-` |
| 打开夹具、没人点名（常驻拍自己画的） | 7 | `frame:0/start:0/preview:current-state/pose:4/edit:4/instances:1/vertices:24/indices:72/poses:1=4` |
| 第一张图之前 / 之后 | 9 / 15 | `.../pose:6/...` / `.../pose:11/...` |
| 第二张图之前 / 之后（相隔 48 拍） | 63 / 71 | `.../pose:59/...` / `.../pose:66/...` |

- 第一张：`build/probe-shots/rt-real-time-1.png`（134333 字节）sha256 `5fce0f87860c415e98f13acec49d8b0bf6e3801f1dad080453911d61d07fc94d`
- 第二张：`build/probe-shots/rt-real-time-2.png`（134250 字节）sha256 `e2b1288becec05489451b55fbd48a34e8086fdf39165f2e4bad2792fabf441b5`
- 两张不同（画面在动）。两次快门之间窗口自己的 `beat_count` 走了 48 拍，这一跑没有点任何东西。

这一跑是在便携构建刚结束、机器还忙着的时候跑的，所以"开窗之后、打开夹具之前"那一格读到 1 而不是 0（一拍已经先落了地）；同一天的 test_366 那一跑读到的是 0 → 8（`handovers`，`beats` 0 → 8），identity 从空串到 `frame:0/.../instances:1/...`。

### 验收

- `mise run build` → OK（`build/mmdm.exe`）。
- `mise run portable-build` → OK（`build/portable-build/mmdm.exe`）。
- `mise run test --tier fast --no-build -j 4`（读数文件 `build/test-results/20261031T125241Z-fast-j4.txt`）：
  `counts: cases=2480 passed=2480 failed=0 errored=0 skipped=0 unknown=0 => green`
- `mise run lint` → 绿（`scripts/lint/source_hygiene.py --all` 没有报一行）。
- 两条判据的窄跑：test_366 `counts: cases=5 passed=5 failed=0 errored=0 skipped=0 unknown=0 => green`；test_110+test_367 `counts: cases=9 passed=9 failed=0 errored=0 skipped=0 unknown=0 => green`（读数文件 `20261031T123427Z-pattern-j4.txt` / `20261031T123650Z-pattern-j4.txt`）。

### 判不了什么

- 导出预览"没人点名就没有画面"今天由哪一条结构保证：`AppSession::resident_world_beat()` 与 `resident_loop_wanted()` 在 `preview_ != kPreviewRealTime` 时直接答 `false`（`src/session/app_session_view.cpp`），于是导出预览里根本没有常驻拍去推世界、去交画面；装配与交接的入口只剩被点名的那几条（`appearance` / 窗口读数 / 快门 / 具名 flush / 一次命令的结局 / 时间轴的 scrub / 拖动的一拍）。谁在判它：test_366 的两条导出臂（`instances` 0，400 次读数里 `handovers` / identity / `batch_sha256` / `beat_count` 逐位相同）、test_110 的前提、test_114 的导出臂（世界站着不动）。那条旗不再是任何一条的读者。
- 实时预览那条自刷新靠什么判：test_366 的两条新判据（没人点名时 `handovers` 自己涨起来、手里那一批是这一份会话的；帧号框移动一帧之后不点任何东西、计数继续涨），加上本来就有的 test_114（常驻推进那几格）与 test_117（实时那几格 `handovers` 必须动）。
- 删掉的那条旗原本守的东西现在还有没有读者：没有。它守的是"没人点名之前窗口一位字节都没有"，这句话今天只在导出预览上成立，而且由上面那两处 `preview_ != kPreviewRealTime` 的结构保证；实时预览故意不再守它（看着它动就是它要做的第一件事）。
- 判不了的：一扇新窗口第一次读数是不是恰好 0——忙机器上第一拍可能在第一次请求之前就落了地（这一份报的便携构建之后那一跑就读到 1）。那个计数格的零点是进程本身，判据判的是"没人点名它自己涨起来"，不是"第一次读数必须是 0"。还有：两张快门图单独判不了这一条回归——快门自己会点名外观（写窗口必须装配），换成旧产品也能拍到两张不同的图；抓得住回归的是快门之前那几格（没人点名时 `handovers` 已经涨、identity 已经是这一份会话的那一批），也就是 test_366 的那条臂。
