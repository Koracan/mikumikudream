# 04: 视口与时间轴真的绑在会话上（真像素尺寸 + 上传账本 + 帧变/编辑后重传）

**What to build:** 默认窗口的视口画的是**这个会话当前帧**的蒙皮结果，时间轴控件挂的是**同一个**会话；视口的像素尺寸改用**真控件几何**（票 01/02 那个固定 1280x800 的临时值撤掉），并把 `Viewport::uploads()` 的**真上传账本**变成判据。

**Blocked by:** 03

**Status:** done

## 为什么

票 01 如实登记了两条偏离：装配尺寸固定 1280x800、"画面跟着动"用的是**要上传的那批字节**的 sha256（因为 offscreen 拿不到 RHI，上传账本是空的）。本票把视口与时间轴真的绑在 03 归一之后的那**一份**会话上，并在**真窗口**里用真上传账本与真控件像素判一遍。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/app_session.{h,cpp}`（改） | 装配用**真控件像素**（由调用方把视口尺寸交给会话，不再是常数）；帧变 / 编辑 / 撤销之后按同一帧重装配 |
| `src/gui/shell.{h,cpp}`（改） | 每次命令之后把结论里那份 `ViewportScene` 交给视口（唯一次 `set_scene`）；时间轴 `attach_session(会话, start, end, initial)` |
| `src/gui/timeline_panel.{h,cpp}`（可能改） | 如果 03/02 之后还缺"末帧现读"这条，就在 `sync_range_from_session()` 里补齐（**不许**新建第二份帧计数） |
| `src/gui/main.cpp`（改） | 探针打印真控件像素与 `uploads()` 的账；真窗口模式（`--viewport-render` 那条路）与 --window-probe 的口径对齐 |
| `tests/test_62_viewport_timeline_binding.py`（新） | 正控 + 失败路径 + 两条反证 |
| `docs/build/qt-gui.md`（追加一节） | 视口/时间轴与会话的绑定、真窗口怎么手工看、判据在哪 |

## 验收清单

- [ ] **真窗口**（`QT_QPA_PLATFORM=windows`）下：`initialize()` 的 D3D11 断言照旧；擦洗到第 5 帧之后 `Viewport::uploads()` 的**次数与指纹都变**（"画面跟着动"在真上传层成立）；`新建工程` 之后视口清空（不上传、不留旧画面）。
- [ ] **offscreen** 下探针仍判"要上传的那批字节"，但**尺寸取真控件像素**（探针打印 `viewport=WxH` 并与 `--viewport-dump` 同一口径对账）；把尺寸改回常数 ⇒ 判据红。
- [ ] 时间轴：擦洗第 N 帧 == 从起始帧连续跑到第 N 帧（ADR-0009）；播放的每一滴答走 `TimelineSession::advance()`；**末帧现读**（编辑删掉末帧的键之后时间轴范围跟着变）；帧缓存关掉（`--no-frame-cache`）逐字节相同（复用票 15 的判据，别另写一份）。
- [ ] 帧变 / 编辑 / 撤销之后：视口拿到的是**同一帧重算**过的字节（编辑让缓存与世界作废 ⇒ 必须重装配），不是编辑前那份。
- [ ] 失败路径（用例）：没有会话就装配 ⇒ 点名拒绝；帧越界 ⇒ 点名拒绝；offscreen 下要真上传账本 ⇒ 点名说清"要真窗口"（不许静默给空账本当成绿）。
- [ ] 反证（真做：改源码 → 重建 → 红 → 还原 → 重建 → 绿），至少两条、共用同一个判据函数：
      A 让 `set_scene` 早于帧号更新（交出去的是**旧帧**的字节）⇒ 「帧变之后指纹必须变」红；
      B 让时间轴自己数帧（不同步会话）⇒ 「擦洗之后控件帧 == 会话帧」红。
- [ ] 契约：`key_widgets()` 若新增控件就全仓更新 `key widgets=13` / `13/13` 的每一处钉（含便携包用例与 `docs/build/*.md`），并在票面解释每处数字变化；动作清单不动；不许新增 skip。
- [ ] 上限：`导出烘焙 VMD`（票 05）继续点名拒绝。
- [ ] 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面贴原始行 + 计数账。

## 纪律

1. **一份 Scene、一套蒙皮**：视口几何只能来自求值器自己的蒙皮结果（`SkeletonEvaluator::skin` 经 `build_viewport_scene_from_session()` 这**唯一**一处装配）。第二套蒙皮实现是缺陷。
2. **ADR-0010**：交付面零开销 —— 本票只动"看见"的那一层，不碰导出。
3. 真窗口那条路要**手工看一次**并把看到的写进票面（做了什么 / 没做什么）。
4. 有源码改动就重新构建；日志仓库相对；miku / lamb 缺了就**红**（不 skip、不提交）。

## 提示

- 装配与账：`src/gui/viewport_scene.h` 的 `build_viewport_scene_from_session()` / `ViewportScene`；`src/gui/gizmo_session.h` 的 `upload_evidence_of()`、`assemble_upload_scene()`。
- 控件那一侧：`src/gui/viewport.h`（`set_scene` / `set_rhi_policy` / `report()` / `uploads()`）、`src/gui/timeline_panel.h`（`attach_session` / `set_frame` / `tick`）。
- 真窗口的既有形状：`src/gui/viewport_cli.cpp` 的 `ViewportMode::Render`、`src/gui/gizmo_cli.cpp` 的真窗口那一段。


## Comments（实现轮；分支 `impl/gui04-viewport-timeline-binding`；worktree `.dsh/wt/t-gui04`）

**基线**：`master` @ `1a35fb3`（worktree 从它开出来）。台账：这一轮里**主检出**的
HEAD 自己从 `1a35fb3` 走到了 `39deaf2`（= 票 03 的验收提交）—— **不是我动的**，我这一轮
只跑过 `git worktree add` 与只读的 `git status/log`；三个旧 worktree（t-gui01/02/03）也没动。

**实现 commit**：`af136cf`（全 sha `af136cf9a3231074f9dd4e338f3648370183536e`；本文件之外的全部改动）
**票面 commit**：本文件的那一个提交（票面装不下它自己的 sha —— 回报里给出）

### 1. 做法（一句话一件事）

* **真控件像素**：`MainWindow::sync_viewport_size()` 在**每条命令之前**把视口控件自己的
  `width()/height()` 交给会话（`AppSession::set_viewport_size()`），装配
  （`AppSession::assemble_viewport()` → `build_viewport_scene_from_session()`）用的就是这一对；
  窗口缩放时 `resizeEvent` 再交一次（**不**重发命令）。票 01 的 `kAppSessionViewportWidth/Height`
  （1280x800）**从装配这条路上撤掉了**：那两个数只剩一处用途 —— **拾取/操作器会话**（GizmoSession）的像素空间
  （见 §7 的披露）。
* **唯一一处装配**：`AppSession::assemble_viewport()`（纯读、点名失败）+ 它的**命令**形状
  `assemble_viewport_command()`（`--window-op assemble`）；每条命令之后
  `apply_outcome()` 把结论里那份 `ViewportScene` 交给视口（**最多一次** `set_scene`，
  见 §6 的去重）。
* **时间轴**：`attach_session(会话, start, end, initial)` 每次刷新都来一遍；播放的每一滴答走
  `TimelineSession::advance()`（票 15 的 tick 从 `go_to(上一帧+1)` 换成它，边界语义一个字没变）；
  末帧**现读**（`sync_range_from_session()` 每个 `refresh()` 看一次
  `Scene::timeline.end`）；**人**拖滑块 / 每一滴答之后
  `TimelinePanel::set_scrub_callback` → `MainWindow::sync_viewport_to_session()` 把
  **会话此刻那一帧**的字节交给视口（**不是**命令：不追加日志行）。
* **真窗口**：`--window-probe` 在非 offscreen 平台上先 `set_rhi_policy(request, enforce=true)`
  （必须在 `show()` 之前），`show()+settle` 之后等 `initialize()` + 至少一帧；
  **每条 op 之后等一次真的上传**（`MainWindow::flush_viewport_uploads()`；超时 ⇒ 点名 + rc=1），
  然后打 `[VIEWPORT]` 行与 `[TIMELINE]` 行。offscreen 下账本必然是空的：那一格印
  `ledger=unavailable(offscreen)`，而且 `ledger` 那条 op **点名拒绝**。
* **两个新 op**（**不是**菜单动作）：`assemble` / `ledger` / `play:<滴答数>`
  （后者**真的**驱动控件：`play()` → `tick() × n` → `pause()`）。

### 2. 交付物（与票面那张表的差）

| 票面写的 | 实际 |
|---|---|
| `src/gui/app_session.{h,cpp}` | 加了 `set_viewport_size()` / `assemble_viewport()`（+ 命令形状）/ `viewport_ledger()` / `note_playback()` + 两个 op + 一个注入（`$MMDM_WINDOW_NO_FRAME_CACHE`） |
| `src/gui/shell.{h,cpp}` | `sync_viewport_size` / `sync_viewport_to_session` / `flush_viewport_uploads` / `wait_for_viewport_frames` / `viewport_ledger()` / `resizeEvent` + 时间轴回调接线 + 两个 op 的分派 |
| `src/gui/timeline_panel.{h,cpp}` | `tick()` 换成 `advance()` + `set_scrub_callback()`（"末帧现读"票 36 已经做在 `sync_range_from_session()` 里，本票**没有**再写第二份） |
| `src/gui/main.cpp` | 探针的真窗口那条路（后端断言 + 等上传）+ 每条 op 的 `[VIEWPORT]` / `[TIMELINE]` 两行 + 汇总行的 `viewport=WxH uploads=N ledger=…`；`--help` 补三个 op |
| `tests/test_62_viewport_timeline_binding.py`（新） | 24 条（正控 + 失败路径 + **三条**反证共用的判据函数） |
| `docs/build/qt-gui.md`（追加一节） | "视口与时间轴真的绑在会话上（票 04）"六小节：真控件像素 / 两行新字据与新 op / 真窗口怎么跑 / 时间轴与视口的绑定 / **实测到并修掉的假绿** / 注入与判据 |
| ——（票面没列） | `src/gui/timeline.{{h,cpp}}`：`ensure_evaluation_at()`（§6 的那个产品缺陷修复） |
| ——（票面没列） | `src/gui/viewport_scene.cpp`：装配**之前**调 `ensure_evaluation_at()`（唯一入口） |

### 3. 逐条验收（原始输出）

**① 真窗口（`QT_QPA_PLATFORM=windows`）：D3D11 断言照旧；擦到第 5 帧之后上传次数与指纹都变；新建工程之后视口清空**

```text
$ set QT_QPA_PLATFORM=windows && build\mmdm_gui.exe --window-probe \
    --window-op open-model:assets\fixtures\single-joint-pendulum.pmx \
    --window-op open-motion:assets\fixtures\single-joint-pendulum.vmd \
    --window-op frame:5 --window-op ledger \
    --window-op trigger:mmdm_action_new_project --window-op ledger
[INFO] gui window probe: platform=windows window=1280x800 viewport=750x651 key widgets=13/13 menus=File,Edit,View,Help
[OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) 130T GPU (16GB)" vendor=0x8086 device=0x7d51 type=unknown env.QT_WIDGETS_RHI_BACKEND=<unset> … instances=0 vertices=0 triangles=0 scene_fingerprint=
[VIEWPORT] window op 1 viewport=750x651 session_frame=0 … uploads=2 upload_fingerprint=459c46be…e21167b4 upload_frame=0 upload_vertex_bytes=576 dirty=0 ledger=real flushed=0
[VIEWPORT] window op 2 viewport=750x651 session_frame=5 … uploads=3 upload_fingerprint=1f65c5ff…2c374a2 upload_frame=5 upload_vertex_bytes=576 dirty=0 ledger=real flushed=1
[STEP] window op 3 ledger ok=1 status=ok … message=上传账本（Viewport::uploads()，platform=windows）：**真的**上传了 3 次；第一次指纹 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855；最后一次指纹 1f65c5fffcdf58ab2fd099218bc6cd8e3feab725403b93fbc7b8de0642c374a2（scene 帧 5、顶点 576 字节）；指纹变过=yes
[STEP] window op 4 trigger:mmdm_action_new_project ok=1 status=ok … message=新建工程：会话回到空（模型 / 动作 / 撤销栈 / 选择都清掉）
[VIEWPORT] window op 4 viewport=750x651 session_frame=-1 scene_frame=0 scene_upload=- conclusion_upload=- aspect=1.60000002 … uploads=4 upload_fingerprint=e3b0c442…52b855 upload_frame=0 upload_vertex_bytes=0 dirty=0 ledger=real flushed=1
[STEP] window op 5 ledger ok=1 status=ok … message=上传账本（… platform=windows）：**真的**上传了 4 次；第一次指纹 e3b0c442…52b855；最后一次指纹 e3b0c442…52b855（scene 帧 0、顶点 0 字节）；指纹变过=no
[OK] gui window probe: actions=14 ops=6 log_lines=6 viewport=750x651 uploads=4 ledger=real（每条 trigger 恰好一行；会话状态、要上传的那批字节的 sha256 与真上传账本见上）
```

* 次数：open-motion **2** → frame:5 **3**（多传一次）；指纹：`459c46be…` → `1f65c5ff…`（**次数与指纹都变**）。
  （open-model 那一次的 2 = 开场那次**空**场景 + 模型那一次；open-motion 与 ledger 这两条命令**没有**换字节 ⇒
  按 §6 的去重**不重传** —— 所以这两个数不是「命令数」。）
* `新建工程` 之后：控件手里那份是空场景（`scene_upload=-`），账本最后一批是
  `e3b0c442…` = `sha256(空)`、`upload_vertex_bytes=0` —— **旧几何一个字节都不在里面**。
  如实说："清空"这件事本身也要让 GPU 看见（重传一次 0 字节的批），这不是"没上传"。
* 汇总行里 `viewport=750x651` 就是控件自己的几何（离线是 `718x665` —— 两条都**不是** 1280x800）。

**② offscreen：探针判"要上传的那批字节"、尺寸取真控件像素（`viewport=WxH` 与 `--viewport-dump` 同一口径对账）**

```text
$ mmdm_gui --smoke-test
[OK]   mmdm_viewport [视口占位]: visible=1 size=718x665
$ mmdm_gui --window-probe --window-op open-model:assets/fixtures/single-joint-pendulum.pmx \
    --window-op open-motion:assets/fixtures/single-joint-pendulum.vmd --window-op frame:5
[INFO] gui window probe: platform=offscreen window=1280x800 viewport=718x665 key widgets=13/13 …
[VIEWPORT] window op 2 viewport=718x665 session_frame=5 scene_frame=5 scene_upload=1f65c5ff… \
    conclusion_frame=5 conclusion_upload=1f65c5ff… aspect=1.07969928 camera=c73b4ca8…c7826a \
    uploads=0 upload_fingerprint=- upload_frame=0 upload_vertex_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
$ mmdm_gui --viewport-dump build/…/dump-5.json --model assets/fixtures/single-joint-pendulum.pmx \
    --motion assets/fixtures/single-joint-pendulum.vmd --frame 5 --viewport-size 718x665
[INFO] viewport: camera source=motion(…) from_track=true frame=5 … aspect=1.07969928 camera_matrix_sha256=c73b4ca8…c7826a
```

* 探针的 `viewport=718x665` == 冒烟里 `mmdm_viewport` 的 `size=718x665`
  （**两条独立来源**：一条是控件自己的尺寸，一条是探针报的）；`aspect`/`camera` 与
  `--viewport-dump --viewport-size 718x665` **逐字相同**（两边都是会话相机的唯一实现）。
  真窗口那一组是 `750x651`（aspect `1.15207374`）—— 同一份判据，两组数都对上了。
* offscreen 的账本那一格是 `unavailable(offscreen)`，`uploads=0` —— **不假装传过了**。
* `把尺寸改回常数 ⇒ 判据红`：见 §4 的反证 C。

**③ 时间轴：擦洗 == 连续跑到（ADR-0009）/ 播放走 advance() / 末帧现读 / 帧缓存关掉逐字节相同**

* `test_scrubbing_to_n_equals_running_from_the_start_to_n`：`direct = frame:5` 的
  `conclusion_upload` == `walked = frame:1..5` 的最后一条（逐字）；
  `frame:5, frame:8, frame:5` 之后交出去的**也是第 5 帧那一批**（这条在本轮**先红过**，见 §6）。
* `test_playback_advances_the_session_and_the_viewport_follows`：`play:3` 之后
  `[STEP] … message=播放：时间轴控件跑了 3 个滴答（每一滴答走 TimelineSession::advance()），游标 5 -> 8；
  会话现在停在第 8 帧（控件的游标 == 会话那一帧 = 1；播放到末尾会暂停，不回绕也不越界）`，
  `[TIMELINE] … frame=8 session_frame=8 matched=1 playing=0`，而且视口的字节跟着换了。
* `test_playback_pauses_at_the_live_end`：`frame:40` + `play:3` ⇒ 游标留在 40、
  `playing=0`（不回绕、不越界）。
* `test_the_live_end_follows_the_edit`（`$MMDM_TIMELINE_SHRINK_LAST_FRAME=1`，miku +
  `assets/fixtures/shrinkable-tail.vmd`）：没有注入时 `[TIMELINE] … end=620 load_end=620`；
  注入之后 `end=615` ⇒ **范围跟着那次删除变了**。
* `test_the_frame_cache_only_accelerates_bit_for_bit`（**复用票 15 的判据**）：同一条 op 脚本
  （`frame:5, frame:8, frame:2, frame:5`）带 / 不带 `$MMDM_WINDOW_NO_FRAME_CACHE=1` 跑两遍，
  两串 `conclusion_upload` **逐字相同**。

**④ 帧变 / 编辑 / 撤销之后同一帧重算再装配**

```text
$ … --window-op select:1 --window-op frame:0 --window-op pose:pz:2 --window-op undo --window-op redo
op 3 frame:0          conclusion_upload=459c46be…   （frame 0）
op 4 pose:pz:2        conclusion_upload=71535745…   ← 编辑之后**变了**（经写回缝的 motion_set_key）
op 5 undo             conclusion_upload=459c46be…   ← **逐字节**回到改之前那一份
op 6 redo             conclusion_upload=71535745…   ← 再回到改之后那一份
```

* 每一步都过判据函数（帧号 = 会话那一帧；控件手里的字节 == 结论里的字节；帧变了字节必须变）。

**⑤ 失败路径（每条都点名）**

```text
$ mmdm_gui --window-probe --window-op assemble
[STEP] window op 0 assemble ok=0 status=refused … message=装配（视口要上传的那批字节）被拒绝：还没有会话 —— 没有东西可画（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）  （rc=1）
$ … --window-op frame:41
[STEP] window op 2 frame:41 ok=0 status=refused … message=set_frame(41) 被拒绝：[FAIL] timeline: 第 41 帧不在 [start, end] = [0, 40] 里…  （rc=1，会话留在第 0 帧）
$ … --window-op play:3   （没有会话）
[STEP] window op 0 play:3 ok=0 status=refused … message=播放：还没有会话（先 File → 新建工程 / 导入 PMX · VMD）—— 3 个滴答没有东西可推…  （rc=1）
$ … --window-op frame:5 --window-op ledger   （offscreen）
[STEP] window op 3 ledger ok=0 status=refused … message=上传账本（Viewport::uploads()）要**真窗口**：现在是**无头**（platform=offscreen）—— offscreen 平台插件没有 RhiBasedRendering 能力 ⇒ 视口拿不到 RHI ⇒ **一次上传都不会发生**，账本必然是空的。空账本**不是**绿（无头下「画面跟着动」只能判**要上传的那批字节**的 sha256）。要读真账本：set QT_QPA_PLATFORM=windows 再跑同一条 --window-probe（…）  （rc=1）
$ … --window-op play:0
[FAIL] --window-op：op 'play:0' 认不出来：play 要给一个**正**的滴答数：play:<n>（拿到 '0'）。语法：trigger:<动作稳定名> | … | assemble | ledger | play:<滴答数>   （rc=2）
```

**⑥ 契约：`key_widgets()` 一个字没加（13/13）；动作清单一个字没动；票 05 继续点名拒绝**

```text
$ mmdm_gui --smoke-test
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help
$ … --window-op trigger:mmdm_action_export_baked_vmd
[OK]   window action mmdm_action_export_baked_vmd found=1 objectName=mmdm_action_export_baked_vmd menu=mmdm_menu_file command=export_baked_vmd ticket=5 label=导出烘焙 VMD
[STEP] window op 0 trigger:mmdm_action_export_baked_vmd ok=0 status=not-implemented … message=导出烘焙 VMD：这一票还没做（票 05）…  （**设计好的拒绝** ⇒ 探针不为它变红）
```

* `key_widgets()` 没有新条目 ⇒ `key widgets=13` / `13/13` 的**每一处钉一个数字都没动**
  （`tests/test_06_portable_package.py`、`test_13/15/16/18/34/59/60/61`、`docs/build/*.md`）；
  本票**没有**新增 skip（全量 `跳过 0 条`）。

### 4. 三条反证（**真做**：改源码 → 重建 → 红 → 还原 → 重建 → 绿；共用同一个判据函数）

判据函数 = `tests/test_62_viewport_timeline_binding.py` 的
`assert_viewport_and_timeline_invariant`（七条：恰好一行日志 / ok+点名 /
**帧变了字节必须变**（参照是**会话**那一帧）/ **帧号一致**（结论里的 = 控件手里的 = 会话那一帧，
`[TIMELINE] matched=1`）+ 播放 n 滴答必须**真的**推着会话走 / **aspect 就是控件那一对像素的比** /
控件字节 == 结论字节 / 真账本那三格）。三条反证**都**红在它里面（不是红在测试体的另一句断言上）。

**反证 A：让 `set_scene` 早于帧号更新（交出去的是旧帧字节）**

```text
$ （app_session.cpp 的 set_frame：先 finish() 收尾〔装配 + 交给视口〕，再 session_->go_to(frame)）
$ tools\build.bat && python tests\run_all.py --pattern test_62_viewport_timeline_binding.py
Ran 24 tests in 21.5s
FAILED (failures=8)
[FAIL] test_scrubbing_moves_the_bytes_and_the_widget_follows
AssertionError: '459c46be…' == '459c46be…' : 会话从第 0 帧换到第 5 帧，要上传的那批字节却一个字节都没变 ——
交出去的是**上一帧**的字节（set_scene 早于帧号更新？）
上一条：[VIEWPORT] window op 1 viewport=718x665 session_frame=0 … scene_upload=459c46be…
这一条：[VIEWPORT] window op 2 viewport=718x665 session_frame=5 scene_frame=0 scene_upload=459c46be… conclusion_frame=0 conclusion_upload=459c46be…
$ 还原 + 重建 ⇒ OK / [SKIP-CENSUS] 跳过 0 条 / [OK] 24 个用例全部通过
```

**反证 B：让时间轴控件「自己数帧」（不同步会话）**

```text
$ （timeline_panel.cpp 的 tick()：只 frame_ = frame_ + 1 + refresh()，不调 session_->advance()）
Ran 24 tests in 21.5s
FAILED (failures=1)
[FAIL] test_playback_advances_the_session_and_the_viewport_follows
AssertionError: 5 != 8 : 时间轴控件的 3 个滴答没有**真的**推着会话走：会话从第 5 帧到了第 5 帧（期望第 8 帧）
—— 控件在自己数帧（不同步会话）？
$ 还原 + 重建 ⇒ OK / [SKIP-CENSUS] 跳过 0 条 / [OK] 24 个用例全部通过
```

* 如实说 B 红在哪一格：红在判据的"**控件的 n 个滴答必须真的推着会话走**"（= 控件帧 == 会话帧 的另一半）。
  `[TIMELINE] matched` 那一格**不会**单独红 —— 每条命令收尾时 `attach_session()` 会把控件的
  游标拉回会话那一帧，于是两个数又相等了（那是票 15/36 既有的"每次命令重新 attach"形状）。我没有改它。

**反证 C：把装配尺寸改回票 01 那个常数（1280x800）**

```text
$ （shell.cpp 的 sync_viewport_size()：session_.set_viewport_size(1280, 800)）
Ran 24 tests in 22.5s
FAILED (failures=11)
[FAIL] test_scrubbing_moves_the_bytes_and_the_widget_follows
AssertionError: 1.60000002 != 1.0796992481203007 within 1e-06 delta (0.5203007718796993 difference) :
装配用的 aspect=1.60000002 与视口控件的像素 718x665 不是同一对（票 01 那个常数又回来了？）
[VIEWPORT] window op 0 viewport=718x665 session_frame=0 … aspect=1.60000002 camera=e689c97b… add: uploads=0
$ 还原 + 重建 ⇒ OK / [SKIP-CENSUS] 跳过 0 条 / [OK] 24 个用例全部通过
```

### 5. 计数账

* **全量（带 Qt，`tools\build.bat` → `tools\pack.bat --build-only` → `tools\test.bat`）**：

```text
PACK_RC=0
Ran 1416 tests in 663.532s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1416 个用例全部通过
TEST_RC=0
```

* 账：1392（票 03 收口后的实测）+ **24**（本票新模块 `tests/test_62_viewport_timeline_binding.py`）
  = **1416 实测** ⇒ 与全量一致。**没有删/改别人的用例**，没有新增 skip。
* 逐模块复核（本票改过 `src/gui`，所以挑与它相邻的再跑一遍，全部 `OK / 跳过 0 条`）：
  `test_59` 31 · `test_60` 27 · `test_61` 35 · `test_15` 32 ·
  `test_16` 23 · `test_18` 22 · `test_34` 22 · `test_36` 8 ·
  `test_14` 25 —— 与被本票之前**一模一样**。
* 真资产那两条（`require_miku()` / `require_lamb()`）本轮**真的跑了**（`.dsh/tda/miku.pmx`
  与 `.dsh/lamb/lamb-long.vmd` 都在）；缺了就是红、不是 skip，也没有提交这两个文件。

### 6. 在窗口那条路上实测到并修掉的一个假绿（产品缺陷）

```text
$ … --window-op frame:5 --window-op frame:8 --window-op frame:5      （帧缓存默认开）
[STEP] window op 2 frame:5 … upload=1f65c5ff… upload_frame=5
[STEP] window op 3 frame:8 … upload=fb28799d… upload_frame=8
[STEP] window op 4 frame:5 … upload=fb28799d… upload_frame=5   ← 交出去的是**第 8 帧**的字节
$ 同一个序列 + $MMDM_WINDOW_NO_FRAME_CACHE=1
[STEP] window op 4 frame:5 … upload=1f65c5ff… upload_frame=5   ← 缓存关掉时是对的
```

* 病根：帧缓存（票 15/36）存的是**哈希**，命中时"不碰求值器"是一条正当的加速 —— 而视口要上传的是
  求值器里的 `skinned_positions`。于是 `display_frame()` 跟着请求走（装配的旧守卫因此放行），
  求值器却还停在**上一次真正算过**的那一帧上。一句话：**`display_frame()` 只说明"请求到了这一帧"，
  不说明"求值器在这一帧"**。
* 修法：`TimelineSession::ensure_evaluation_at(frame, problem)` —— **唯一**一条把两者对齐的口子
  （同一条 `go_to` / `seek_world`），由 `build_viewport_scene_from_session()`
  在装配**之前**调；只在"缓存命中而求值器不在这一帧"时才真的重算，并把重算结果与缓存里那一份**逐位比**
  （不同 ⇒ 点名 + `violation_`，**不**静默改用新的那一份）。`--timeline-dump` 那条路一个字没动
  （票 15/36 的 `cache=hit` / `evaluations` 计数照旧：`test_15` 32 条、
  `test_36` 8 条都还是绿的）。
* 这条缺陷是**本票自己的验收判据**（③ 的"擦洗 == 连续跑到"与"帧缓存只是加速器"）判出来的 ——
  没有它，本票交出去的"画面跟着动"在**往回擦**这条路上是假的。
* 顺带一处取舍：`apply_outcome()` 里 `set_scene` **同一帧 + 同一批字节（且资源不脏）时跳过**
  —— 否则每一条命令都会重建一次 GPU 缓冲，真窗口下 `uploads()` 的次数会变成"命令数"，
  "擦到第 5 帧之后次数与指纹都变"这条判据就**空转**了（取舍与 `--gizmo-window` 那条路一致）。
  于是票面那句"唯一次 `set_scene`"在这里是"**最多一次**"。

### 7. 没做成的事 / 没手工看到的东西 / 偏离登记

1. **拾取/操作器会话（GizmoSession）的像素仍然是 1280x800**（`kGizmoSessionViewportWidth/Height`）：
   装配用的是真控件像素，**拾取那条路不是**。理由：票 03 的 `pick:/grab:` 像素输入是在
   1280x800 下算出来的（`tests/test_61` 的 `PICK_PIXEL = (640, 780)`），把拾取也换成真控件像素
   会连着票 03 的期望值一起挪动 —— 那是票 16/18 的像素口径、**另一件事**。本票不顺手做，如实登记为缺口
   （真窗口里"人点一根骨"的射线现在按 1280x800 算）。
2. **真窗口里我没有用手拖过滑块 / 点过菜单**。我做的三件事：① `--screenshot` 在真窗口（windows 平台）
   拍了一张产品窗口（`build/test-tmp/t62-manual/window.png`，`1280x800 / colors=238 / nonblank=true`）：
   我看到菜单栏、左边大纲 dock、中间视口（**空的**，没有装载模型 ⇒ 只有背景色）、右边属性 dock 写着
   "还没有会话：File → 新建工程 / 导入 PMX · VMD" 与七个数值框、底部时间轴（播放按钮 + 滑块 + "帧 0 / [0.0]"）、
   状态栏；② 真窗口探针的原始输出（§3 的①：D3D11 断言 + `uploads()` 逐条）；③
   `--gizmo-window --gizmo-shot` 的一张 viewport 抓帧（`build/test-tmp/t62-manual/gizmo-view.png`，
   `2560x1600 / colors=44 / nonblank=true`，里面看得见那个 24 顶点的摆锤小方块）—— ★ 那张图是**票 18 的会话**
   （它自己开一份）画的，不是本票这条 `MainWindow + AppSession` 的路 ★：
   本票那条路在真窗口里**没有** `grabFramebuffer()` 的图（探针不抓帧），我看到的只有字据与账本。
3. **"末帧现读"在窗口这条路上 `load_end` 也是 615**（`--timeline-probe` 那条 CLI 路记录的是 620）：
   `$MMDM_TIMELINE_SHRINK_LAST_FRAME` 的注入发生在 `TimelineSession::open()` **里面**，
   而装载记录在它之后才写 ⇒ 窗口这条路看不到"记录 620 / 活范围 615"的分叉。**范围跟着编辑变了**（620 → 615）
   这件事仍然被 `test_the_live_end_follows_the_edit` 判着；但"两个末帧不同"只在 CLI 那条路上看得见。
   这是既有的形状，本票没有改它（改它要动票 36 的装载时序 —— 不是本票的活）。
4. **没判的一条分支**：真窗口下 `MMDM_RHI_BACKEND` 给一个不认识的名字 ⇒ 探针 rc=2 并点名
   （复用 `resolve_rhi_request()`，票 14 已经判着那条机制本身）；这条分支写了但**没有单独的用例**，
   登记为没被判据看着。
5. **面板/时间轴在"没有会话"时的残留**：`新建工程` 之后时间轴控件仍然显示上一次的
   `frame/slider`（`[TIMELINE]` 行里 `matched=0 has_session=0`），视口是空的（判据只管视口）。
   这不是本票的判据位，但如实记下来：游标不复位。
6. **`--gizmo-window` / `--gizmo-probe` / `--timeline-*` / `--viewport-*` 的语义一个字没改**
   （`test_14/15/16/18/34/36` 逐模块复核过）；`--window-probe` 的旧 schema 也没动 —— 新字据是**两行新的**
   （`[VIEWPORT]` / `[TIMELINE]`）与**两个新 op**。
7. **主检出的 HEAD 没动**（它自己从 `1a35fb3` 走到 `39deaf2` = 票 03 的验收提交，那不是我）；
   `.dsh/wt/t-gui0{1,2,3}` 一个字没动；`git status --short` 在提交前只有本票的文件。
8. **没新增 skip**：全量 `[SKIP-CENSUS] 跳过 0 条`（见 §5）。

### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：`3e6d25d`（no-ff；基线 `1a35fb3`）。全量在**主检出**上自己跑了一遍
（`tools\build.bat` → `tools\pack.bat --build-only` → `tools\test.bat`，日志 `build/logs/gui04-accept.log`）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1416 tests in 726.124s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1416 个用例全部通过
TEST_RC=0
```

**计数账**：1392（票 03 收口后的实测）+ 24（本票新模块）= **1416 实测** ⇒ 与票面一致；没改别人的用例、没新增 skip。

**那个"帧缓存命中却交别的帧的字节"的缺陷：我核了修法的作用域** —— `ensure_evaluation_at()` 的**唯一**调用点是
`src/gui/viewport_scene.cpp:530`（装配那一条路），`src/gui/timeline.cpp` 里 `--timeline-dump` 那条路
（`fingerprint_frame()` 在 1413 行）**一字未改** ⇒ 它没有顺手改掉另一条路的语义，只是补上了装配前的一次对齐。

**我自己复现到的（离屏）**：

```text
[VIEWPORT] viewport=718x665 session_frame=5 scene_frame=5 scene_upload=1f65c5ff…226 (== conclusion_upload，同一批字节)
[OK] mmdm_viewport [视口占位]: visible=1 size=718x665          ← 与上面同一对像素（独立来源）
[TIMELINE] slider=5 frame=5 session_frame=5 matched=1 start=0 end=40 load_end=40 cache=hit
缓存开/关两次跑：要上传的那批字节的 sha256 序列**逐字相同**（459c46be… → 1f65c5ff…，各 15 次）
```

**我自己复现到的（真窗口 `QT_QPA_PLATFORM=windows`：D3D11）**：

```text
[VIEWPORT] op 0..2 viewport=750x651 scene_upload=459c46be…
[VIEWPORT] op 3    viewport=750x651 session_frame=5 scene_upload=1f65c5ff…     ← 擦到第 5 帧，字节真的换了
[STEP]     op 5 ledger ok=1 … uploads=4 ledger=real
[STEP]     op 6 trigger:mmdm_action_new_project ok=1 … state=has_session=0
[VIEWPORT] op 6..7 scene_upload=- uploads=4 upload_fingerprint=e3b0c44298fc1c14…（= sha256(空)）upload_vertex_bytes=0
[OK] gui window probe: actions=14 ops=8 log_lines=8 viewport=750x651 uploads=4 ledger=real
```

⇒ 真窗口里"画面跟着动"成立（`uploads` 涨、指纹换），`新建工程` 之后视口**真的清空**（账本末次是空批、顶点 0 字节）。

**一条观察（不是缺陷，转给票 07）**：`新建工程` 之后那一行仍报 `aspect=1.60000002`（没有会话就没有可装配的场景，
那个数退回默认值）。它和票 07 要统一的"像素只有一个来源"是同一类事 —— 到那一票一并把它说清：
**有会话时**装配与拾取必须是控件那一对像素。

**我接受的与本票无关的两条**：§7 的 ①（拾取像素仍是常数）与 ⑤（`新建工程` 后时间轴游标不复述问题）我判定是
**真缺陷**，已立成票 07（`.scratch/gui-wiring/issues/07-window-input-parity.md`，提交 `d9fe345`），不在本票追账；
§7 的 ②（真窗口里没有人手拖过滑块/点过菜单）与 ③（窗口路径 `load_end`/活末帧都是 615 的既有形状）我按披露接受。
