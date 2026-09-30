# 04: 视口与时间轴真的绑在会话上（真像素尺寸 + 上传账本 + 帧变/编辑后重传）

**What to build:** 默认窗口的视口画的是**这个会话当前帧**的蒙皮结果，时间轴控件挂的是**同一个**会话；视口的像素尺寸改用**真控件几何**（票 01/02 那个固定 1280x800 的临时值撤掉），并把 `Viewport::uploads()` 的**真上传账本**变成判据。

**Blocked by:** 03

**Status:** ready-for-agent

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
