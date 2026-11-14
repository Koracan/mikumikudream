# 06b 报告：画面与拾取搬进算子层

分支 `stageii/06b-the-picture-and-the-pick`，基线 `1ea733ca`。两个提交：

- 族、器械与那一条补写的视图写：`src/operators_next/picture.h`（11 行）、`picture.cpp`（454 行）、`view_writes.cpp` +74 / -0、`tests/the_shadow_tree_runs.cpp` +224 / -1（器械 230 → 253 步）。
- 读数：本文件，`progress.md` 59 → 62、14 → 11。

旧树一行未动；产品 73 条、两个 exe 的 sha256 与基线逐字相同。

## 零、两处名字（票面写混了，收尾按裁决纠正）

产品的这两条是**不同的算子**，票面把它们写反了：

| 名字 | 产品里它是什么 | 答案 |
| --- | --- | --- |
| `render_display` | 写视图的四个显示开关（handles / grid / axes / overlay），`src/operators/session_rows.cpp:1135` | `AnswerWith<View>`，写面 `{false,true,false}` |
| `render_frame` | 把这一帧画成一张 PNG，`src/render/render_frame_session_operator.cpp` | `Answer` + `outputs`，写面空 |

我第一版按票面把"画一张画面"做成了 `render_display`。用户裁决：那是票面写错了，实现（画画面 + `outputs`）是对的，错的是名字。收尾做了两件事：

1. **画画面那一条改名 `render_frame`**，形参表照旧树那一条的声明逐字取：`--output`（必）+ `--device`（可选，值集 `cpu,gpu`），帮助文本也逐字搬。旧树那条没有宽高形参——它的宽高来自装配（`assemble_the_view(ctx.viewport, ...)`，而 `ctx.viewport` 是这一跑交进来的像素对：窗口是控件大小，无窗口那一跑是 `kCanvasWidth`×`kCanvasHeight` = 1280×800）。新层的对应物是**视图里那一格现场**（`view.gesture().site`，`ViewportSite`）：画面按视图携带的那个视口画，视图没携带就按名拒绝——没有第二份宽高，也不发明缺省值（无窗口那一跑的 1280×800 是前端的现场，10 那一票把它落进视图）。
2. **补了一条真正的 `render_display`**：四个开关、`AnswerWith<View>`、纯四形参、写面 `{false,true,false}`，写的是视图那一格的门 `session::write_the_display`（视图一次都不自己拼）。参数与拒绝文案照旧树逐字。

## 一、三条的形状

| 算子 | 形参 | 返回类型 | 写面 | 纯度 | 答案 |
| --- | --- | --- | --- | --- | --- |
| `pick` | `x`、`y`（必，Number）、`width`、`height`（必，Integer）、`model`（可选，Text） | `Answer` | `empty()` | 纯 | `AnswerShape::Text`：一个 JSON 对象 |
| `render_frame` | `output`（必，Text）、`device`（可选，Text，`cpu,gpu`） | `Answer` + `outputs`（一条，role=`png`） | `empty()` | 纯 | `AnswerShape::Text`：一行 |
| `render_display` | `gizmo`、`grid`、`axes`、`overlay`（四个 Switch，都可选，至少点一个） | `AnswerWith<session::View>` | `{false,true,false}` | 纯 | `AnswerShape::Text`：一行 `display: gizmo=… grid=… axes=… overlay=…` |

写面与纯度都是实现的签名算出来的。`picture.cpp` 末尾这四行、`view_writes.cpp` 里那一对，就是证据：

```cpp
// picture.cpp
static_assert(writes_of_the_implementation<decltype(&the_pick_under_a_pixel)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_frame_drawn_to_a_file)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_pick_under_a_pixel)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_frame_drawn_to_a_file)>);

// view_writes.cpp
static_assert(writes_of_the_implementation<RenderDisplayWrite> == Writes{false, true, false});
static_assert(!touches_the_state_of_the_implementation<RenderDisplayWrite>);
```

器械里那三行（`probe=picture` 的开头）：

```
face name=pick document=no view=no history=no
face name=render_frame document=no view=no history=no
face name=render_display document=no view=yes history=no
```

**拒绝的句子**（旧树的逐字搬运，名字按新树的说法）：

```
pick: refusing: the pixels used for picking are 0x0 (both width and height must be > 0) - without a pixel pair
  there is no screen geometry; nothing was read
pick: refusing: <the_model_a_call_names 的一句>; nothing was read
pick: refusing: the model this call names (#1) names no file this session parsed, so there is no skeleton a pixel
  could be put under; nothing was read
render_frame: refusing: it has to name --output: a picture that is written nowhere is not a picture; nothing was drawn
render_frame cannot draw with 'gpu': this layer draws with the cpu raster and holds no graphics device, so it has no
  renderer named 'gpu' (it draws with 'cpu'); nothing was done
render_frame: refusing: the pixels this run draws on are 0x0 (both width and height must be > 0) - a picture is drawn
  at the size of the viewport the view carries, and this view carries none; nothing was drawn
render_frame: refusing: no side of a picture is longer than 16384 pixels, and this view carries 20000x64; nothing was drawn
render_frame: refusing: the picture was drawn and not written:<png 那一层的句子>; nothing was written to disk
render_display: refusing: it has to name at least one of --gizmo / --grid / --axes / --overlay (a call that changes
  nothing is refused rather than counted as a press); nothing was done   <- 逐字取自旧树
```

**`pick` 的答案**是一个对象，一格一义：`frame`、`pixel`、`viewport`、`model_index`/`model_identity`/`model_name`（命中了谁）、`hit`、`handle`（`marker` 或 `camera-gaze`，"哪个把手"）、`shape`（圈 / 方 / 菱形 / 注视点）、`bone`/`bone_name`/`controller`（哪根骨或哪个非骨控制器）、`t`、`depth`（深度）、`pixel_distance`、`marker_reach`、`candidates`/`hits`、`camera_source`、`problem`。深度取赢下这个像素的那条候选自己那一格（`PickCandidate::depth`，即选择时用的那个数），不是再投影一次；命中注视点时深度是注视点的相机空间 z（同一个投影矩阵）。

**像素对为什么是 `pick` 的形参、而不是 `render_frame` 的形参**：一条纯读数没有会话之外的现场，`ViewportSite` 自己的注释就写着"它不是会话的一格——同一份会话可以被两个不同尺寸问"，于是"这个像素在哪块画布上"是**这一次调用**的格（`handles` 那一族已经这么做了）；而"把这一帧画成一张画面"画的是**这一份视图**的那一帧，视口多大是视图自己的现场，于是它读视图那一格。旧树两条都从 `ctx.viewport` 拿，正因为旧树只有"借条"这一种现场；新层把现场拆成两半：关于一次提问的进形参，关于一份值的进值。

## 二、姿态从哪来

一条链，四站，每一站都只是"去要"：

1. **哪一帧**：`the_frame_this_session_stands_on(edit, view)`（`values.h`，游标压进时间线自己的区间，`handles` 读的也是这一处）。
2. **世界**：`the_world_stands_on_the_frame(edit, export_view, frame)`（`world.cpp`）——按**导出规则**走：从起始帧带预滚、一帧一帧跑到这一帧。`export_view` 是 `session::write_the_preview(view, kPreviewExport)` 交回来的那一份视图副本：视图是值，改一格就是另一份值，于是"这一趟要哪一套世界"是一个参数。
3. **姿态**：`the_derived_store().the_pose_at(edit, export_view, frame)`（`RigSlot`：键是编辑数据身份 + 视图的帧键 + 帧号）。`picture.cpp` 里没有一处 FK、没有一处 IK、没有一处物理，只有"要姿态"这一句。
4. **相机**：`the_camera_the_viewport_looks_through(edit, view, frame)`——附着着、或编辑器相机没在用，就是场景相机那一轨（上面盖着这一帧的相机候选）；否则是编辑器相机。三格：镜头轨、附着一格、编辑器相机。与 `handles`、`view_writes` 读的是同样的三格，于是"画出来的那一帧"与"点得中的那一帧"是同一台相机摆的。

拾取的几何本身不重写：`session::pick_bone(...)`（`src/session/selection.cpp`，"画出来的标记就是点得到的标记"那一份解法）与 `pick_the_camera_gaze` 是当年在旧树里试出来的知识，这一层只按旧 gizmo 的次序编排：注视点圆点先判（它画不画与它点不点得中读的是同一处：`the_camera_gizmo_is_drawn`），再判骨的标记。

画面那一侧同理：静置网格 `build_skin_mesh`、骨矩阵流 `bone_matrix_stream`、形态权重（求值那一份自己带的）、索引流（资产自己带的）交给 `cpu_render::raster_the_frame`；蒙皮由渲染器那一侧自己做。写盘是 `cpu_render::write_png_rgb8`，落盘之后再读一遍盘取字节数与 `sha256_file`：答案是"盘上那一份"，不是"我打算写的那一份"。

## 三、画面为什么是值的函数

```
三份值（编辑数据 → 帧 → 世界 → 姿态） + 视图里的相机那几格、显示开关与视口那两格 + 形参（路径、设备）
   -> 光栅化（cpu_render）-> RGBA8 -> PNG 字节
```

- **世界是缓存，不是输入**：导出规则下每一趟都从起始帧重放同一条路，所以"世界此刻走到哪"不进画面——删掉存储，画面重放一遍一个字节都不变。
- **没有第二个输入**：没有时钟、没有随机、没有设备状态、没有上一趟留下的字节（`Canvas` 每趟新造）。
- **量到了**：探针在同一帧上画两次，两次 `sha256` 都是 `301f8f5577…`、`bytes=12420`。
- **不在画面里的三样**：渲染设备（前端那一格；这一条只画 cpu 光栅，`--device` 点名 cpu 之外的名字按名拒绝）、手里那张画面（界面层）、宽高（视图那一格，见第零节）。

## 四、画面里画了什么、没画什么

- 画：每一份模型的静置网格蒙到该帧的骨矩阵流上、世界网格、三根世界坐标轴（读 `view.display()`；cpu 光栅只读 `grid` 与 `axes`）。
- 不画：骨骼叠加层与场景相机的图形（那是 gpu 那一层的活，"the gpu renderer draws it, the cpu renderer does not"）、贴图（cpu 按中性灰画）。两条都是既有那一层自己的形状，不是这一票的省略。
- 因此 `render_display` 的 `overlay` 开关在 cpu 画出来的那张图上没有像素：它写的是视图那一格，画它的是 gpu 那一层。这两条算子各说各的，谁也不假装替谁。

## 五、`render_display` 为什么是第十一条视图写

它写的是视图的两格（`display()` 三开关 + `overlay()`），返回 `AnswerWith<View>`，与 06a 搬过来的那十条同形，所以它住在 `view_writes.cpp`、注册在 `register_the_view_writes()` 里，用同一个 `a_view_write`、同一道 `session::write_the_display` 门、同一个 `keep_the_view`（拒绝也要交一份视图）。旧树那句"必须点名四个里的至少一个"原样落在实现里：不点名 → 按名拒绝、视图一个字节不动。`a_named_switch` 是那一族已有的那个（"没给"与"给了空值"同一支，与旧树一致）。

## 六、器械：第十三个探针

`probe_the_picture`：自己一台 `SessionHost` + `new_project` + `open_session(start=0,end=30)` + `add_model(assets/fixtures/chain-hang.pmx)` + `set_frame(15)` + 器械自己的一次视图写 `instrument_set_the_viewport_pixels(64,64)`（画面按视图携带的视口画，所以先把那一格放进视图——与窗口把控件尺寸放进视图是同一格）。23 步，器械 230 → 253 步：

```
step=7  picture when=once                    path=build/tmp/06b/picture.png bytes=12420 sha256=301f8f55…
step=9  picture when=again-on-the-same-frame path=build/tmp/06b/picture.png bytes=12420 sha256=301f8f55…
step=10 picture when=the-two-draws-compared  same=yes bytes_on_disk=12420
step=12 pick when=the-middle       hit=no  handle=       shape=       bone=-1 bone_name= controller= depth=0  t=null candidates=2 hits=0
step=14 pick when=the-hanging-bone hit=yes handle=marker shape=square bone=0  bone_name=<骨名> controller= depth=45 t=46.0881805 candidates=2 hits=2
step=16 pick when=the-corner       hit=no  handle=       shape=       bone=-1 bone_name= controller= depth=0  t=null candidates=2 hits=0
step=17 picture when=after-the-readings-and-the-file view_identity=c940f945… edit_identity=ff86ab9b… history_cell=ff86ab9b…
step=18 display when=before gizmo=on  grid=on  axes=on overlay=off view_identity=c940f945…
step=20 display when=after  gizmo=off grid=off axes=on overlay=on  view_identity=2c7eb205…
step=22 display when=refused-naming-none refused=yes view_same=yes
step=23 picture when=cleaned path=build/tmp/06b/picture.png gone=yes
probe=picture done steps=23 failures=0
instrument done steps=253 failures=0
```

两次拾取的答案（原样，各一个对象）：

```
{"frame":15,"pixel":{"x":32,"y":32},"viewport":{"width":64,"height":64},"model_index":0,"model_identity":"#1",
 "model_name":"<模型名>","hit":false,"handle":"","shape":"","bone":-1,"bone_name":"","controller":"","t":null,
 "depth":0,"pixel_distance":0,"marker_reach":0,"candidates":2,"hits":0,"camera_source":"vmd-key-defaults","problem":""}
{"frame":15,"pixel":{"x":1,"y":1},"viewport":{"width":64,"height":64},"model_index":0,"model_identity":"#1",
 "model_name":"<模型名>","hit":false,"handle":"","shape":"","bone":-1,"bone_name":"","controller":"","t":null,
 "depth":0,"pixel_distance":0,"marker_reach":0,"candidates":2,"hits":0,"camera_source":"vmd-key-defaults","problem":""}
```

**"正中落空"是这台样本的实话，不是拾取的病。** `chain-hang.pmx` 只有 7 根骨，点得中的是 2 根（其余被物理驱动，按"画出来的那一组就是点得到的那一组"过滤），两根都挂在画面下半（这台 64x64 的画面里 y≈48..60）。所以探针除了"正中"与"角落"各问一次，还按同一口径问了一次 (32,56)，把命中那一支也量到：`hit=yes`、`handle=marker`、`shape=square`（能平移的骨画方）、骨号、`depth=45`、`t=46.0881805`、`pixel_distance=2.54`、`marker_reach=7.5`。坐标是扫格量出来的，器械里没有"这一格必定中"的硬猜。

**三个身份**：拾取与画面那两步之前取一次、之后取一次，逐字比较（`step=17`）。拾取**不动选择**——旧树那条 `pick` 兼着"选中那根骨"，新的是读数，选中走 `select_bone` / `select_row`（06a 已搬）。

**四个开关的前后两行**：`step=18` 是值自己的格（这一层今天没有把四个开关印出来的读数，`appearance` 印的是画面键），`step=20` 是同一格加上答案那一句（`display: gizmo=off grid=off axes=on overlay=on; this call wrote the view and nothing else…`），两行逐格一致；视图身份 `c940f945…` → `2c7eb205…`，编辑数据与史格一个字节没动。最后一条是反证：不点名四个里的任何一个 → 按名拒绝、视图回到原处（`view_same=yes`）。

## 七、共享文件

`values.h`、`reading_text.h`、`derived_store.h`、`answer.h` 这一票 **0 行**。`tests/the_shadow_tree_runs.cpp` +224 / -1，逐行理由：

- 第 1 行：`#include "core/display_options.h"`——器械要读四个开关那两格。
- 第 17 行：`#include "operators_next/picture.h"`——器械要叫得到新族的注册入口。
- 第 1465–1476 行：`the_viewport_pixels_are`（12 行）——器械自己的一次视图写，把视口像素对放进视图（画面按视图那一格画）。
- 第 1719–1913 行：`probe_the_picture`（184 行）——第十三个探针本体。
- 第 1963–1975 行：`instrument_set_the_viewport_pixels` 的注册（Internal，两个 Integer 参数）。
- 第 1930 行：`mmdm::operators::register_the_picture_family();`——器械自己按族注册。
- 第 1976 行：`std::array<Probe, 12> probes;` → 13——多一台探针一台一份计数。
- 第 1989 行：`probe_the_picture(probes[12]);`——按既定顺序排在最后。

`view_writes.cpp` +74 / -0：就是第十一条（实现 + 两个 `static_assert` + 注册），一行没改那十条。

## 八、注释

`picture.h` 一处（这两条为什么同属"画面"且都不写三份值）。`picture.cpp` 九处，逐条理由：

- `the_scene_camera_at`：候选盖在轨上这件事必须说，否则读者会以为它与装配读的不是同一台相机。
- `the_camera_the_viewport_looks_through`：三格里哪一格决定"看的是谁"。
- `the_pose_the_picture_stands_on`：**这一票最该写的一句**——为什么强制导出规则（画面是值的函数，不是世界走过来的那条路的函数），以及"这里不求值"。
- `PickReading`：深度为什么取赢下来那条候选自己那一格。
- `the_candidate_that_won`：为什么这一处能反查出决定来自哪条候选。
- `the_pick_the_call_names`：为什么像素对是这一次调用的格而不是会话的格。
- `the_frame_the_call_names`：为什么路径与设备在这里判、而大小不在这里（大小是视图那一格）。
- `the_canvas_this_view_carries`：宽高从哪来、为什么只此一处。
- `the_frame_drawn_to_a_file` 里一处：每实例那三半是什么、为什么它们要活过那次绘制（渲染器只借不拿）。
- 那一排 `static_assert`：写面与纯度是读出来的。
- `view_writes.cpp` 新增一处：四个开关是视图的一格、为什么"一个都不点名"要按名拒绝。
- 探针三处：这台宿主为什么要有 30 帧、为什么先把视口像素对放进视图、两次拾取为什么按同一口径问三次。

## 九、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0，`[OK] build/mmdm.exe`；全档那一趟从零 configure（`build/full-check` 日志）20 条 `warning:`，与 06a 报告记的基线是同一批：`third_party/nanoem` 的 `strncpy` 弃用 9 条、`src/core/persistent_key_map.h:91` 10 条（只在 gui/cli 那几个 TU 里报）、`src/gui/structure_view.cpp:73` 的 `-Wswitch` 1 条；`picture.cpp`/`view_writes.cpp`/器械在这条日志里各 0 条 warning |
| 1 | `mise run lint` | exit 0 |
| 1 | `clang-format --dry-run --Werror`（`picture.*`、`view_writes.cpp`） | 0 处；器械里既有的行本来就不合格式，这一票没有重排它们（新增的行逐个过了格式化器） |
| 2 | 三条注册 + 写面 + 纯度 | 第六节那三行 `face`；两处 `static_assert` |
| 2 | `progress.md` | 59 → **62**，还剩 14 → **11**（`render_frame` 这个名字也进了新层） |
| 3 | `./build/shadow_tree_runs.exe`（cwd = 本工作树根） | exit 0，`instrument done steps=253 failures=0`，其中 `probe=picture done steps=23 failures=0` |
| 4 | `git diff --stat 1ea733ca -- src/operators src/gui src/session src/core src/cli src/render src/cpu_render` | 空（旧树零改动） |
| 4 | `./build/mmdm.exe --api-json` | 73 条（未变） |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`，与基线逐字相同 |
| 5 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0 |
| 6 | 本文件 | — |

## 十、下一票接点

- **世界 → 姿态 → 画面那一折（09a3）**：物理写回今天只落在存储的姿态通道（`PoseSet`）里，没有折回求值器的 `results()`；补上时 `picture.cpp` 一行不用改（它读的已经是存储给的姿态）。
- **静置网格**：`build_skin_mesh` 每一趟现建（按资产说、不按帧说）。要省的话它是存储的一格（键是资产身份），不是形参、不是会话的格。
- **相机那三格**：新层里已是第三份同形组合（`rig_family.cpp`、`view_writes.cpp`、`picture.cpp`）；09b 搬视口那一套机器时合成一处。
- **10**：`render_frame` 的 `--device` 那一格（设备是前端的事实）、以及无窗口那一跑把 1280×800 落进视图那一格，都在那一票；`render_display` 的四个开关已经就位，前端按名调用即可。
- **跨模型的拾取**：`pick` 今天只问"这次点名的那一份模型"，`decide_pick_core` 的候选表里没有模型号；要一次问整个场景，先给 `PickCandidate` 加一格模型（`selection.h`）。
