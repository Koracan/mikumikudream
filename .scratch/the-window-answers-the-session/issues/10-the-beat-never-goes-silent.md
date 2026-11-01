# 10: 常驻拍不许哑掉——世界站在游标上，或者没人让它站上去

**What to build:** 实时预览里，常驻拍每一拍都要么真的推世界，要么把世界带回到游标上再推；"世界不在游标上"这个状态不许让拍静默停住。用户按下后退帧之后，画面能看到那一帧（缓存答的），但世界留在了前一帧上，于是每一拍都被 `continue_the_world_one_beat()` 的第一句拒掉：钟在响、画面不动、鼠标也看不出反应，只有"前进一帧"或"重设实时预览"能救回来。

**Blocked by:** None (this is a defect found after the batch closed; it is a regression of the batch)

**Status:** ready-for-agent

## 现场（在用户那扇真窗口上量到的，不是推测）

- 会话：`.dsh/tda/miku.pmx`（206 根骨、物理开、substeps=2、profile=stable）+ `.dsh/lamb/lamb-long.vmd`（end=7191），preview=real-time，窗口可见。
- 冻住时：`state.frame=33`、`state.world_frame=34`、`world_results_stale=false`、`candidate_poses=0`、`gesture_bones=[]`。
- 钟仍在响：`widgets.time_view.beat_count` 1.5 秒里 4230 → 4306 → 4391（约 60/s），而 `state` 的 frame/world 三秒不动。
- 读画面**修不了它**：`widgets` 会先交一次画面（`hand_over_the_picture_now()` → 装配 → `go_to(33)`），读完之后 `world_frame` 仍是 34——这一帧由**帧缓存**作答，世界没有被带回来。
- `set_preview(name='real-time')` 能修（`switch_preview` 会把世界搬过去），"前进一帧"也能修（`go_to(34)` 之后世界回到游标上）。
- 先用算子复现的几次（摆锤；miku 在 0..4 帧；跳到 296 再后退）都没冻：那些后退都走了 `seek_world`，世界被带回了游标。冻住的那一次是**缓存作答**的那一次。

## 机制（代码事实）

- `TimelineSession::world_stands_on_the_cursor()` = `owned_stepper_ != nullptr && world_frame_ >= 0 && world_frame_ == display_frame_ && !world_results_stale_`（`src/session/timeline_world.cpp:344`）。
- `TimelineSession::continue_the_world_one_beat()`（同文件 :379）第一句就是 `if (!world_stands_on_the_cursor()) return false;`——静默、永久，没有重试，没有判词。
- 票 07 把常驻拍的条件改成"实时预览 + 窗口可见"（`AppSession::resident_loop_wanted`，`src/session/app_session_view.cpp:68`），把"世界站没站在游标上"留给 `continue_the_world_one_beat` 自己回答；票 03 允许"缓存答得了那一帧时世界可以不动"。两条各自都成立，合在一起就是这里：世界可以合法地留在游标前一帧，而拍永远推不动它。
- 票 05 的跟上每拍都装配，但装配走的 `go_to(display_frame_)` 在缓存命中时同样不搬世界——所以"任何一次调用都会把世界带回来"不成立。

## 判据（这一票不新增判据）

这批的判据决定仍然有效：不新增判据。自证写进 Report：先记下"冻结的那三格"（frame / world_frame / beat_count 两次读数），再记修好之后同一段的三格（frame 不动、world 跟上来、画面自己抖）+ 一次手动弄坏（把修复那一句注掉，读数回到冻结形状，改回来再绿）。

## 这一票的约束

- 一个动作一个函数：不许别名、不许转发包装、不许默认参数造出第二个入口。
- 修的地方不许新增第二处"跟上"：窗口那一侧仍然只有 `catch_up_to_the_session()` 一处。
- **不许削弱导出预览**：导出预览里"缓存答得了这一帧就不跑世界"是设计（ADR 0039 与票 03 的那一句），不许为了实时预览把它一起改掉。
- 播放那条路照旧。
- 修法二选一（自己判断，说清理由）：其一，实时预览里缓存不许把世界留在游标之外（`go_to` 的缓存资格带上"这份预览有没有拍"）；其二，拍自己自愈——`continue_the_world_one_beat()` 发现世界不在游标上时先把世界带到游标，再走这一拍。选哪一条都要保证：实时预览里窗口可见时，拍不会静默死掉。
- 不许碰用户正开着的那扇窗口（pid 251712、端口 1667）：要复现就自己起窗口，`--port 0`，用完关掉，别杀别人的进程。

## 已知的复现线索

- 世界领先一格的那个状态，来自一次"缓存作答"的后退：先前在帧 N 上算过（世界在 N），前进到 N+1（世界跟到 N+1），再退回 N 时缓存答了 N，世界留在 N+1。
- 我脚本化复现时缓存没有作答（世界被带回），所以复现的关键是让那一帧真的由缓存作答；用户那次是在 33/34 这种深度上发生的。若脚本一时造不出来，可以先用 `set_frame` 把一个世界已经在 N+1 的会话按回 N（例如前进一帧让世界到 N+1，再在**同一拍里**退回 N），或者直接读代码把这条路径钉住，然后在 Report 里说清楚"复现到什么程度"。
- 真窗口那一侧的量法：`state` 读 `frame`/`world_frame`/`world_results_stale`，`widgets` 读 `time_view.beat_count`（读 `widgets` 会交一次画面，但它**不会**把世界搬过来，这一点已经量过，可以放心用它看钟）。
