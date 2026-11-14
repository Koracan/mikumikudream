# 22: 手里那一张画面与"装载完成"那几格

**What to build:** 票 10 的票面点名、但它没删的七行里有三行属于"手里那一张画面"（`the_picture_is_the_one_in_hand`、`picture_version_`、`assemble_the_view`/`the_view_of_this_call`/`the_view`），它们牵着 `appearance` 读数与 test_192/386/420 的交接计数。这一票把那一族收成一处：画面要么是按值取的派生（一次调用里算、交出去就完），要么是一格带版本的交接，不许两样都在。

**Blocked by:** 10

**Status:** resolved

- [x] 量今天：一次调用里 `assemble_the_view` 被叫几次、`the_view_of_this_call` 交出的那一张被谁用、交接计数（`hand_overs`）在哪些判据里被读
- [x] 收成一处之后，`appearance` 那条读数仍然答得出"这一张是照哪一版装的、还是不是会话此刻那一版"
- [x] 判据：test_192/386/420 要么原样绿、要么改动被逐条说清
- [x] 清单与票面同步

## Comments

来源：票 10 的第二框未勾（票面自己那张表还有 7 行在树上）。本票收 3 行（画面那一族）；另 4 行（`the_world_and_the_cursor_text`、`set_named_frame_checks`/`named_frame_checks_`、`the_load_is_finished_`/`finish_the_load`/`check_the_injected_frames`、`apply_world_input_injection` 与环境变量、`hand_the_batch_in`/`handed_batch_`）留给票 10 的第三遍，其中注入那一族与票 379 判的"产物里没有测试注入"是同一件事的两面。

票题里的"装载完成那几格"在票 10 的第三遍就落完了（`the_load_is_finished_`/`finish_the_load`/`check_the_injected_frames` 今天全树 0 处），所以这一票实际只有画面那一族。

## Report

分支 `mig/c22`（开工 `bfe9e158`，收尾 rebase 到 main `77dceca6`），开工与收尾各 `git rebase main` 一次，没有 merge。下面所有读数都是收尾那一棵上的。

### 一、开工那一棵的量

静态：每一族各有几个调用点（`src/` 里按名字数）。

| 名字 | 调用点 | 一次调用里几次 |
| --- | --- | --- |
| `assemble_the_view` | 1（`gui/the_beat.cpp` 的 `take_the_picture_of_this_beat`） | 闸放行时 1，跳过时 0 |
| `the_view_of_this_call` | 2：`render/render_frame_session_operator.cpp`（world_start = StartFrame）、`session/digest_sources.cpp` 的 `viewport_batch`（预览的起始点） | 1（第二条靠 `OperatorDoor` 上"这一次的那一份已经取走"那一格才不装第二遍） |
| `the_view()` | 1（`gui/the_beat.cpp`，把装配的像素对与控件的对对上） | 每拍 1 |
| `the_picture_is_the_one_in_hand` | 2（`gui/the_beat.cpp` 的闸、`session/app_session_view.cpp` 的 `appearance`） | 各 1 |
| `picture_version_` / `the_picture_version_is_held_` | 只在 `note_the_picture_is_in_hand` 里写（只有 `assemble_the_view` 叫它），换项目时清 | — |
| `hand_overs`（`beat_handovers`） | 数在 `gui/the_beat.cpp`（装配成功那一下） | 每交接 1 |

运行时（控制端口，一段脚本夹一次调用，钟在脚本里响不了）：

| 调用 | `viewport_assembly` | `viewport_beat_hand_over` | `viewport_beat_skipped` |
| --- | --- | --- | --- |
| `beat_viewport`（实时） | 1 | 1 | 0 |
| `beat_viewport`（导出，静止） | 0 | 0 | 1 |
| `appearance` | 0 | 0 | 0 |
| `digest(viewport_batch)` | 1 | 0 | 0 |
| `render_frame` | 1 | 0 | 0 |
| `refresh_widgets` / `state` / `widgets` | 0 | 0 | 0 |

`the_view_of_this_call` 交出的那一张被谁用：两个读者（渲染帧、视口批次摘要），而它交的是会话那一格、并靠口上那一格"这一次已经取走"去重。量到的后果：一段脚本里先 `render_frame` 再 `digest(viewport_batch)`，摘要那一条**一次都没装配**（`viewport_assembly` 涨 0），它摘的是渲染帧按 StartFrame 装出来的那一批 —— 两个读者要的世界起始点不同，却拿到同一张。同一件事的另一面：`appearance` 答的是"最近一次装配"，所以一条读数装的那一张会被当成"手里这一张"（test_62 的 `ReadingForItsAnswerTest` 就是照这个写的，见第三节）。

### 二、收成什么

一格：`SessionCache::AppPictureInHand` = 画面（`AppViewport`）+ 它的版本（`AppPictureVersion`）+ 它有没有交到控件手里（`the_widget_has_it`）。画面与版本同生共死，写它的是同一句。

一条门：`AppSession::assemble_the_view(site, world_start, TheWidgetGetsIt)` —— 唯一的装配实现，也是唯一写那一格的地方。三个调用点：常驻拍那一拍（预览的起始点，`Yes`）、`render_frame`（StartFrame，`No`）、`digest(viewport_batch)`（预览的起始点，`No`）。

那一格上两个问题，各答一件事：

- `the_picture_is_the_session_version(site)`：这一张是照会话此刻那一版装的吗（`appearance` 那一句说的就是它）。
- `the_picture_is_the_one_in_hand(site)`：控件手里那一张是会话此刻那一版吗（常驻拍那个闸）。

一个读者：`the_picture_in_hand()`（原 `the_view()`，把装配的像素对报给 `beat_viewport` 的答案）。

删掉的：`assemble_the_scene`（并进那一条门）、`the_view_of_this_call`、`note_the_picture_is_in_hand`、`picture_version_`、`the_picture_version_is_held_`、`OperatorDoor::the_one_of_this_call_is_taken` / `note_the_one_of_this_call_is_taken` / `the_one_is_taken_`、`the_view()`、`readings.view` / `cache().view`。

`appearance` 留下来了，而且两半都还答得出：`upload_identity`（帧 / 起始帧 / 预览 / 姿态号 / 编辑身份 / 实例）与 `upload_camera_matrix_sha256` 说的是"这一张是照哪一版装的"，消息里那一句"it is / it is NOT the session's current version"说的是"还是不是会话此刻那一版"。`is_the_session_version` 现在是第一个问题（版本对不对），不再把"控件收到没有"混进来 —— 那是闸的事。

### 三、为什么"交给控件了没有"这一格留下来了

它不是旧的 `the_picture_version_is_held_` 换个名字：旧的那一格记的是"版本是在交接那一刻记下的"，新的这一格记的是"这一张画面有没有交到控件手里"，与版本分开。

判据要它，删了就红：test_62 的 `ReadingForItsAnswerTest` 判的正是这一串 —— 一条读数为它的答案装配一张（`appearance` 跟着换，第 878 行），控件手里仍是上一批（第 882 行），随后点名的那一条 `beat_viewport` **必须换批**（第 890–897 行：不许把"手里已经是这一版"当成答案而整拍跳过）。没有这一格，闸只能比版本，而那一条读数装的正好是此刻这一版，于是整拍跳过、画面永远停在读数之前。test_192 与 test_185 要的是它的另一半：控件真的拿到这一版时，闸必须跳过。

### 四、判据

- test_192（8 条）：绿。改了 1 行：`picture()` 读的三格原来是 `identity` / `batch_sha256` / `frame`，而 `appearance` 的答案里那三格叫 `upload_identity` / `upload_batch_sha256` / `upload_frame` —— 前两格根本不在答案里，所以"这一次调用改了手里那一张"这一臂实际只比了会话帧。现在它比的是真那三格。不是放松：从比 1 格变成比 3 格，而且比的正是这一条臂自己那句话（"只有常驻拍与 beat_viewport 能动手里那一张"）。
- test_386（12 条）：绿，一个字节没动。
- test_420（8 条）：绿，一个字节没动。
- 快档 1488/1488、自检档 402/402、`mise run lint` rc=0（三档 `skipped=0`）。三条判据单独各跑一趟：test_192 8/8、test_386 12/12、test_420 8/8。

### 五、读数

`src/` + `tests/` 的命中数，删前 = `bfe9e158`，删后 = 这一棵：

| 名字 | 删前 | 删后 |
| --- | --- | --- |
| `assemble_the_scene` | 4 | 0 |
| `the_view_of_this_call` | 4 | 0 |
| `the_view()`（会话上那一条） | 4 | 0（剩两处是 `HostView::the_view()`，另一个类型） |
| `note_the_picture_is_in_hand` | 3 | 0 |
| `picture_version_` | 8 | 0 |
| `the_picture_version_is_held_` | 4 | 0 |
| `the_one_of_this_call_is_taken` | 5 | 0 |
| `note_the_one_of_this_call_is_taken` | 3 | 0 |
| `the_one_is_taken_` | 4 | 0 |
| `readings.view` | 3 | 0 |
| `cache().view` | 13 | 0 |
| `the_picture_is_the_one_in_hand` | 4 | 3（少的那一处是 `appearance`，它现在问另一个问题） |
| `the_picture_version` | 8 | 4（留在会话内部，改成私有） |
| `assemble_the_view` | 3 | 5（唯一的那一条门） |
| `AppPictureInHand` | 0 | 6 |
| `TheWidgetGetsIt` | 0 | 7 |
| `the_picture_is_the_session_version` | 0 | 4 |

`appearance` 那条读数交出去的格子没动（只改了消息里半句："the last assembly this session handed over" → "produced"，因为一条读数装的那一张也落进这一格），`--api-json` 两跑与账本记的一样：`mmdm_gui.exe` 111 条（`{}` 58 / `{view}` 19 / `{document}` 26 / `{document, view}` 8）、`mmdm.exe` 71 条（28 / 12 / 26 / 5）—— 一条算子都没加、没删。

### 六、清单

`migration/inputs.md` 的 298、299 两行落完（"新写法"那一列改成实际发生的事），覆盖清单里 `assemble_the_scene` 那一行改名为 `assemble_the_view`；`inputs-checklist.md` 的批 10 改成 10 行全落。

### 七、判不了什么、最可能被推翻的一个决定

- 那一格只记得一张画面。一条读数装配过之后，会话再也证不出控件手里是此刻这一版，于是下一次常驻拍会重装并重交一次 —— 哪怕这一版其实没变（改之前那种情形能跳过）。没有判据数这一笔，代价是"一次读数 + 一拍"里至多多装一次；另一种写法是格里放两张画面（最近装配的那张与最近交出去的那张）把跳过做准，但那又是"一处放两件事"。**这是最可能被推翻的一个决定**：如果哪天"读数之后那一拍不该重装"变成判据，就得回到两张。
- `TheWidgetGetsIt` 是调用者自己说的，门验不了"那些字节真的到了控件手里"。常驻拍那一处是唯一说 `Yes` 的地方，它与 `take_the_batch` 在同一个括号里。
- 门的 `world_start` 现在由每个调用者点名：常驻拍与视口批次摘要用预览那一套，渲染帧永远 StartFrame。点错了就装出另一套世界的画面，而门不会替它猜。
- 这一段没有新判据：画面那一族的每一条性质都已经有判据钉着（test_62 的交接与读数、test_185 的三读、test_192/386/420 的计数），这一票只是把它们的形状收成一处，没有多出一条要判的东西。新判据号一个也没有用掉（收尾时 main 上已经到 `test_428`）。
