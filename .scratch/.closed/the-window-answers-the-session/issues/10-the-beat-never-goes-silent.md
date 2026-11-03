# 10: 常驻拍不许哑掉——世界站在游标上，或者没人让它站上去

**What to build:** 两件事，两个缺陷，同一条症状。其一，宿主能让预览那一格说"实时"而世界仍按导出那套起点跑（默认启动状态就是这个错位），于是换帧允许缓存作答，世界可以合法地留在游标之外。其二，一旦世界不在游标上，`continue_the_world_one_beat()` 第一句就静默失败，钟照响、画面不动、没有任何判词、也不会自己恢复。修完这两处：实时预览里世界永远站在游标上（换帧时站上去，或者下一拍照上），拍不会静默死掉。

**Blocked by:** None (defect found after the batch closed)

**Status:** claimed

## 现场（两个来源：用户那扇真窗口，以及照它复现出来的我自己的窗口）

用户窗口（打包构建，`.dsh/tda/miku.pmx` 206 根骨、物理开、substeps=2、profile=stable + `.dsh/lamb/lamb-long.vmd`，end=7191）：

- 冻住时 `state.frame=33`、`state.world_frame=34`、`world_results_stale=false`、`preview=real-time`、无候选姿态。
- 钟仍在响：`widgets.time_view.beat_count` 1.5 秒里 4230 → 4306 → 4391，而 frame/world 三秒不动。
- 读画面修不了它：`widgets` 会先交一次画面（装配 → `go_to(33)`），读完之后 `world_frame` 仍是 34。

我自己的新真窗口（`QT_QPA_PLATFORM=windows`、`--port 0`、未做任何设置，只用 `add_model` + `open_motion`，**没有** `new_project`）：

| 走到哪 | frame | world | pose（批次身份里那一格） | beat_count |
| --- | --- | --- | --- | --- |
| 启动（未设置过） | 0 | 0 | 0 | — |
| `set_frame(10)` | 10 | 10 | — | — |
| `step_frame(+1)` | 11 | 11 | — | — |
| `step_frame(-1)` | 10 | **11** | 82 | 70 |
| +1.2s | 10 | 11 | 82 | 111 |
| +2.4s | 10 | 11 | 82 | 153 |

同一扇窗口里 `set_preview(name='real-time')` 之后：world 11 → **10**（世界被拉回游标），此后 pose 102 → 143 继续动；再做一次"前进 + 后退"：frame=10、world=10、pose 179 → 220——**不冻**。

## 机制（三处代码，与上面读数逐条对应）

1. **起点错位**：`src/gui/shell.cpp:276-280` 在真窗口里调 `AppSession::the_host_starts_the_session_in(kPreviewRealTime)`；它（`src/session/app_session.cpp:508-513`）只写 `preview_` 与 `default_preview_` 两格，**不碰时间线的世界起点**。而时间线在 `AppSession` 构造函数打开空工程时就建好了（`src/session/timeline.cpp:185-193`，那时 `request.preview` 还是 `kPreviewExport`），于是 `world_policy_ = ExportWorldPolicy(StartFrame)`、`world_starts_over() == true`。默认状态就是：格子 real-time、世界 start-frame（真窗口上量到 token `preview:start-frame`）。
2. **缓存可以这样作答**：`TimelineSession::go_to` 里 `cache_in_play = request_.frame_cache && starts_over && !gesture_.holds()`——只有 start-frame 那套才允许缓存作答。于是后退到刚算过的一帧时 `seek_world` 根本没跑，`world_frame_` 留在 11。
3. **拍静默死掉**：`world_stands_on_the_cursor()`（`src/session/timeline_world.cpp:344`）要求 `world_frame_ == display_frame_ && !world_results_stale_`；`continue_the_world_one_beat()`（:379）第一句 `if (!world_stands_on_the_cursor()) return false;`——不点名、不重试、不恢复。
4. **为什么点一下实时预览能治**：`set_preview` → `switch_preview(CurrentState)`（`timeline_world.cpp:206,229`）把 `world_policy_` 换成 current-state → `starts_over` 变假 → **缓存从此无权作答** → 下一次 `go_to` 必须真跑世界，`seek_world` 收尾 `world_frame_ = target`（:477）把世界拉回游标 → 拍恢复；此后每次换帧都走这条路，所以不会自己复发。注意 `switch_preview(CurrentState)` 自己**不搬世界**（它的原话是 "the world was KEPT … the world frame did not move"）——治好它的是"缓存失去资格 + 世界被下一次装配带回"，不是那次调用搬了世界。

## 两处缺陷，两处修法

- **(a) 起点错位**：`the_host_starts_the_session_in(preview)` 写格子时必须让世界起点跟着对齐（走 `set_preview` 用的同一条路，别开第二个入口）。顺手审一遍别的只写格子不写起点的地方（`src/session/app_session_load.cpp:54-60 / 207-210 / 597-600` 那几处 `preview_ = `），凡是能让两者不一致的都收进同一处。
- **(b) 拍会静默死掉**：`continue_the_world_one_beat()` 发现世界不在游标上时，先把世界带到游标，再走这一拍——"走一拍"从此是"在游标上走一拍"，拍永远不会无声停摆。这样即便将来又有哪条路把世界留在游标之外，实时预览也能在下一拍自己站起来。

两条都要，理由不同：(a) 去掉你现在遇到的这个状态的来源，(b) 让"世界离开游标"不再是能杀掉预览的状态。`(b)` 不许把 `(a)` 的错位掩盖成"每拍补一刀"：修完之后默认启动状态的 token 必须是 `preview:current-state`，而不是"实时预览里每拍都在搬世界"。

## 判据（这一票不新增判据）

这批的判据决定仍然有效：不新增判据。自证写进 Report（用上面那张表）：错位状态的 token 与冻住的三格（frame / world / beat_count 两次读数 / pose 两次读数），修好之后同一段操作的同一张表（startup token 是 current-state；前进后退 world 跟着游标；pose 自己动），加一次手动弄坏（把 (a) 或 (b) 那一句注掉，读数回到冻住的形状，改回来再绿）。

## 约束

- 一个动作一个函数：不许别名、不许转发包装、不许默认参数造出第二个入口；两处修复各自只落在一个地方。
- 窗口那一侧仍然只有 `catch_up_to_the_session()` 一处跟上。
- **不许削弱导出预览**：导出预览里"缓存答得了这一帧就不跑世界"是设计（ADR 0039 与票 03 的那一句），不许为了实时预览把它一起改掉。
- 播放那条路照旧。
- 不许碰用户正开着的那扇窗口（`MikuMikuDream.exe` pid 251712、控制端口 1667、数据根 `build/dist/stage/MikuMikuDream-0.1.0-win64-portable`）：不给它发请求、不重启、不杀。自己起窗口用 `--port 0`，用完关掉。
- 复现的钥匙（已验）：新起一扇**真**窗口（`QT_QPA_PLATFORM=windows`，不要离屏，否则窗口不会把自己设成实时预览），只 `add_model` + `open_motion`（**不要** `new_project`——那一步会用格子里的实时预览重建时间线，错位就消失了），然后 `set_frame(10)`、`step_frame(+1)`、`step_frame(-1)`：应当看到 frame=10 / world=11，且 pose 在后续读数里不动。
## Report

### 落地

分支 `t10-beat`。产品与判据口径同一个提交：`10824129` `session: one place writes the preview cell and the world's start point, and a beat brings its world onto the cursor`；后面那一笔带这份 Report（只改票面）。

`mise run build` 与 `mise run portable-build` 都做过（`build/portable-build/mmdm.exe` 在场，所以 test_379 那六条不是 skip）。

### (a) 一处决定：格子与世界的起点一起落

会话在哪一份预览里，现在只有一处写：`AppSession::the_preview_is_now(name, moved, problem)`（`src/session/app_session.cpp`）。它做三件事，顺序有意义：把名字翻成世界起点（不认识的按名拒绝，什么都不写）→ 有会话时把起点交给时间线唯一那扇门 `TimelineSession::switch_preview(point)`（失败按名拒绝，什么都不写）→ 落格子。`set_preview` 与 `the_host_starts_the_session_in` 都走它，没有别名、没有转发包装、没有默认参数造出的第二个入口：宿主那一句现在只多写一格"这一台缺省在某一份预览里"（`default_preview_`），格子与世界的起点都归那一处。

宿主启动那一刻的先后：`AppSession` 构造时先开一份空工程（那时 `request.preview` 还是 export，于是世界起点是 start-frame），随后 `MainWindow` 构造里 `the_host_starts_the_session_in(kPreviewRealTime)` 走上面那一条路，把世界起点改成 current-state 并落格子 —— 于是新真窗口启动时两格就已经同话。

格子其余的写点，逐处审过（`grep 'preview_ ='` 在 `src/` 的命中；另有一处是 `properties_panel.h` 里同名的一个回调成员，与此无关）：

| 写点 | 它是什么 | 两者能不能不一致 |
| --- | --- | --- |
| `AppSession::the_preview_is_now` | 一个会话此刻在哪一份预览里（唯一那处） | 不能：世界先答应，格子才落 |
| `AppSession::the_host_starts_the_session_in` | 只写 `default_preview_`（下一份会话缺省跑哪一份） | 不是世界的格子 |
| `new_project`（`app_session_load.cpp:202/205`） | 下一份空工程用哪个起点：先写格子，再让**这一个名字**建出时间线；建不出来就把格子放回去 | 不能：两者由同一个名字出生，失败那一路退回原处 |
| `open_project`（`app_session_load.cpp:592/595`） | 同上（装载工程） | 同上 |
| `open_request` | 原来先写格子、再装载，装载失败时**格子留在新预览上而世界没动** | 原来能（唯一的漏洞），现在走那一处 |

`open_request` 的这一处是审出来的真缺陷：它原来先落格子再开，开不出来时格子已经变了而时间线还是原来那一份（"格子说 export、世界仍按 current-state 起跑"的镜像）。现在它先走 `the_preview_is_now`（名字不认识、或者世界搬不动，就不装载），装载失败时两格已经同话，判词从 "nothing was done" 改成 "nothing was loaded"（预览确实落了，而装载一件都没做）。装载失败那一路的判词仍是错误原文一句，没有加"预览落在哪"的尾巴 —— 写在这里，因为没有任何判据、也没有任何用户面路径读它。

两个 seed 写点（`new_project` / `open_project`）没有收进那一处，理由是一句行为事实：它们写格子是为了让**下一份**时间线从同一个名字出生，那一刻世界里没有要搬的东西；若走 `the_preview_is_now`，它会先把**即将被扔掉的那一份**会话搬一遍（start-frame 那个方向就是旧工程从起始帧重放到游标，几秒的冻结）。它们的不一致在结构上不存在（同名字出生 + 失败退回），所以留在原地。

### (b) 一拍是"在游标上走一拍"

`TimelineSession::continue_the_world_one_beat()`（`src/session/timeline_world.cpp`）开头那一句从"不站在游标上就返回 false"改成：世界不在游标上时先 `go_to(display_frame_)` —— 移动游标那一条唯一的路，游标本来就在那一帧上，于是它只搬世界 —— 然后再走这一拍；带过来之后仍然不站在游标上（或者那一步自己失败）才返回 false。于是"走一拍"从"世界恰好站在游标上才走"变成"在游标上走一拍"。

这条修复落在同一个地方，没有新入口：它用的是 `go_to`，游标一格没动（`stand_on` 收到的是它已经站着的那一帧，所以候选姿态也不被丢），也没有多出第二个同步点。

### 同一段操作的同一张表（一扇真窗口，`QT_QPA_PLATFORM=windows`、`--port 0`，只 `add_model` + `open_motion`，没有 `new_project`）

每一次读数都是单独一次只读请求，所以读到的就是上一次请求收尾时窗口的样子；token 是 `widgets.viewport.identity`，pose 是它里面那一格。

修之前（`7660b666` 那一份树，`build/t10-before.txt`）：

| 走到哪 | frame | world | token | pose | beat_count | beat_handovers |
| --- | --- | --- | --- | --- | --- | --- |
| 启动（未设置过） | 0 | 0 | `preview:start-frame` | 12 | 5 | 5 |
| `set_frame(10)` | 10 | 10 | `preview:start-frame` | 40 | 14 | 14 |
| `step_frame(+1)` | 11 | 11 | `preview:start-frame` | 59 | 23 | 23 |
| `step_frame(-1)` | 10 | **11** | `preview:start-frame` | 68 | 33 | 27 |
| +1.2s | 10 | 11 | `preview:start-frame` | 68 | 76 | 27 |
| +2.4s | 10 | 11 | `preview:start-frame` | 68 | 115 | 27 |
| `set_preview(name='real-time')` | 10 | 10 | `preview:current-state` | 75 | 123 | 33 |
| `step_frame(+1)` | 11 | 11 | `preview:current-state` | 85 | 132 | 42 |
| `step_frame(-1)` | 10 | 10 | `preview:current-state` | 94 | 140 | 50 |
| +1.2s | 10 | 10 | `preview:current-state` | 135 | 181 | 91 |

修之后（`10824129` 那一份树，`build/t10-after.txt`）：

| 走到哪 | frame | world | token | pose | beat_count | beat_handovers |
| --- | --- | --- | --- | --- | --- | --- |
| 启动（未设置过） | 0 | 0 | `preview:current-state` | 8 | 6 | 6 |
| `set_frame(10)` | 10 | 10 | `preview:current-state` | 27 | 15 | 15 |
| `step_frame(+1)` | 11 | 11 | `preview:current-state` | 36 | 23 | 23 |
| `step_frame(-1)` | 10 | **10** | `preview:current-state` | 46 | 32 | 32 |
| +1.2s | 10 | 10 | `preview:current-state` | 91 | 77 | 77 |
| +2.4s | 10 | 10 | `preview:current-state` | 133 | 119 | 119 |
| `set_preview(name='real-time')` | 10 | 10 | `preview:current-state` | 144 | 130 | 130 |
| `step_frame(+1)` | 11 | 11 | `preview:current-state` | 156 | 141 | 141 |
| `step_frame(-1)` | 10 | 10 | `preview:current-state` | 168 | 152 | 152 |
| +1.2s | 10 | 10 | `preview:current-state` | 210 | 194 | 194 |

三句话：

- 启动那两格现在就同话（格子 real-time、世界起点 current-state，token 自己说 `preview:current-state`），所以"默认状态"不再是一个错位状态。
- 前进后退之后世界等于游标（10/10），pose 在自己动（46 → 91 → 133），`beat_handovers` 与 `beat_count` 逐格相等 —— 每一拍都交了一幅，没有一拍白响。
- `set_preview(real-time)` 在这一跑里不再是"治病的那一下"：它前后是同一个形状（144 相对 133 只是又多走了几拍）。

### 拍没有变成"每拍补一刀"（读同一扇窗口的相位账）

修好之后那扇窗口里，`step_frame(-1)` 之后到 +2.4s 之间走了 87 拍（beat_count 32 → 119）：

| 相位 | 在 `step_frame(-1)` 之后 | +2.4s | 差 |
| --- | --- | --- | --- |
| `evaluation_replay` | 10 | 10 | **0** |
| `real_time_world_advance` | 36 | 122 | +86（每拍一次，就是这一拍本身） |
| `viewport_beat_hand_over` | 36 | 122 | +86 |

读法：那 87 拍里一拍都没有跑 `go_to`（跑了就至少有一次 `evaluation_replay` —— `go_to` 的寻道那一趟记在那一格上）。也就是说 (b) 那句在默认启动状态下一拍都没开火：世界本来就站在游标上，因为 (a) 已经把它放对了。

### 手动弄坏（两次；两次改回来时都逐字节回到同一份产物）

一、把 (a) 那一句改回原来那两行（`default_preview_ = preview; preview_ = preview;`，只落格子不碰世界），重编（`build/mmdm_gui.exe` `5efcab90…`），同一段操作：

| 走到哪 | frame | world | token | pose | beat_count | beat_handovers |
| --- | --- | --- | --- | --- | --- | --- |
| 启动 | 0 | 0 | `preview:start-frame` | 12 | 5 | 5 |
| `set_frame(10)` | 10 | 10 | `preview:start-frame` | 40 | 14 | 14 |
| `step_frame(+1)` | 11 | 11 | `preview:start-frame` | 61 | 24 | 24 |
| `step_frame(-1)` | 10 | **11** | `preview:start-frame` | 68 | 35 | 27 |
| +1.2s | 10 | 11 | `preview:start-frame` | 68 | 80 | 27 |
| +2.4s | 10 | 11 | `preview:start-frame` | 68 | 121 | 27 |

冻住的那三格（frame 10 / world 11 / pose 68）两次读数一模一样，钟照响（35 → 80 → 121）而 `beat_handovers` 停在 27；同一跑里 `evaluation_replay` 8 → 8、`real_time_world_advance` 27 → 27（`build/t10-break-a.txt`）。改回来重编：`build/mmdm_gui.exe` 逐字节回到 `84c918be…`，`build/mmdm.exe` `fc05b261…`，`build/same_frame_beat_test.exe` `025d73c2…`（三份都与弄坏之前那一份相同）。

二、把 (b) 那一句改回"不站在游标上就返回 false"，重编，读会话自己的器械（`same_frame_beat_test.exe --model assets/fixtures/deform-after-physics.pmx --motion assets/fixtures/deform-after-physics.vmd --frame 30`）：

```
BEAT name=world-off-the-cursor advanced=0 fk=0 write_backs=0 after_physics=0 same_frame=1 edit_unchanged=0 on_cursor=0 pose=4dedcca7…
```

—— 世界不在游标上时那一拍什么都没做：没有推进、一次求值都没有、画面与没走过那一拍的那一段逐位相同（`4dedcca7…` 正是 `another-frame` 那一行的 pose）。改回来重编，同一行：

```
BEAT name=world-off-the-cursor advanced=1 fk=1 write_backs=2 after_physics=2 same_frame=1 edit_unchanged=0 on_cursor=0 pose=017b48e7…
```

—— 那一拍先把世界带到游标（整趟求值一次：fk=1；写回与写回之后那两趟各一次），再走这一拍，画面动了；而"拍开始前世界不在游标上"仍由同一行的 `on_cursor=0` 说出来。

两件弄坏合起来说清了一件事：(b) 给不了 (a) 打掩护。第一跑里 (b) 是在的，(a) 一坏，冻住的形状整张回来了 —— 因为 (b) 把世界带到游标用的就是 `go_to`，而 start-frame 那一份世界里 `go_to` 让帧缓存作答（ADR 0039 那句"缓存答得了这一帧，世界可以不动"），世界照旧不动，这一拍照旧没有东西可推。把 (a) 修好，(b) 在默认状态下一拍都不用开火。

### 导出预览没有被削弱（同一扇修好之后的窗口）

| 那一步 | frame | world | token |
| --- | --- | --- | --- |
| `set_preview(name='export')` | 0 | 0 | `preview:start-frame` |
| `set_frame(3)` | 3 | 3 | `preview:start-frame` |
| `set_frame(12)` | 12 | 12 | `preview:start-frame` |
| `set_frame(3)`（这一帧算过） | 3 | **12** | `preview:start-frame` |

导出预览里缓存答得了那一帧时世界一步没走 —— 这条规矩一格没动（`build/t10-beat.txt`）。播放那条路这一票没有碰（播放走 `advance()` → `go_to`）；(b) 只在"世界不在游标上"时多走一步 `go_to`，而实时预览里 `go_to` 本来就不查缓存。

### 判据：改了一句句子，没有新增判据

`tests/test_176_the_same_frame_beat.py` 里"世界不站在游标上时那一拍根本没有发生"那几句（docstring 第四条与 `judge` 里三句）改成事实：

- 原来拦什么：世界不在游标上时那一拍不许发生（advanced=0、三格计数全 0、画面不动）。
- 现在拦什么：那一拍先把它带到游标再走（advanced=1、FK 那一趟至少 1 次 —— 带过去要先求值那一帧），而"拍开始前世界不在游标上"仍由 `on_cursor` 那一格说。
- 反证：上面第二次手动弄坏就是这一句的反证 —— 把 (b) 注掉，这一行就是 `advanced=0 fk=0 write_backs=0 after_physics=0`。

这一臂今天的判定由两条测试拿着（每一段都在 / 同帧那一拍重跑整趟求值必须红），这一行是读数不是臂 —— 本票没有给它加臂，也没有加任何新判据。

### 写的注释（每条的理由）

- `src/session/app_session.h` 那一行（`the_preview_is_now`）：名字里看不出"它同时写格子与世界的起点"，不写就会被下一个人当成第二个 `switch_preview` 而各写一份。
- `src/session/timeline_world.cpp` 那两行（一拍开头）：为什么"走一拍"要先走一次 `go_to`，读代码看不出来；而不写就会被改回"不站在游标上就返回 false" —— 那正是这一票要收掉的静默失败。
- 没有别的注释。产品侧其余改动（`set_preview`、`the_host_starts_the_session_in`、`open_request`）都是把同一件事挪进那一处，读代码即见。

### 判不了的 / 没做的

- (b) 在真窗口里没有一段"只有它开火"的读数：修好 (a) 之后，实时预览里把世界留在游标之外的那几条路（导出预览的缓存作答、一次碰得到物理的编辑）都会在下一次装配或跟上里被带回游标，所以窗口上量不到"只有一拍能救"的现场。上面第二条手动弄坏是会话器械（`same_frame_beat_test.exe`，产品自己的 `TimelineSession`）上的读数，不是窗口那一格。
- 第一次手动弄坏里"(b) 也没能把世界带回来"的原因（帧缓存在 start-frame 预览里作答）是由产品自己的规矩（ADR 0039）推出来的，不是那一跑直接量到的：那一跑直接量到的是 `beat_handovers` 与两格相位计数一格不动（也就是那一拍没有推进、也没有跑寻道）。缓存作答本身在同一扇窗口的 `export-3-cached` 那一行上量到了（cursor 3 / world 12），两条合起来才是我写的这一句。
- `open_request` 装载失败那一路的判词仍只说装载（现在格子已经落在新预览上）。改它要多一句用户面文本，而没有任何判据与路径读它，所以留着。
- `new_project` / `open_project` 里那两个 seed 写点没有收进 `the_preview_is_now`（理由见第一节）；它们的不一致由"同名出生 + 失败退回"排除，不是由一处写排除。
- 只在"动作之后多久之内看见"上判的那一族判据这一批已经删了，这一票没有再立。

### 机器状态与交付那一跑

14 逻辑核，这一票只有我一个人在这台机器上跑；构建与测试从不同时跑，测试一律 `-j 10`。真窗口那几跑在 `QT_QPA_PLATFORM=windows` 上，每一跑只开一扇窗口（`--port 0`，`MMDM_DATA_DIR` 指向自己这棵树里的 `build/`），读完就 `terminate`；没有碰用户那扇窗口（pid 251712、端口 1667）一次。

所有读数都是同一扇窗口里"前后两次只读请求"的差，不报速率、不设时长上界；窗口那几跑的读数脚本在 `build/` 下（`t10-drive.py` 与它跑出来的 `t10-before.txt` / `t10-after.txt` / `t10-break-a.txt` / `t10-beat.txt` / `t10-break-b.txt` / `t10-beat-restored.txt`），不进树、不进判据。`+1.2s` 那两次读数之间脚本自己 `sleep` 了一下 —— 那是"给钟几拍"，判据不读它，也不拿它断言任何时长。

交付那一跑（`10824129` 的代码；那一跑跑在 `dirty=yes` 的树上，因为票面当时还没提交 —— 这一条绿属于这份代码）：

```
#20261101T132121Z-fast-j10 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\10-the-beat-never-silent@10824129 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\10-the-beat-never-silent\build\mmdm.exe (dirty=yes, branch=t10-beat, exe-sha256=fc05b261d1ce0510321a1dfdc58ebd275a65e21c2f50b825fd7ad409870c78a9, cpus=14, stale=no)
counts: cases=2379 passed=2379 failed=0 errored=0 skipped=0 unknown=0 => green
```

这一跑量的是 `build/mmdm.exe`（命令行那一支，窗口那一份代码不在它里面，所以它一格没动）；窗口那一路的读数是同一份工作树里的 `build/mmdm_gui.exe`（`84c918be…`）。带这份 Report 的那一笔只改票面，`git diff --stat 10824129 HEAD -- src/ tests/` 是空的，所以那一条绿仍是这份代码的绿。
`dirty=no` 的那一跑（票面提交之后，同一份代码同一份 exe）：

```
#20261101T132821Z-fast-j10 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\10-the-beat-never-silent@136c922d D:\Koracan\source\cpp\mikumikudream\.dsh\wt\10-the-beat-never-silent\build\mmdm.exe (dirty=no, branch=t10-beat, exe-sha256=fc05b261d1ce0510321a1dfdc58ebd275a65e21c2f50b825fd7ad409870c78a9, cpus=14, stale=no)
counts: cases=2379 passed=2379 failed=0 errored=0 skipped=0 unknown=0 => green
```

两次的 `exe-sha256` 相同（`fc05b261…`），所以它们是同一份代码的两次读数。`mise run lint` 也跑过（rc=0）。

