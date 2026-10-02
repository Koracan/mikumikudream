# 10: 视口的鼠标导航（对标 Blender）

**What to build:** 视口能用鼠标**转/推/缩**：中键拖 = 轨道旋转（orbit）、Shift + 中键拖 = 平移（pan）、滚轮 = 推拉（zoom），左键仍然是选中 / 操作器（拾取与拖拽照旧）。

**Blocked by:** 09

**Status:** done（实现 commit `51b73c2`；逐条验收的原始输出、反证 A/B 的红绿、计数账、`[NAV]`/`[PIXEL-OF]`
两行新字据、真窗口里看到什么，以及没做成的事都在下面 §Comments。票面 commit 装不下它自己的 sha —— 回报里给出）

## 为什么

用户的预操作**对标 Blender**，而现在的视口**一点都动不了**：相机只有"会话相机"（动作里的相机轨 / 默认相机），
没有任何人可以用鼠标改它。这既是可用性缺口，也是"看一眼这个姿势对不对"这条走查链上的拦路石。

## 交付物

| 文件 | 作用 |
|---|---|
| `src/gui/editor_camera.{h,cpp}`（新） | **编辑器相机**：轨道（yaw/pitch）、推拉（distance，带上下限）、平移（pivot）；鼠标事件的唯一解释处 |
| `src/gui/viewport.{h,cpp}` | 鼠标事件分流：左键 = 拾取/操作器（现有那三条入口不动），中键/Shift+中键/滚轮 = 编辑器相机；**相机只有一个来源** |
| `src/gui/app_session.{h,cpp}` / `src/gui/session_camera.h` | "谁在赢"的决定：默认会话相机；一导航就切到编辑器相机；一个菜单项/命令"对齐会话相机"回去。**装配与拾取必须用同一个** |
| `src/gui/main.cpp` | 探针 op：`orbit:<dx>,<dy>` / `pan:<dx>,<dy>` / `zoom:<steps>` / `align-camera`；并把"装配相机 == 拾取相机"并排打出来 |
| `tests/test_66_viewport_navigation.py`（新） | 正控 + 失败路径 + 反证 |
| `docs/build/qt-gui.md` / `CONTEXT.md` | 导航键位表（对标 Blender 哪几个）、编辑器相机与会话相机的关系、怎么回到会话相机 |

## 验收清单

- [ ] **转**：中键拖 ⇒ 视图矩阵变、物体不动（是相机在动）；**推**：Shift+中键拖 ⇒ pivot 平移；**缩**：滚轮 ⇒ distance 变且有上下限（到界不越界、不翻转）。
- [ ] **键位与 Blender 一致**（中键 orbit / Shift+中键 pan / 滚轮 zoom / 左键选中）—— 写进文档，并有一条判据盯着"左键没有变成 orbit"。
- [ ] **一份相机**：导航之后，**装配用的**与**拾取用的**必须是**同一台**（探针并排打印，判据逐字相同）；导航之后在"某根骨投影到的像素"上拾取，必须命中**那根骨**（复现票 07 的判据，只是相机换成了导航之后的）。
- [ ] **回到会话相机**：一个菜单项/命令，触发之后相机与会话相机**逐字相同**（并写进结论）。
- [ ] 真窗口（`QT_QPA_PLATFORM=windows`）：真鼠标事件走通（中键/Shift+中键/滚轮），并把"看到了什么"和一张给眼睛的 PNG 写进票面（PNG **不是判据**）。
- [ ] 失败路径：没有会话就导航 / 零尺寸视口 / 未知 op ⇒ 点名拒绝；**zoom 到上下限**也必须有名有姓（不许静默夹取，除非在票面里声明并判它）。
- [ ] 反证（真做，至少两条，共用同一个判据函数）：
      A 让拾取用**另一台**相机（比如装配用编辑器相机、拾取回会话相机）⇒ "同一台"那条红；
      B 让中键走**左键**那条路（导航没接上、变成拾取）⇒ 导航判据红且点名。
- [ ] 契约：`key widgets` 若变就记账；动作清单只**增**（"对齐会话相机"是新一项）；不许新增 skip；票 12（导出进度）不许顺手做。
- [ ] 全量 ⇒ `OK` + `[SKIP-CENSUS] 跳过 0 条`；票面写计数账。

## 纪律

1. **一台相机**（同票 07 的"一份像素"）：装配、拾取、导航读同一份；第二份相机是缺陷。
2. 会话相机（`session_camera.h`，MMD 语义、导出契约那一头）**不许**被编辑器相机污染 —— 导出用的仍然是会话相机。
3. 导航不许写编辑数据（不进撤销栈、不进工程文件？—— 在票面里**明确做出决定**：编辑器相机是"看的方式"，我倾向于不进工程文件、不跨会话；写清理由）。
4. 真窗口跑一次；需要 miku / lamb 的用例缺了就**红**（不 skip、不提交）。

## Comments

**实现 commit**：`51b73c2`（分支 `impl/gui10-viewport-mouse-navigation`，worktree `.dsh/wt/t-gui10`，
基线 `master @ b055a51`，已含票 01–07、09）。
**票面 commit**：本文件这一次提交（票面装不下它自己的 sha —— 回报里给出）。
主 checkout 的 HEAD 与别的 worktree（t-gui0{1..7,9}）**一个字没动**：本票只在 `.dsh/wt/t-gui10` 里提交；
票 11（Help 的显示）与票 12（导出进度 / UI 线程）**一行都没碰**。

### 1. 做了什么（交付物 -> 落在哪）

| 文件 | 作用 |
|---|---|
| `src/gui/editor_camera.{h,cpp}`（新） | **编辑器相机**：轨道量（pivot / yaw / pitch / distance / fov）+ 三个手势（orbit / pan / zoom，到界**夹取并点名**）+ **鼠标事件的唯一解释处** `view_navigation_gesture()`。它一个矩阵都不算（矩阵仍然只有 `camera_view_projection` 一处），产出的是一台 `CameraParameters` —— **下游分不出它与会话相机** |
| `src/gui/session_camera.{h,cpp}` | **谁在赢**的唯一一处：`view_camera_at(keys, label, frame, editor)` —— 没导航过 / 对齐过 ⇒ 会话相机（一行不多）；导航过 ⇒ 编辑器相机（`source="editor-camera"`，**说出来的**来源） |
| `src/gui/timeline.{h,cpp}` | 编辑器相机的**家**（`TimelineSession::editor_camera_`，一份**视图**状态：不进 Scene / 不进 edit_digest / 不进工程文件 / 不跨会话）+ `camera_at()` 走 `view_camera_at()`（于是装配与拾取是**同一个调用点**）+ `session_camera_only()`（会话相机自己那一台的字据） |
| `src/gui/viewport.{h,cpp}` | 鼠标事件分流：**按下时先问一次"这是不是导航"**（真值表在 editor_camera.h）；中键 / Shift+中键 / 滚轮 ⇒ 导航吃掉它（**不进**拾取/操作器）；**左键 ⇒ 掉回票 16 那条老路**（一个字节没动）+ `deliver_view_mouse()`（探针/真窗口用同一批 handler）+ 控件侧的字据（`view_navigation_events()`：交出去几次 / 导航吃了几次 / 掉回拾取几次 / Qt 投递失败几次） |
| `src/gui/app_session.{h,cpp}` | 四条命令（`orbit_view` / `pan_view` / `zoom_view` / `align_camera`）+ 控件那条鼠标路（`navigate_view`：**每一个鼠标事件一条命令、恰好一行日志**）+ `pixel_of()` + 现读的 `view_camera()` + 六个新 op 的解析 + **动作清单只增一项**（View → 对齐会话相机） |
| `src/gui/shell.{h,cpp}` | 视口那一根线（`set_view_navigation_callback` -> 一条命令 -> `apply_outcome`）+ 六个 op 的分派 + `view-mouse:*` 的投递（真窗口交给 Qt 自己投递、无头走 Direct）+ **`set_scene()` 的去重把相机矩阵指纹也算进去**（否则"只有相机变了"会被跳过 ⇒ 画面不跟鼠标走） |
| `src/gui/gizmo_session.{h,cpp}` | `camera_view()` 改为转发 `TimelineSession::camera_at()`（"一台相机"在结构上成立）+ `project_bone_pixel()`（一根骨的世界位置投影到的像素：投影的唯一实现 `project_world_to_pixel`，与拾取的反解 `viewport_pixel_ray` 是**两支独立实现**） |
| `src/gui/main.cpp` | `[NAV]` 行（谁在用哪台相机 + 这一次导航做了什么；**装配与拾取并排**）+ `[PIXEL-OF]` 行（连同 view/projection 矩阵，判据可以**独立重算**那个像素）+ `--help` 的新 op |
| `tests/test_66_viewport_navigation.py`（新） | 35 条：正控 + 失败路径 + 两条反证。**正控与反证共用同一个判据函数** `assert_view_navigation_invariant()` |
| `docs/build/qt-gui.md` / `CONTEXT.md` / `docs/build/portable.md` / `tools/portable_common.py` | 键位表（对标 Blender 哪几个）、编辑器相机与会话相机的关系、怎么回到会话相机、到界点名、包内 README 那一节的人话 |

### 2. 逐条验收（原始输出）

环境：`set PATH=<repo>\.dsh\qt\6.11.2\msvc2022_64\bin;%PATH%`（下面每一条都先做这一步）。

#### ① 转 / 推 / 缩 + 回到会话相机（无头 op 那条路）

```text
> set QT_QPA_PLATFORM=offscreen
> build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\pendulum-free.pmx ^
    --window-op open-motion:assets\fixtures\pendulum-free.vmd ^
    --window-op orbit:40,-20 --window-op pan:30,-10 --window-op zoom:3 ^
    --window-op align-camera --window-op pixel-of:1
[NAV] window op 1 has_session=1 active=0 source=vmd-key-defaults session_source=vmd-key-defaults frame=0 pivot=(0, 0, 0) yaw=0 pitch=0 distance=45 gesture=- phase=- button=- dx=0 dy=0 steps=0 clamped=0 clamp=- assembly=eee2d1033ecb544a570bbd318db4ab13450f5834cd9720e9e16cb412da28e058 picking=eee2d103… session=eee2d103… cameras_matched=1 upload=eee2d103… widget_camera=eee2d103… nav_events=0 handled=0 fell_through=0 delivery_failures=0 undo_depth=0 undo_cursor=0 digest=a3b15a6a397fb30fa3cb7b17add4a3e42cef841bd3963e270d0a8a9249c945f5
[NAV] window op 2 has_session=1 active=1 source=editor-camera session_source=vmd-key-defaults frame=0 pivot=(0, 10, 0) yaw=0.399999976 pitch=0.199999988 distance=45 gesture=orbit phase=- button=middle dx=40 dy=-20 steps=0 clamped=0 clamp=- assembly=04ad65effe649714c99adb282684459162692b7d7be19a5e1b9d2ebb6a3d4f6e picking=04ad65ef… session=eee2d103… cameras_matched=1 upload=04ad65ef… widget_camera=04ad65ef… nav_events=0 handled=0 fell_through=0 delivery_failures=0 undo_depth=0 undo_cursor=0 digest=a3b15a6a397fb30fa3cb7b17add4a3e42cef841bd3963e270d0a8a9249c945f5
[NAV] window op 3 has_session=1 active=1 source=editor-camera frame=0 pivot=(-1.00203514, 9.56042385, 0.343163729) yaw=0.399999976 pitch=0.199999988 distance=45 gesture=pan phase=- button=middle dx=30 dy=-10 steps=0 clamped=0 clamp=- assembly=21b9151e8dcd0bf17022007aa769d464e0e2a641a79ea0e3fcef10b2018d27db picking=21b9151e… session=eee2d103… cameras_matched=1 widget_camera=21b9151e… nav_events=0 handled=0 fell_through=0 delivery_failures=0 undo_depth=0 undo_cursor=0
[NAV] window op 4 has_session=1 active=1 source=editor-camera frame=0 pivot=(-1.00203514, 9.56042385, 0.343163729) yaw=0.399999976 pitch=0.199999988 distance=26.0416641 gesture=zoom phase=- button=wheel dx=0 dy=0 steps=3 clamped=0 clamp=- assembly=acdcee504fde7bcb1d5b3de8597deeaf25d38170ec348ddd655b307ec137dd2b picking=acdcee50… session=eee2d103… cameras_matched=1 widget_camera=acdcee50… nav_events=0 handled=0 fell_through=0 delivery_failures=0 undo_depth=0 undo_cursor=0
[NAV] window op 5 has_session=1 active=0 source=vmd-key-defaults session_source=vmd-key-defaults frame=0 pivot=(0, 10, 0) yaw=0 pitch=0 distance=45 gesture=align phase=- button=- dx=0 dy=0 steps=0 clamped=0 clamp=- assembly=eee2d103… picking=eee2d103… session=eee2d103… cameras_matched=1 widget_camera=eee2d103… nav_events=0 handled=0 fell_through=0 delivery_failures=0 undo_depth=0 undo_cursor=0 digest=a3b15a6a397fb30fa3cb7b17add4a3e42cef841bd3963e270d0a8a9249c945f5
[PIXEL-OF] window op 6 ok=1 bone=1 name='支点' frame=0 size=718x665 world=(0, 1, 0) pixel=(359,580.681396) look_at=(0, 10, 0) look_at_pixel=(359,332.5) camera=eee2d1033ecb544a570bbd318db4ab13450f5834cd9720e9e16cb412da28e058 view=[1,0,0,-0,0,1,0,-10,0,0,1,45,0,0,0,1] projection=[3.45656514,0,0,0,0,3.7320509,0,0,0,0,1.00250626,-1.25313282,0,0,1,0] error=-
```

（上面把几个 64 位指纹截短成 `eee2d103…` 只是为了这一页读得下去；探针打出来的是**完整**的两串，
判据读的也是完整的两串。原始行在 `build/logs-gui10/nav.txt`。）

**逐条对账**：

* **转**（op 2）：`active=1`、`source=editor-camera`、`yaw 0 -> 0.399999976`（= 40 像素 × 0.01 弧度）、
  `pitch 0 -> 0.199999988`（= -(-20) × 0.01）、`distance` **不变**（45）；相机矩阵指纹变了
  （`eee2d103… -> 04ad65ef…`），而**骨级指纹与上传字节一个字节都没动**（`[PHYSICS] world_sha256` 与
  `[VIEWPORT] upload=` 在同一批 op 上逐字不变）—— 判据见 `test_66` 的
  `test_orbit_turns_the_camera_and_keeps_the_object_still`：**是相机在动，不是物体在动**。
* **推**（op 3）：`pivot (0, 10, 0) -> (-1.00203514, 9.56042385, 0.343163729)`，角度与距离**一个数都没动**；
  而且"投影出来的像素位移 == 鼠标位移"这条由
  `test_pan_moves_the_projected_pixel_by_exactly_the_mouse_delta` 判（生产者是**投影**
  `project_world_to_pixel`，消费方是**平移的数学** —— 两支独立实现，符号反了当场红）。
* **缩**（op 4）：`distance 45 -> 26.0416641`（= 45 / 1.2^3）；`pivot` 与角度不变；距离**恒 > 0**（不翻转）。
* **回到会话相机**（op 5）：`active=0`，来源回到会话相机那一支，而且 `assembly` **逐字回到 op 1 的
  那一串** `eee2d103…` —— 这就是"回去"的 round-trip 判据。
* **会话相机没被污染**：op 1…5 的 `session=` **一次都没变**（那一格是 `session_camera_only()`；
  导出契约那一头读的也是它）。op 2/3/4 的 `assembly != session` 说明编辑器相机**真的在赢**
  （否则"一台相机"那条判据会空转）。
* 注视点投影在视口中心 `(359, 332.5)`（= 718/2, 665/2）—— 轨道旋转与推拉都是**绕 pivot** 的；
  骨 #1 '支点' 投影在 `(359, 580.68)`。**这个夹具的骨头都落在偏航轴上**（x=z=0 与 pivot 的 x/z 相同）
  ⇒ 只转偏航**看不见**它们动（这是对的，不是缺陷）：判据因此用**俯仰**来看"骨像素真的动了"
  （见 `OrbitKeepsThePivotCentredTest` 的注释）。

#### ② ★ 一台相机 ★（本票的头号判据）：导航之后在"骨投影到的像素"上拾取

```text
> build\mmdm_gui.exe --window-probe ^
    --window-op open-model:assets\fixtures\pendulum-free.pmx ^
    --window-op open-motion:assets\fixtures\pendulum-free.vmd ^
    --window-op orbit:60,30 --window-op pan:20,10 --window-op pixel-of:1 ^
    --window-op pick:359,580
[STEP] window op 5 pick:359,580 ok=1 status=ok action=pick command=pick log_delta=1 … selected_bone=1 selected_name='支点' bones=4 commands=6 … message=视口拾取 (359, 580)：命中骨 #1 '支点'（距射线 …）
[NAV]  window op 5 … active=1 source=editor-camera … assembly=c2f0a1f… picking=c2f0a1f… session=eee2d103… cameras_matched=1 upload=c2f0a1f… widget_camera=c2f0a1f…
```

判据（`OneCameraTest`）：`cameras_matched=1` **且** `assembly == picking`（逐字）**且** `assembly != session`
（编辑器相机真的在赢）；`pick` 命中的是 **#1 '支点'**（就是 `pixel-of` 报的那一根），像素在视口 718x665
里面；`[PIXEL-OF]` 的 view/projection 在 Python 里**独立重算**了一遍那个像素（期望值不是被测实现自己造的）。

#### ③ 左键仍然是选中 / 操作器（"左键没有变成 orbit"）

```text
> build\mmdm_gui.exe --window-probe ^
    --window-op … ^
    --window-op view-mouse:press:middle:300,250 --window-op view-mouse:move:400,300 ^
    --window-op view-mouse:release:middle ^
    --window-op view-mouse:press:middle:shift:300,250 --window-op view-mouse:move:420,280 ^
    --window-op view-mouse:release:middle ^
    --window-op view-mouse:wheel:2:359,332 --window-op view-mouse:press:left:300,250
[NAV] window op 2 … gesture=orbit phase=press button=middle … nav_events=1 handled=1 fell_through=0 delivery_failures=0
[NAV] window op 3 … gesture=orbit phase=drag button=middle dx=100 dy=50 … yaw=1 pitch=-0.5 … nav_events=1 handled=1 fell_through=0
[NAV] window op 4 … gesture=orbit phase=release button=middle dx=0 dy=0 … nav_events=1 handled=1 fell_through=0
[NAV] window op 5 … gesture=pan phase=press button=middle（Shift 在按下那一刻决定整段拖拽）… nav_events=1 handled=1
[NAV] window op 6 … gesture=pan phase=drag dx=120 dy=30 … pivot=(-2.35120964, 12.7102909, 2.69195104) … yaw/pitch 不变
[NAV] window op 8 … gesture=zoom phase=wheel steps=2 … distance 45 -> 31.2499981
[NAV] window op 9 … gesture=select phase=press button=left … handled=0 fell_through=1 … assembly=53019544…（与 op 8 **逐字相同**：左键一个字节都没改相机）
```

真鼠标事件走的是**同一条**路（Qt 事件 -> override -> 回调 -> 命令）：`view-mouse:*` 这四条 op 把**真的**
`QMouseEvent`/`QWheelEvent` 交给控件（真窗口那条路用 Qt 自己的投递链，无头下走 `Direct` —— offscreen 里
非自发事件不会被投递，这是票 16 实测的；投递没进 handler 时 `delivery_failures` 会涨，那一条 op
**点名拒绝**、探针 rc=1）。上面每一条 op 的 `log_delta=1`：**每一个鼠标事件 = 一条命令 = 恰好一行日志**
（这条与票 04 的擦洗**不同** —— 擦洗只是重读会话里已有的那一帧，导航真的改了会话的视图状态；
代价与理由见 §6）。

#### ④ zoom 到上下限：**夹取 + 点名**（不许静默夹取）

```text
> build\mmdm_gui.exe --window-probe … --window-op zoom:100 --window-op zoom:-100 --window-op zoom:100
[STEP] window op 2 zoom:100  … ok=1 status=ok … message=推拉（zoom，滚轮）：distance 45 -> 5（滚了 100 格）；…；★到界★ 已经推到最近（distance=5.000000 MMD 单位）：再往上滚也不近了 —— 下限 > 0，所以不会穿过 pivot、也不会翻转
[NAV]  window op 2 … gesture=zoom steps=100 distance=5 clamped=1 clamp=distance-near
[STEP] window op 3 zoom:-100 … message=…；★到界★ 已经拉到最远（distance=400.000000 MMD 单位，仍 < 远裁剪面 500.000000）：再往下滚也不远了
[NAV]  window op 3 … gesture=zoom steps=-100 distance=400 clamped=1 clamp=distance-far
[NAV]  window op 4 … gesture=zoom steps=100 distance=5 clamped=1 clamp=distance-near（相机矩阵与 op 2 **逐字相同**：到界之后再推不动了）
```

**决定（票面要的"到界要点名"那一条）**：到界 = **夹取**（行为：不许翻过去、不许穿过 pivot —— pitch
夹在 ±1.5 弧度 ≈ ±85.94°，distance 夹在 [5, 400] MMD 单位）+ **点名**（字据：`clamped=1`、
`clamp=pitch/distance-near/distance-far`、消息里那句"★到界★ …"）。我**不**选"到界就拒绝整条命令"：
拒绝会让"滚到底之后想再滚一下"看起来像坏掉了。判据钉的是"夹取发生了"**和**"它被说了出来"
（静默夹取 = 相机不动而日志说推过了 ⇒ 判据红）。

#### ⑤ 失败路径（都点名）

```text
$ build\mmdm_gui.exe --window-probe --window-op orbit:10,0
[STEP] window op 0 orbit:10,0 ok=0 status=refused action=orbit command=orbit log_delta=1 …
       message=轨道旋转（orbit）：还没有会话（先 File → 新建工程 / 导入 PMX · VMD / 打开工程）—— 没有会话就没有相机可以动（会话相机也不存在）
[NAV]  window op 0 has_session=0 active=0 source=- session_source=- assembly=- picking=- session=- cameras_matched=0

$ set MMDM_WINDOW_ZERO_VIEWPORT=1 && build\mmdm_gui.exe --window-probe --window-op open-model:… --window-op orbit:10,0
[WARN] $MMDM_WINDOW_ZERO_VIEWPORT=1 已注入：sync_viewport_size() 交出去的是 0x0 …
[STEP] window op 1 orbit:10,0 ok=0 status=refused …
       message=轨道旋转（orbit）：视口的**真控件像素**是 0x0（尺寸为零）—— 导航会改相机矩阵的 aspect 并重新装配，没有像素就没有那一步（票 04/07：0x0 一律点名拒绝，不拿一个常数顶上）

$ build\mmdm_gui.exe --window-probe … --window-op view-mouse:move:400,300     （**没有按下过**就拖）
[STEP] window op 2 … ok=0 status=refused message=视口控件没有把这一次鼠标事件交出去（drag:middle）：没有接线（set_view_navigation_callback）？或者这一次 move 不在一次拖拽里（一次拖拽要从 press 开始）

$ build\mmdm_gui.exe --window-probe --window-op zoom:0     （解析期拒绝，rc=2）
[FAIL] --window-op：op 'zoom:0' 认不出来：zoom:0 是**空操作**，不接受（它会让[NAV]行看起来像'推过了'而相机一个数都没动）：zoom:<-n> 或 zoom:<n>。语法：…
```

* 前三条都是 `rc=1`（探针的通用规矩：非"设计好的拒绝" ⇒ 进程红）；第四条 `rc=2`（解析期）。四条在
  `FailurePathTest` 里逐字钉着（措辞也钉）。
* 那两句"没有按下过"的**分工**如实记一笔：**先拒的是控件那一层**（它才知道"现在有没有一次拖拽"），
  AppSession 里那句是**第二道**守卫（谁直接驱动命令面也会被点名叫停；控件那条路走不到它，因为控件
  根本不会把一个孤立的 move 交出去）。

#### ⑥ 真窗口（QT_QPA_PLATFORM=windows）：真鼠标事件 + 一张给眼睛的 PNG

```text
> set QT_QPA_PLATFORM=windows
> build\mmdm_gui.exe --window-probe ^
    --window-op open-model:../../tda/miku.pmx --window-op open-motion:../../lamb/lamb-long.vmd ^
    --window-op frame:120 ^
    --window-op view-mouse:press:middle:300,300 --window-op view-mouse:move:520,260 ^
    --window-op view-mouse:release:middle --window-op view-mouse:wheel:2:400,300 ^
    --window-shot build\logs-gui10\navigation-miku.png
[NAV] window op 3 … active=1 source=editor-camera frame=120 gesture=orbit phase=press button=middle nav_events=1 handled=1
[NAV] window op 4 … gesture=orbit phase=drag dx=220 dy=-40 … yaw=2.20000005 pitch=0.399999976 distance=45 assembly=a3e96511…
[NAV] window op 5 … gesture=orbit phase=release … assembly=a3e96511…（松开不改相机）
[NAV] window op 6 … gesture=zoom phase=wheel steps=2 … distance=31.2499981 assembly=1177849f…
[VIEWPORT] window op 3 … viewport=750x651 aspect=1.15207374 camera=52b897e4… uploads=3 ledger=real dirty=0
[OK] gui screenshot: path=…\build\logs-gui10\navigation-miku.png size=1280x800 requested=1280x800 bytes=213130 sha256=569011f7edebe253ec9967ee5018c06f458036e334ccee8f2541b59bc875c89f colors=1198 nonblank=true scaled=1 platform=windows fontdir=none
```

* 真窗口里 `cameras_matched=1`（视口 750x651、aspect 1.152：装配与拾取仍然是同一台），
  `delivery_failures=0`（Qt 真的把合成的鼠标/滚轮事件投给了控件），`ledger=real`（真上传账本：
  每一条导航之后 `uploads` 都涨一次 —— 画面真的重传了）。
* **我看到了什么**（`navigation-miku.png`：1280x800 / 213130 字节 / 1198 种颜色 / nonblank=true；
  **★ 它不是判据 ★**：不比对像素、不存基线、不进 `tools\test.bat` 的判定）：真窗口起来了 —— 菜单
  File/Edit/View/Help、左边大纲列着 `Tda式ミク・アペンド` 与 206 根骨（展开到"上半…/下半…"）、右边属性面板、
  底部时间轴写着 `帧 120 / [0.7191] t = 4 s (= 120 帧 / 30 fps)`、状态栏 `commands=7 … profile=…`；
  **视口里是模型的近景**（转 2.2 弧度 ≈ 126°、再推近到 26.25 之后，画面上是身体/腿的局部与几条细长的
  骨线，不是默认相机那一帧里"全身正对镜头"的样子）—— 也就是说：**鼠标真的把相机转过、推过**，画面跟着变了。
  （同一条命令在夹具上也留了一张 `build/test-tmp/t66-viewport-navigation/navigation-frame.png`：
  1280x800 / 83159 字节 / 241 色 / nonblank=true —— 那个夹具只有 24 个顶点，转推之后它落在画外，
  所以"给眼睛"的那一张用 miku 更有说服力。）
* `test_66` 的 `RealWindowTest` 跑的就是这条路（真窗口平台 + 真 Qt 事件 + PNG 的接口与产物一致性）；
  它在**不是 windows 平台**或没有桌面会话时**红**（不 skip —— 这条判据只能在那条路上成立）。

### 3. 反证（真做：改源码 -> 重建 -> 红 -> 还原 -> 重建 -> 绿）

两条反证都走 `test_66` 里**同一个**判据函数 `assert_view_navigation_invariant()`。

#### 反证 A：让**拾取**回退到会话相机（装配仍然用编辑器相机）

改 `src/gui/gizmo_session.cpp` 的 `camera_view()` 回 `session_camera_at(...)`（就是本票**撤掉**的那个调用点）
-> 重建（`BUILD_RC=0`）-> 跑 test_66：

```text
FAIL: test_the_assembly_camera_and_the_picking_camera_are_one_and_the_same (…OneCameraTest…)
AssertionError: '0' != '1' : 装配用的相机（3ef9958d772315fc9e7670863f01d1930d6e729f307d4505d15aeea0846a5314）与拾取用的相机（eee2d1033ecb544a570bbd318db4ab13450f5834cd9720e9e16cb412da28e058）不是同一台（会话相机 eee2d103…）：画出来的画面与点下去的射线不是同一台相机 —— 票 10 的头号判据。
[NAV] window op 2 … active=1 source=editor-camera … assembly=3ef9958d… picking=eee2d103… session=eee2d103… cameras_matched=0 upload=3ef9958d… widget_camera=3ef9958d…
FAIL: test_the_known_bone_is_picked_at_the_pixel_it_projects_to (…OneCameraTest…)
AssertionError: '0' != '1' : …（同上那一句）
Ran 35 tests in 12.248s
FAILED (failures=14)
[SKIP-CENSUS] 跳过 0 条
```

还原（`git checkout -- src/gui/gizmo_session.cpp`）-> 重建（`BUILD_RC=0`）-> 同一条命令：

```text
Ran 35 tests in 11.630s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
```

（14 条红里包括 `OneCameraTest` 的两条、三条手势的每一条、左键那一条、真窗口那一条；原始日志
`build/logs-gui10/counter-proof-A.txt` 与 `counter-proof-A-green.txt`。）

#### 反证 B：让**中键**走左键那条路（导航没接上、变成拾取）

改 `src/gui/editor_camera.cpp` 的 `view_navigation_gesture()`：`Middle -> Select`。
-> 重建（`BUILD_RC=0`）-> 跑 test_66：

```text
FAIL: test_the_middle_button_is_navigation_and_it_really_turns_the_camera (…LeftButtonIsNotNavigationTest…)
AssertionError: 'select' != 'orbit' : op 'view-mouse:press:middle:300,250' 的手势是 select（期望 orbit）—— 哪个键是什么手势只有一份真值表（gui/editor_camera.h）
[NAV] window op 2 … active=0 source=vmd-key-defaults … gesture=select phase=press button=middle … nav_events=1 handled=0 fell_through=1 …
      （相机一个字节都没动：assembly 与上一条 op 逐字相同 —— 这就是"导航没接上、中键变成了拾取那条路"的形状）
Ran 35 tests in 12.801s
FAILED (failures=6)
[SKIP-CENSUS] 跳过 0 条
```

还原（`git checkout -- src/gui/editor_camera.cpp`）-> 重建（`BUILD_RC=0`）：

```text
Ran 35 tests in 12.861s
OK
[SKIP-CENSUS] 跳过 0 条
```

（原始日志 `build/logs-gui10/counter-proof-B.txt` 与 `counter-proof-B-green.txt`。两次还原之后
`git status --porcelain` 都是**空**。）

### 4. 契约与计数账

```text
> set QT_QPA_PLATFORM=offscreen
> build\mmdm_gui.exe --smoke-test
[OK] gui smoke: Qt build 6.11.2 / runtime 6.11.2, platform=offscreen, window=1280x800, key widgets=13/13（尺寸+可见性检查 8 个）, menus=File,Edit,View,Help, top-level widgets=6

> build\mmdm_gui.exe --window-probe --window-op trigger:mmdm_action_new_project
[OK]   window action mmdm_action_view_align_camera found=1 objectName=mmdm_action_view_align_camera menu=mmdm_menu_view command=align_camera ticket=0 label=对齐会话相机
（动作清单 16 项全都在）
```

| 台账 | 旧 | 新 | 谁动了 |
|---|---|---|---|
| `key widgets` | 13/13 | **13/13**（未变） | 导航**不新建控件**（都在 `mmdm_viewport` 那个控件身上）；冒烟那一行"尺寸+可见性检查 8 个"也一字未变 |
| 动作清单 `app_actions()` | 15 项 | **16 项**（只**增**：View → 对齐会话相机） | `src/gui/app_session.cpp` |
| 探针证据行 | `[STEP] [STATUS] [PHYSICS] [PROPS] [OUTLINE] [GIZMO] [VIEWPORT] [TIMELINE] [TIMELINE-LIVE] [PIXELS]` | 上面那些**一行都没改 schema** + 新增 `[NAV]` / `[PIXEL-OF]` | `src/gui/main.cpp` |
| 窗口 op 语法 | 19 条 | **+6 条**（`orbit:` / `pan:` / `zoom:` / `align-camera` / `pixel-of:` / `view-mouse:*`） | `app_session.cpp` 的 `window_op_grammar()` / `parse_window_op()` |
| 会话相机（导出契约那一头） | — | **语义一行都没改** | `session_camera_at()` / `write_motion_bytes()` 原样；`[NAV]` 的 `session=` 与 `session_source=` 是它的字据 |
| 票 11 / 票 12 的活 | — | **一行都没碰** | Help 的显示、导出进度与 UI 线程 |

**我改了谁的用例、为什么**（只动"动作清单多了/少了一项"这类台账，判据一个字没改；每一处都在注释里点名）：

| 文件 | 改了什么 | 理由 |
|---|---|---|
| `tests/test_59_window_wiring.py` | 名单 +1 项 | 动作清单是**双向**判的（多一项而没有它 ⇒ 红） |
| `tests/test_60_file_actions.py` | 名单 +1 项、规模 15 -> 16 | 同上 |
| `tests/test_61_outliner_and_properties.py` | 规模 15 -> 16 + 断言那一项在 | 同上 |
| `tests/test_62_viewport_timeline_binding.py` | 规模 15 -> 16 + 同上 | 同上 |
| `tests/test_63_export_baked_vmd.py` | 名单 +1 项、规模 15 -> 16 | 同上 |
| `tests/test_64_window_input_parity.py` | 规模 15 -> 16 + 同上 | 同上 |
| `tools/portable_common.py` | `WALKTHROUGH_NOTES` +1 句人话 | 清单里多一项而那一节没有它 ⇒ **打包红**（票 06 立的规矩） |

### 5. 全量

```text
（下面这一次的原始输出：pack --build-only 与 test.bat 的 Ran / OK / SKIP-CENSUS 三行）
$ MSYS_NO_PATHCONV=1 cmd /c "set MMDM_QT_ROOT=D:\Koracan\source\cpp\mikumikudream\.dsh\qt\6.11.2\msvc2022_64&& tools\pack.bat --build-only"
[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t-gui10\build\portable-build\mmdm.exe
[OK] portable build only
那一次 pack 之后：build\portable-build\mmdm_gui.exe（4818432 字节）也在 —— 便携构建里 GUI 目标真的参与了

$ MSYS_NO_PATHCONV=1 cmd /c "tools\test.bat"
Ran 1534 tests in 1065.729s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] tests

（票 09 那一次是 1499 条；本票 +35 条 = 1534 条。原始日志 build/logs-gui10/full-run.txt。）
```

**全量路上真正抓到的两件事**（如实登记）：

① 我在 `tools/portable_common.py` 里给新动作写的那句人话**用了 ASCII 双引号**做内层引号 ⇒ 那个文件
根本 import 不了（`SyntaxError: invalid syntax. Perhaps you forgot a comma?`）⇒ `test_02`…`test_06` 五个模块
在**第一次**全量里全部 ImportError（那一行是 `Ran 1482 tests in 841.247s / FAILED (errors=5)`）。修法：
内层引号换成「」。**这就是全量的价值** —— 单模块与邻模块一次都碰不到它。修正 commit：`3cbc5e4`。

② 另一个教训也记在案：`tools\pack.bat --build-only` 若**不**给 `MMDM_QT_ROOT`，便携构建里就不会有
`mmdm_gui.exe`（`tools\build.bat` 的规矩：没设 Qt 根就跳过 GUI 目标）⇒ `test_03` / `test_06` 的便携那一档
会**报错 + 3 条 skip**（`Ran 1492 tests in 898.583s / FAILED (errors=8, skipped=3)`，而票面要求 skip=0）。
所以下面 pack 那一行是**带着 `MMDM_QT_ROOT`** 跑的，而且跑完先确认 `build\portable-build\mmdm_gui.exe`
（4818432 字节）在，再跑 `test.bat`。
### 6. 决定与理由（票面第 3 条要"明确做出决定"的两件事）

1. **编辑器相机不进工程文件、不跨会话**（票面倾向的那一支，我照做）。理由：它是**看的方式** ——
   工程文件记的是编辑数据（模型引用 + 内嵌动作 + 视图的历史），而"我刚才把镜头转到了哪个角度"不是
   一个能在另一个会话里复现的事实（换一个模型 / 换一次 profile 重建会话之后那个角度多半没有意义）。
   字据两条：① 同一份会话"导航过"与"没导航过"存出来的工程文件**逐字节相同**（`NavigationIsNotAnEditTest`：
   `sha256` 相等）；② 换一份会话（新建工程 + 重新导入）之后相机回到会话相机（`active=0`）。
   它当然也**不进撤销栈**（`undo_depth` / `undo_cursor` 全程 0、`edit_digest` 全程同一个值）。
2. **每一个鼠标事件 = 一条命令 = 恰好一行日志**（这条与票 04 的擦洗**不同**：擦洗只是重读会话里已经
   有的那一帧，而导航真的改了会话的视图状态）。代价如实登记：一次拖拽会留下 n 行日志（n = 事件数），
   而且每一条命令都要重新装配一次（与拖时间轴滑块同一条路）；这一点不在本票优化（它属于票 12 那一档
   "UI 线程 / 进度"，票面明写不许顺手做）。
3. **一次拖拽只有一个手势**：Shift 在**按下那一刻**决定整段（拖拽中途按/松 Shift 不换手势），于是
   "Shift+中键拖 = pan"这句话在整段拖拽里都成立（写在 `viewport.cpp` 的 mouseMoveEvent 注释里）。
4. **`[NAV]` / `[PIXEL-OF]` 的 schema** 见 `docs/build/qt-gui.md` 的新一节；探针不自己判"期望值"
   （只有"每条 op 恰好一行"与"投递失败要点名"这两条是探针自己的判据），期望值都在 `test_66` 里。

### 7. 没做成的事 / 没手工看到的事（如实登记）

* **真窗口那一次我只看了两张 PNG 与探针的原始输出**，没有用手在一个真的窗口里"按住中键拖" ——
  交付的鼠标事件是**合成的** `QMouseEvent`/`QWheelEvent`（走 Qt 真的投递链到控件；与票 18 同一条口径）。
  也就是说："自动化那条路走通了"，而"人的手在真实鼠标上按住中键"这一步仍然只有**人的手**能证。
* **右键今天谁也不吃**（`view_navigation_gesture()` 把 Right 判成 None）：用户原话里提到"左、右、中键"，
  但票面的键位表只要求中键 / Shift+中键 / 滚轮 / 左键（与 Blender 一致），而且这一轮**没有**上下文菜单 ——
  所以右键是"如实说谁也不吃"，不是实现了的导航。要是下一票要"Blender 的右键 = 上下文菜单"，那一格
  就是入口（现在的 `[NAV]` 行会把它印成 `gesture=none handled=0`）。
* **miku / lamb 只剩"出 PNG"这一件事**：本票的所有判据都跑在随仓库走的夹具上（`pendulum-free` 与
  `単関節振り子`），所以机器上缺 miku / lamb 不会让判据变成 skip 或假绿（文档里那条 `--window-shot` 示例
  缺资产时会红 —— 与票 07 那张图同一个处境）。
* **性能没有量**：一次拖拽 = 一次重新装配（与擦滑块同一条路）。夹具（4 根骨 / 24 顶点）与 miku
  （206 根骨）上都只跑了几十个事件，**没有**量过"连续拖 3 秒"的帧率；如实说"没量"。
* **没做的**：曲线编辑器那一档不碰；票 11 / 票 12 的活一行没碰（Help 的显示与导出进度照旧）；
  没有给"中键在**没有**会话的空窗口上拖"做静默容忍 —— 它**点名拒绝**（有意的：静默会让"窗口坏了"
  与"还没有会话"看起来一样）。
* `[NAV]` 行里我把几个 64 位指纹在本页**截短**显示（`eee2d103…`）—— 探针打出来的是完整的 64 位，
  本页为了读得下去截了；票面里那些"逐字相同"的判据读的都是**完整**的两串。


### 12. 收（tech lead 的独立验收，在主检出 master 上）

**合并**：f92ad97（no-ff；基线 b055a51）。全量在**主检出**上自己跑了一遍（日志 build/logs/gui10-accept.log）：

```text
BUILD_RC=0
PACK_RC=0
Ran 1534 tests in 1119.236s
OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 1534 个用例全部通过
TEST_RC=0
```

**计数账**：1499（票 09 收口后的实测）+ 35（本票新模块）= **1534 实测** ⇒ 与票面一致。被改的六个用例文件我逐个核过**用例数一条没变**（31 / 27 / 35 / 24 / 29 / 24），只动了"动作清单多一项"的台账。

**我自己重做了头号判据（一台相机）**。夹具 pendulum-free，先真的中键拖（60, -30），再问"骨 #1 投影到哪个像素"，然后**在那个像素上拾取**：

```text
导航那一步：[NAV] active 0 -> 1、source vmd-key-defaults -> editor-camera、
            gesture=orbit、yaw 0.6 / pitch 0.3、assembly=<cff43ea2…>（导航前是 eee2d103…）
导航之后 [PIXEL-OF] 骨 #1 支点 world=(0,1,0) pixel=(319.513763,558.56897) camera=<cff43ea2…>
            ★ 这一行报的 camera 与同一 op 那行 [NAV] 报的 assembly **同一个哈希** ⇒ 投影用的是**导航之后那台**
在 (320,559) 拾取（导航之后）：selected_bone=1 selected_name=支点   ⇒ 命中那根骨
同一像素在导航之前拾取（对照） ：selected_bone=-1（候选 4 根 / 命中 0 根）⇒ 那个像素本来什么都不命中
```

最后两行才是这一条判据的牙：那个像素**是导航之后的像素**，所以只有在"拾取用的相机 == 显示用的相机"时才可能命中 —— 它命中了，而导航前同一像素空空如也。

（我自己第一遍解析这个像素时抓错了字段——`pixel=( … )` 后面还有 view 矩阵那一串数——于是拿 (1,0) 去拾取，得到一条**看着 OK 但没意义**的结果。记一笔：读数要按字段名取，不按"最后两个整数"。）

**它自己抓到的真故障**：3cbc5e4 —— 新加的那句走查说明用了 ASCII 双引号包在 Python 字符串里 ⇒ tools/portable_common.py **import 不了**（test_02..06 一起 ImportError）。这是**全量**抓到的，不是单模块 —— 值得记：那句人话是"清单里多一项就打包红"那条规矩逼出来的产物，逼出来的东西也要过全量。

**我接受它登记的决定**：编辑器相机是"看的方式" ⇒ 不进工程文件（导航过/没导航过存出来的工程逐字节相同）、不进撤销栈、不跨会话；到界 = 夹取 + 点名（clamped=1 + 哪一端），不静默夹取也不整条拒绝；每个鼠标事件 = 一条命令 = 恰好一行日志（代价已登记）；拖拽中途不换手势。这些都不是"顺手定的"，票面里都写了理由。

**我接受的披露**：真窗口那一次是合成事件（"人的手按住中键"只有人的手能证）；右键今天谁也不吃（[NAV] 印 gesture=none，下一票要做上下文菜单就从那一格进）；miku / lamb 只用来出 PNG，判据都在夹具上；性能没量（一次拖拽 = 一次重新装配）；票 11 / 12 一行没碰。

★ **给后面几票的一条口径**（本轮中途 AGENTS.md 更新："保持 docs 整洁且极简，不要在其中记录历史"）：
票面（.scratch/…）继续承载历史与原始输出；但 docs/ 与 CONTEXT.md 里的新增要**只留现状**（是什么、怎么用、键位表），**不许**把"哪一票发现的、当年怎样"写进去。
本轮的 docs 新增（qt-gui.md 等）在交付前我会过一次，把历史味的段落挪回票面。

### 13. 后续修正：中键**上下**拖动的方向（用户报的"反的"）

**症状**（用户原话）：GUI 视口里中键上下拖动的效果是反的，左右正常。

**根因**：`editor_camera_orbit()` 里 `yaw` 用 `+dx`、`pitch` 用 `-dy` —— 一横一竖**反号**。
`dy` 是控件局部像素（左上角原点、y 向下，与拾取同一套），往下拖（dy > 0）本该"看到顶面"
（相机升高 ⇒ pitch 变大），旧式子给的是 pitch 变小（相机钻到下面去）；而水平那头本来就是
"鼠标往哪拖、物体表面往哪走"（test_66 的 `test_pan_moves_the_projected_pixel_by_exactly_the_mouse_delta`：平移 30/-10 像素，投影点正好走 30/-10 像素），
所以看着只有竖直是反的。

**改法**：`src/gui/editor_camera.cpp` 的 `pitch = before.pitch + dy * kEditorCameraOrbitRadiansPerPixel`
（两行同号，并把注释钉住"一横一竖反号 = 上下拖动的效果是反的"），到界的两句人话跟着换
（pitch 上限现在是"往下拖到头"、下限是"往上拖到头"）；`tests/test_66_viewport_navigation.py` 里
那条 orbit 判据从旧符号翻成"与 dy 同号"（`orbit:40,-20` ⇒ pitch 走 `-20 * 0.01`）。

**红绿**（同一棵树，只换 exe）：

```text
红（判据已翻、exe 还是旧的）：FAIL test_orbit_turns_the_camera_and_keeps_the_object_still
  AssertionError: 0.39999998800000003 != 0.0 within 0.0001 delta（旧的 pitch 是 +0.199999988，新符号要 -0.2）
绿（重编之后，test_66 整模块）：Ran 35 tests in 17.076s — OK
```

本页早先记的那条 `dx=100 dy=50 → yaw=1 pitch=-0.5`（§③）是**改动之前**的原始输出，按老符号读。