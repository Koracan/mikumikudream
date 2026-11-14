# 10e 报告：视口重新画起来

分支 `stageii/10e-the-viewport-draws-again`，基线 `68f48ce8`。三个提交 + 这份报告：

| 提交 | 内容 |
| --- | --- |
| `e7f1d024` | `gpu_render`：一批字节画进离屏目标（`draw_the_batch`、`make_the_offscreen_frame`，后端解析搬进 `viewport_rhi` 与 `gpu_frame` 共用） |
| `f259426e` | `operators_next`：手柄读数也拼出它画的那几段线（`the_handle_wires`，`the_handles_of` 走出文件内的命名空间） |
| `b036ec05` | `gui_next`：视口画起装配交下来的那一批（beat 装配并交接、窗口持有那一台设备、退出那行、`--picture`） |

## 一、设备、目标与管线是怎么建的

**一台设备，一扇窗口一份。** `MainWindow` 持有 `std::unique_ptr<OffscreenFrame>`（`gpu_render` 的
`make_the_offscreen_frame()`，目标那一种类型在它自己的文件里才完整，所以造它的入口也写在那里），构造时建、
退出时点名还回去：

```
[OK] offscreen session: released devices=1 targets=1 pipelines=1 static_geometry_uploads=0
```

这一行与旧那枚由同一个函数（`gpu_render/offscreen_frame.cpp` 的 `OffscreenFrame::release`）拼出来，逐字同形；
数字是这一跑真建过的东西数的。

**一次绘制 = 一批。** `Viewport::take_the_batch(scene, display, wires)` 收下这一拍的那一批，把它摆成
`RenderCoreFrame`（静置顶点流、蒙皮属性、形态偏移表、每拍的骨矩阵与形态权重、索引流、材质段、世界那几条线、
手柄那几段屏幕线、骨骼叠加层的事实），交给 `OffscreenFrame::draw_the_batch`：

1. `make_verified_rhi` 建设备（D3D11，选中的后端由 `$MMDM_RHI_BACKEND` 一条入口解析，与 `render_frame` 同一份）；
2. 按控件自己那一对像素建一张 RGBA8 纹理目标 + 深度缓冲（同尺寸复用，换尺寸重建）；
3. `RenderCore::prepare` 建管线（模型四格、世界线、屏幕线、骨骼叠加层），同一对设备+目标不再重建；
4. 上传、绘制、回读 RGBA8，控件用 `QPainter` 把这张图画到自己身上。

**这就是"离屏建"。** 控件的画面来自它自己建、自己拥有的纹理目标与回读，不是抓活视口的帧缓冲：所以
`--smoke-test` 在 offscreen 这个没有 RHI 组合能力的平台上照样把设备、目标与管线建起来（1/1/1），
`--picture` 在没有窗口的一跑里画出同一张图。D3D11 的离屏帧不依赖 QPA 的 RHI 能力；`rhi_can_arrive()` 那条规矩
管的是"把 QRhiWidget 画到活窗口上"，这一票不用 `QRhiWidget`，也没有动 `render_frame --device gpu` 那条路的策略。

## 二、批从哪来、像素对从哪来

- **批**：`src/gui_next/interface_time.cpp` 的 `beat_viewport`。播放时先走一格游标（与改前同一条），然后
  `session::assemble_viewport_scene(request, edit, stepped)` —— 它把这一批写进 `the_derived_store().assembly`
  那一槽（装配自己的驻留与账都在那里），交回来的 `ViewportScene` 原样交给控件；控件不装配、不留第二份。
- **像素对**：`the_site_in_hand(view)`，先读 `view.gesture().site`，视图没带那一格时才退到控件自己那一对
  （本层已有的同一处拼法，`gizmo_mouse` / `viewport_key` 读的也是它）。两个都没有就具名拒绝，不拿常数冒充比例。
- **叠加层与手柄**：`request.overlay = view.overlay()`，选中的模型位置由 `the_index_of_the_model` 把选择里的
  模型身份换成位置，外加选中骨、主骨、控制器、相机选中。手柄那几段线来自 `the_handles_of` 与
  `the_handle_wires`（`display.gizmo` 关着时一段都不算）——与 `handles` 那条读数、与点得中的那一份候选同源。

## 三、材质与叠加层那两条读数（判据 2、3）

素材是 `assets/fixtures/material-facts.pmx`（8 段材质，各两个三角形）与它的一份拷贝：拷贝只改一格，
`culling-disabled` 那一段材质的 diffuse 改成 `(0.95, 0.10, 0.10, 1.0)`（`build/patch_material.py`，字节长度不变）。

```
$ ./build/mmdm_gui_next.exe --picture build/pictures/mat-original.png -- add_model path=assets/fixtures/material-facts.pmx
[OK] gui picture: ... sha256=04ac8521ad758943eb901e76ad1be19125c5626c8aa96c1532b79f2c2861f036 ... instances=1 ... static_geometry_uploads=1
$ ./build/mmdm_gui_next.exe --picture build/pictures/mat-red.png -- add_model path=build/pictures/material-facts-red.pmx
[OK] gui picture: ... sha256=28d12589245bbb62a99dfb475dc311c7d78b7eb5ee0f5bc2bf05e068d50eb0ce ...
$ python build/png_diff.py build/pictures/mat-original.png build/pictures/mat-red.png
differing_pixels=6188 of 410508 box=603,226..670,316 largest_channel_difference=145
```

差异全部落在被改那一段材质自己那块几何里（68×91 的包围盒），另外七段一个像素都没动：那一格被着色器读了。
把那一格改回原值（就是没打过补丁的那一份）再画一次，像素回到 `04ac8521…` —— 与第一次逐字节相同。

叠加层（判据 3）：同一份资产、同一帧、同一对像素，`render_display overlay=on` 与不开：

```
overlay-off.png sha256=04ac8521ad758943eb901e76ad1be19125c5626c8aa96c1532b79f2c2861f036
overlay-on.png  sha256=aace6cb4c2a3357e8e5954a75ba814aa3a19169a139d14d55a3ed4408e78fdb3
differing_pixels=190 of 410508 box=370,472..385,503 largest_channel_difference=184
```

190 个像素落在 16×32 的一小块（骨标记那一处），其余四十万像素一个没动。

同一族再一条（显示声明里手柄那一格）：选中骨 #0 之后 `render_display gizmo=off` 与 `on` 差 450 个像素，
包围盒 `288,402..471,542`，最大通道差 196 —— 手柄画的是 `handles` 那条读数的同一份候选。

## 四、字节一致（判据 4）

同一枚 `build/mmdm_gui_next.exe`、同一输入（`-- add_model path=assets/fixtures/material-facts.pmx`）画两次：

```
twice-1.png bytes=1232225 sha256=04ac8521ad758943eb901e76ad1be19125c5626c8aa96c1532b79f2c2861f036
twice-2.png bytes=1232225 sha256=04ac8521ad758943eb901e76ad1be19125c5626c8aa96c1532b79f2c2861f036
cmp: the two files are byte for byte identical
```

空场景那一对（`empty-a` / `empty-b`）同样逐字节相同（`sha256=7e45e55a…`，1232225 字节）。这一条只在本票自己的
可执行文件内比较：不与旧那枚比、不与 CPU 光栅比（那两条判据已被撤掉）。

## 五、判据 1、5、6 的读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `./build/mmdm_gui_next.exe --smoke-test` | 19 行照旧（18 个 objectName + 汇总行，形状与 10b4c 一致），末行 `[OK] offscreen session: released devices=1 targets=1 pipelines=1 static_geometry_uploads=0`，exit 0；冒烟那一跑没有模型，所以静置几何上传是 0 |
| 1 | `--picture`（带一份资产） | `devices=1 targets=1 pipelines=1 static_geometry_uploads=1 backend=D3D11 adapter="Intel(R) Arc(TM) 130T GPU (16GB) …"` |
| 5 | 影子树自己那些 `#include` 行的前缀 | `gui_next` 79、`operators_next` 39、`core` 11、`session_next` 5、`io` 4、`cpu_render` 3、`gpu_render` 3、`report` 2、`host_next` 2；`gui/`、`session/`、`operators/`、`control/`、`cli/`、`render/` 一个都没有 |
| 5 | `src/gui_next/CMakeLists.txt` 的 `target_link_libraries` | `Qt6::Widgets`、`mmdm_host_next`、`mmdm_operators_next`、`mmdm_session_next`（另一行只有 `Qt6::GuiPrivate`：设备那一层读平台能力） |
| 5 | `gpu_render` 的源 | 显式清单 5 份：`offscreen_frame.cpp`、`render_core.cpp`、`texture_table.cpp`、`viewport_rhi.cpp`、`bone_overlay_layer.cpp` |
| 6 | `mise run build` | exit 0；改过的 TU 零 warning（既有 `core/persistent_key_map.h:91` 那一条照旧） |
| 6 | `mise run lint` | exit 0 |
| 6 | `./build/shadow_tree_runs.exe` | `instrument done steps=483 failures=0`（与 10b4c 同一读数，这一票没加探针） |
| 6 | `mise run test --tier fast --no-build -j 6` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0，结果文件 `build/test-results/20261113T123027Z-fast-j6.txt` |
| 6 | 先 `mise run portable-build`（exit 0），再 `mise run test --tier full --no-build -j 6` | `cases=196 passed=196 failed=0 errored=0 skipped=0`，exit 0，`@b036ec05`、`dirty=yes`、`stale=no`，结果文件 `build/test-results/20261113T124811Z-full-j6.txt` |
| 6 | 旧那枚 | `mmdm_gui.exe --smoke-test` exit 0（末行仍是 `released devices=0 targets=0 pipelines=0 static_geometry_uploads=0`——旧那一枚没建过设备），`--self-test` 与影子那枚逐字相同，`--api-json` 111 条 |

`--api-json`：`mmdm.exe` 72 条、`mmdm_gui_next.exe` 111 条，与改前相同（这一票没有加算子）。

## 六、ADR 0023 里哪几条在这一票落地

| ADR 那一条 | 这一票怎么落的 |
| --- | --- |
| 两个成员共用装配出来的几何与材质段、相机、显示声明与编码，着色不共用 | 落地。这一票只动 gpu 那一半：批（含材质段与骨骼叠加层的事实）由 `assemble_viewport_scene` 交出来，cpu 渲染器与它的代码一行未动；两条路的着色仍不共用（cpu 只画灰模） |
| 渲染下限冻结，新的观感只往 GPU 那一侧加 | 落地：cpu 那一路没有多一行 |
| RHI 绘制那一半住 `src/gpu_render/`，源文件按显式清单进界面层目标 | 落地：`src/gui_next/CMakeLists.txt` 那一份显式清单（见第五节）；GLOB 仍只认本层 |
| 装配交出的是身份 + 两半几何（资产几何共享、顶点流自有） | 落地：控件收下的是 `ViewportScene`（`AssetGeometryRef` 共享所有权，顶点流是池子里的那一块，交接只移动），绘制按 `asset_geometry_id` 命中、按 `beat.version` 命中，一个字节都不重写 |
| 交画面那一拍在相位账上占两格 | **没有落地，且是有意的**：`session/phase_ledger.h` 是旧层的计时帮手，票面给的两条路里我选了"不记"——新视口一次计时都不写，所以相位账上这两格在新层里还不存在 |
| gpu 只抓活视口的帧缓冲被否掉 | 落地：画面来自自己建的纹理目标与回读，与有没有窗口无关 |
| 表里没有 gpu 那一格就是具名拒绝；`mmdm_gui_next` 的 `render_frame` 该有 cpu,gpu，`mmdm_next` 只该有 cpu | **没有落地**：这一枚前端今天连渲染器表都没装（`interface_layer_renderers.cpp` 与 `gpu_frame.cpp` 都没进它的源清单），`render_frame` 那条实现也还没走渲染器表。见第八节 |

## 七、与票面字面不同的四处

### 7.1 像素对读的是 `the_site_in_hand(view)`，不是裸的 `view.gesture().site`

它先读 `view.gesture().site`（票面要的那一格），视图没带时才退到控件自己那一对。这是本层已有的那一处拼法
（`gizmo_mouse`、`viewport_key` 与视口读数都读它），不是第二份值：控件是唯一知道"多大"的地方，而手势那几次调用
会把那一对写回视图。

### 7.2 `gpu_render` 的显式清单是 5 份，不是旧那枚的 7 份

`gpu_frame.cpp` 与 `interface_layer_renderers.cpp` 没进清单，原因是它们把这一枚前端拉回旧会话宿主：
`gpu_frame.cpp` 通过 `session::the_offscreen_session()` 取设备，而那个入口在 `host_next/app_session_host.cpp` 里
造的是旧 `AppSessionHost`（连带 `ControlPort` 与脚本解释器，链不上）。这一票的视口不需要那条路：设备由窗口自己
持有。于是"渲染器表里有 gpu 那一格"这件事今天在影子前端里还不成立——它要的是 `render_frame` 那条实现改走渲染器
表，那是另一票。

### 7.3 设备由窗口持有，不是宿主

旧那枚的设备挂在旧会话宿主上（`OffscreenSession` 那条缝）。新层宿主（`host_next::SessionHost`）只持三份值、
不放设备，所以这一票把它放在唯一比批次活得久的东西上——窗口。一个进程一扇窗口，所以一台设备；退出时点名还回去。

### 7.4 旧那枚的相位账两格没有对应物

见第六节最后两行：新视口不记时。

## 八、这一票没画的那几处

- **相机图形（注视点圆点与视锥）**：装配把它的线段放进 `bone_overlay.frustum`，绘制层照画，但
  `the_camera_gizmo_is_drawn` 在今天这条路上没有让它出现（读数是 190 个像素全在骨标记那一块）。这不是绘制层的
  缺失，是那一格的值本身；要不要让它出现是叠加层那一格的事，不在本票。
- **`pixel_of`**：它要的是"骨 → 像素"的投影，那个入口不在这一层的表里；这一票只把它的拒绝词从"这一枚不画"
  改成实话（"画得出画面、但没有那条投影"），行为不变。
