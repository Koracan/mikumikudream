# 04: 画面只有一个来源

**What to build:** 装配只发生一次，产物留在会话里；窗口与答案都不再各自持有一份字节。答案里不再夹带装配结果。appearance 仍是"装配并给出这一批身份"的只读请求。

**Blocked by:** 03

**Status:** claimed

- [x] 同一帧无论由哪条路点亮，交出去的那一批的身份与内容摘要逐位相同
- [x] 答案里不再有"装配过没有 / 装成了没有 / 那一批"这几个格子
- [x] 会话侧读出的那一批身份与窗口交出去的那一批逐位相同
- [x] 报告里写清：一次调用里装配发生了几次（用相位读数或等价的产品自述），并给出两条不同路径下同一帧的摘要比对

## Report

落地：分支 `t04-one-source`；`a8fe4623` 是实现（八个源文件，115+/132-），`19d8bd15` 是领票与打勾，带这份 Report 的是第三个提交。

### 现在是什么形状：一处装配，产物在会话里

- 那一批就住在会话里：`AppSession::the_view_`。写它的只有一处 —— `assemble_the_view()`（装配一次、写回会话、把会话手里那一张交出来）。读者有两个名字，因为它们问的是两件事：
  - `the_view_of_this_call()`：**这一次调用的那一张**。这一次还没装就装，装过就交同一张。一次调用开始时 `begin()` 把"手里那张属于这一次调用"这一格清掉，于是进来就问的那一位装一张，后面再问的人拿到的是同一张。
  - `the_view()`：会话此刻手里的那一张（探针那五处读它）。它不装，所以在它那里看不见装配。
- 交画面三条路：`apply_outcome` → `show_the_session_now()` → `the_view_of_this_call()`；拖时间轴（`sync_viewport_to_session`）与常驻拍（`hand_over_the_beat`）→ `assemble_the_view()`。后两条是"现在这一张"：它们不是一次会话调用，不该读到上一次调用留下的那一张。`appearance`、`digest scope=viewport_batch`、`render_frame` 读 `the_view_of_this_call()`。
- 答案里没了那八个格子（`upload_attempted` / `upload_ok` / `upload_error` / `upload_identity` / `upload_frame` / `upload_vertices` / `upload_indices` / `upload_scene`），`name_the_appearance` 与 `fill_appearance_from` 一起删掉。答案里留下的 `upload_*` 是上传账那几格（GPU 真收下那几批的记录），与"装出来那一批"是两件事，没动。
- 顺手删掉三格只由 `fill_appearance_from` 填、只有探针读的会话尺寸格（`viewport_size_known` / `viewport_width` / `viewport_height`）：它们也是那一格的副本，探针改读 `session.viewport_width()/height()`（会话本来就有这两个读者）。
- 探针那五处（`[VIEWPORT]` 的 aspect/camera/upload_frame/upload_identity、`[PIXELS]` 的 assembly 与 aspect、`[GIZMO]` 的 conclusion_upload、`[NAV]` 的 upload、`[STEP]` 的 upload/upload_vertices/upload_indices/upload_frame/upload_error、conclusion_batch_sha256）现在读 `window.session().the_view()`。行文本一个字都没改，所以读那些格子的判据读到的还是同一段文本，只是来源从答案换成了会话。
- 没动的：点名那道门（`names_the_appearance` / `take_the_naming` / `WindowSessionAccess::the_naming_is_paid`）、"窗口刚起来只让控件跟上"那条分支、常驻拍的窄路、`sync_the_widgets_now` 只管控件。那是 05/06/07 的活。

### 一次调用里装配发生了几次（相位读数 `viewport_assembly` 的调用数）

量法：两条 `phases`（`execute_operator('phases')`）之间夹一次调用，作差；先量一对相邻的 `phases`（中间什么也不夹）当校准，实测 0。所以下面每一格 = 那一次调用付掉的装配次数。探针那一路（`mmdm_gui.exe python --script`）还要再减 1：每印一次事实行，探针自己向拾取会话要一次那一批的摘要（`[GIZMO]` 的 `gizmo_upload`），那是拾取那条路的装配，不是这次调用的。这一项由后面那两行自证：`widgets` 与 `flush` 在改完之后产品一次都不装，而读数仍是 1。

夹具 `assets/fixtures/single-joint-pendulum`，导出预览（常驻拍关着），`QT_QPA_PLATFORM=offscreen`，一扇窗口：

| 那一次调用 | 之前装了几次 | 现在装了几次 |
| --- | --- | --- |
| `set_frame(13)`（改会话） | 1 | 1 |
| `appearance` | 2 | **1** |
| `digest scope=viewport_batch` | 2 | **1** |
| `flush`（它要的那一张上一笔调用已经装好，中间没有东西变过） | 2 | **0** |
| `widgets`（纯读数，不碰会话） | 1 | **0** |
| `set_preview(real-time)` | 1 | 1（这一笔之后常驻拍开始跑） |

同一件事在控制端口那条缝上（`mmdm_gui.exe --port 0`，一个请求一次调用，没有探针那 1）：

| 那一次请求 | 装配次数 |
| --- | --- |
| `set_frame(13)` | 0（只碰会话的调用不装，画面由下一个要它的人装） |
| `flush` | 1 |
| `appearance` | 2：一次是读数自己，一次是端口那道点名门之后的交画面（中间 `note_console` 起了一次调用，于是那一张要重装）。第二笔就是 05 要删的那道门，本票没动它 |

常驻拍那一拍仍然是"装配一次、交一次"：实时预览窗口上隔一段时间取两次读数，`viewport_assembly` 与 `beat_handovers` 同涨同落（一对读数：`assembly 3 / beat 3` → `35 / 35`，差 32 与 32）。一次纯会话侧的 `set_frame(20)`（不碰控件、导出预览）之后两格都不动（`39 / 39` → `39 / 39`）—— 一次只对会话负责的调用一笔都不交，那是 05 的活，这一票保持原样。

### 两条不同路径下同一帧的摘要比对

同一帧（frame 13）、同一扇窗口，四条路各读一次（控制端口，最终产物 `72bb7f38…`）：

| 路 | 身份 | 内容摘要 |
| --- | --- | --- |
| `appearance`（会话侧读数） | `frame:13/start:0/preview:start-frame/pose:14/edit:4/instances:1/vertices:24/indices:72/poses:1=14` | `aee5ec799a409d9c84c583a75b2e2a0e174a264361bcb4d348a5b6a41401148a` |
| `flush`（窗口手里那一批） | 同上 | 同上 |
| `widgets` 的 `viewport`（活控件） | 同上 | 同上 |
| `digest scope=viewport_batch` | —（这条读数只答摘要） | 同上 |

窗口探针那一跑里，同一次调用的三格（`[STEP]` 的 `upload=`、`[VIEWPORT]` 的 `scene_upload=`、以及同一行的 `conclusion_batch_sha256=`）逐位相同，而 `[GIZMO]` 那一对是**另一条路**装出来的同一帧：拾取会话为自己的拾取装配了一份，摘要与上面那份逐位相同（`upload_same=1`）：

```
[STEP] window op 2 set_frame frame=13 ... upload=frame:13/start:0/preview:start-frame/pose:27/edit:4/instances:1/vertices:24/indices:72/poses:1=27 viewport=frame:13/start:0/preview:start-frame/pose:27/edit:4/instances:1/vertices:24/indices:72/poses:1=27 upload_vertices=24 upload_indices=72 upload_frame=13 ... upload_error=- message=set_frame(13): the cursor stands at frame 13 and the world stands at frame 13 ...
[GIZMO] window op 2 ... gizmo_upload=aee5ec799a409d9c84c583a75b2e2a0e174a264361bcb4d348a5b6a41401148a conclusion_upload=frame:13/start:0/preview:start-frame/pose:27/edit:4/instances:1/vertices:24/indices:72/poses:1=27 upload_same=1
[VIEWPORT] window op 2 viewport=756x543 ... scene_frame=13 scene_upload=frame:13/start:0/preview:start-frame/pose:27/edit:4/instances:1/vertices:24/indices:72/poses:1=27 ... conclusion_batch_sha256=aee5ec799a409d9c84c583a75b2e2a0e174a264361bcb4d348a5b6a41401148a aspect=1.3922652 camera=051f71c317e5e295b2f71b08aaba6a468f85725fbd802...
[NAV] window op 2 ... assembly=051f71c317e5e295b2f71b08aaba6a468f85725fbd802d161567bde9033ec9fc picking=051f71c317e5e295b2f71b08aaba6a468f85725fbd802d161567bde9033ec9fc session=051f71c317e5e295b2f71b08aaba6a468f85725fbd802d161567bde9033ec9fc cameras_matched=1 upload=051f71c317e5e295b2f71b08aaba6a468f85725fbd802d161567bde9033ec9fc...
```

读法：控件的 `scene_upload`（交出去的那一批的身份）、探针嘴上那格 `upload`（会话手里那一张的身份）与拾取那条路自己装出来的那一份的摘要，三处是一位一位同一个串。今天这一步是结构：会话只装一次，窗口交的就是那一份，两次读之间没有第二个装配能造出第二个身份。

### 反证：这份读数会动

把"这一次已经装过"那一格换成永远重装（`the_view_of_this_call()` 只留 `return assemble_the_view();`），重编（`c767d77f…`），跑同一串读数 —— 六个格子逐格回到上表"之前"那一列（`appearance` 9、`widgets` 11、`digest` 14、`flush` 17、`appearance` 22、`widgets` 24），与这一票改之前那一份读数（同样六个值）逐位相同。改回来重编：ccache 1/1 命中，`build/mmdm.exe` 的 sha256 逐位回到 `72bb7f388403ddeb307d7ed9fed96ba555e3fdcca722708db5e15ef742f16031` —— 这一份既是整档绿那一跑读的那一份，也是上表与上面那一段引文取读数的那一份。

### 判据：一条都没碰

这一票没有新增判据（批次的口径：判据决定里"这一批不新增任何判据"），也没有动任何一条既有判据。理由是改完之后那些句子的真假没变：探针的行文本一格没改（字段名与顺序、分隔都原样），只是那几个值的来源从答案换回会话，而值本身在改动前后相同。整档 fast 在没碰一个测试文件的情况下绿（2405/2405，skipped=0）。没有一条臂被改了口径，所以没有一条臂欠"弄红"的反证；上面那一节的反证是给这张读数用的：它证明这六个数字真的被这一票改动了。

### 改了什么（逐文件）

- `src/session/app_session.h`：`AppOutcome` 删八个装配格与三个会话尺寸格；`assemble_viewport()` 换成 `assemble_the_view()` / `the_view_of_this_call()` / `the_view()`；删 `name_the_appearance` 与 `fill_appearance_from`；加 `the_view_` 与 `the_view_belongs_to_this_call_`。
- `src/session/app_session_view.cpp`：`assemble_viewport` 变成 `assemble_the_view`（写回 `the_view_` 并交出它，失败也留着那一张与它的理由）；加 `the_view_of_this_call`；`appearance()` 读 `the_view_of_this_call()`；删 `fill_appearance_from` 与 `name_the_appearance`。
- `src/session/app_session.cpp`：`begin()` 清掉"手里那张属于这一次调用"。
- `src/gui/the_catch_up_seam.cpp`：`sync_viewport_to_session` 与 `hand_over_the_beat` 走 `assemble_the_view()`；`show_the_session_now()` 走 `the_view_of_this_call()`。
- `src/gui/shell.cpp`：`apply_outcome` 的 else 分支删掉 `name_the_appearance` 与"从答案里拿那一批"，改成 `show_the_session_now()`；`the_window_just_came_up` 只剩 `outcome.command.empty()`（`!outcome.upload_attempted` 那一半随格子一起走了：那个格子只会由一条有名字的调用填上，所以它在时那一半永远是假）。
- `src/gui/window_probe.cpp`：五处读 `window.session().the_view()`；`[PIXELS]` 的 assembly 读 `session.viewport_width()/height()`。
- `src/session/digest_sources.cpp`、`src/render/render_frame_session_operator.cpp`：读 `the_view_of_this_call()`。

### 判不了什么 / 没做的

- 真窗口那条缝（截图、像素、六种走法）是 05 的自证，这一票没截图、没比像素。上面所有读数取在 `QT_QPA_PLATFORM=offscreen` 的窗口与 `--port 0` 的控制端口窗口上。
- 控制端口上 `appearance` 那一次请求仍然是 2（读数一次、点名门之后的交画面一次）。门是 05 删的，这一票没有把交画面搬到跟上那一处，也没有为它另开路。
- 常驻拍在一次正在跑的内层泵里（`flush` 的 `processEvents`、导出烘焙的嵌套泵）先装一张之后，外面那次调用的收尾会交常驻拍刚装的那一张（那一格是"手里这张属于这一次调用"）。我没有造出"实时预览 + 导出烘焙 + 常驻拍点着"的现场，所以这一条只是从代码上说得通，没有读数；05 的"跟上自己在跑"那道守卫管的就是这一格。
- `resident_assembly_.resident_instances` 仍留着装配自己那份"上一批"记录（它判这一拍的字节是不是设备上那一份），与 `the_view_.scene.instances` 是同一批字节（共享所有权，一个字节都没复制）。没有把它们合成一格：装配读它的时候正在写新的那一份，同一个 vector 会在同一个循环里被读又被写。
- 代价只记了装配的调用次数，没有记时长；这一票不判任何时长。
- 判据里没有钟、没有睡眠、没有像素比对、没有吸收机器负载的阈值（上面那张表里唯一的时间只有我那份读数脚本里的 `sleep`，它不在任何判据里）。

### 机器状态

14 逻辑核，同机另有代理在兄弟工作树里构建与跑测试；我这一边固定 `-j 10`，构建与测试从不同时跑。整档快档跑过两次：第一次在实现提交之前（2405 例，2399 过、6 skip —— 缺便携产物），第二次是下面这份读数（那 6 例不在了）。`mise run portable-build` 在整档那一次之前跑过一次，三份交付产物都在场。没有跑 `--tier full`。

### 整层读数

- 结果文件：`D:\Koracan\source\cpp\mikumikudream\.dsh\wt\04-one-source\build\test-results\20261101T064500Z-fast-j10.txt`
- 头行：`#20261101T064500Z-fast-j10 fast D:\Koracan\source\cpp\mikumikudream\.dsh\wt\04-one-source@19d8bd15 D:\Koracan\source\cpp\mikumikudream\.dsh\wt\04-one-source\build\mmdm.exe (dirty=no, branch=t04-one-source, exe-sha256=72bb7f388403ddeb307d7ed9fed96ba555e3fdcca722708db5e15ef742f16031, cpus=14, stale=no)`
- counts 行：`counts: cases=2405 passed=2405 failed=0 errored=0 skipped=0 unknown=0 => green`
- 那一跑读的 `build/mmdm.exe` 与上面反证之后重编出来的那一份逐位相同（`72bb7f38…`）。Report 这一次提交只改这一份票面文本，不碰产品，所以那一跑之后没有重跑整层。

### 写的注释（每一条的理由）

产品代码十一处，都是"名字与签名说不出来、不写就会有人照错的"那一类：

- `app_session.h` 的 `struct AppViewport` 上面那一行：这个结构原来是"一次装配的返回值"，现在是"会话手里的那一批"，不写的话下一个读者会以为它是一次性的中间物。
- `app_session.h` 三条函数各自的那一行：`assemble_the_view`（现在这一张，装配）/ `the_view_of_this_call`（这一次调用的那一张，最多装一次）/ `the_view`（只读，不装）。三个名字读者要分清"谁会装"，签名里看不出来。
- `app_session.h` 的 `the_view_` 一行与它上面那一行：为什么产物住在这里（答案与窗口不再各持一份），以及它与旁边 `resident_assembly_`（装配自己那份"上一批"记录）不是一回事 —— 这一处最容易被下一个人合并成一个。
- `app_session.h` 的 `the_view_belongs_to_this_call_` 一行：这一格的存废时间就是"一次调用恰好一幅"，不写它，下一个人会把它当成多余的缓存删掉。
- `app_session.cpp` 的 `begin()` 里那一行：为什么在这里清（一次调用只有这一处开始），以及为什么它是 `mutable`。
- `the_catch_up_seam.cpp` 两行（`sync_viewport_to_session` 与 `hand_over_the_beat`）：这两条问的是"现在这一张"，`show_the_session_now` 问的是"这一次调用的那一张"，不写这两行，两块看起来是同义词。
- `shell.cpp` 的 `apply_outcome` 那一行：画面从会话拿、一次调用只装一次、答案里一格都不夹带 —— 这三件事原来由一行 `name_the_appearance` 加一句"从答案里拿"表达，删掉之后不写就没有人知道交代在哪里。
- `window_probe.cpp` 的那一行：探针这几格现在读会话手里的那一张，不写的话读者会以为探针留了第二份。
