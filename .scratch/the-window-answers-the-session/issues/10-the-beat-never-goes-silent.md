# 10: 常驻拍不许哑掉——世界站在游标上，或者没人让它站上去

**What to build:** 两件事，两个缺陷，同一条症状。其一，宿主能让预览那一格说"实时"而世界仍按导出那套起点跑（默认启动状态就是这个错位），于是换帧允许缓存作答，世界可以合法地留在游标之外。其二，一旦世界不在游标上，`continue_the_world_one_beat()` 第一句就静默失败，钟照响、画面不动、没有任何判词、也不会自己恢复。修完这两处：实时预览里世界永远站在游标上（换帧时站上去，或者下一拍照上），拍不会静默死掉。

**Blocked by:** None (defect found after the batch closed)

**Status:** ready-for-agent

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
