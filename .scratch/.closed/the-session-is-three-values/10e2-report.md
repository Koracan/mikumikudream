# 10e2 报告：`render_frame --device gpu` 回到影子前端

分支 `stageii/10e2-render-frame-with-the-gpu-member`，基线 `7051cfda`。

| 提交 | 内容 |
| --- | --- |
| `c5562f4a` | `gpu_render`：gpu 那一格画在前端手里那一台上（设备由窗口交进来，判断改成"拿不拿得到 QRhi"，叠加层事实挂到请求上） |
| `b98aaa9e` | `render_frame` 经渲染器表画，两个成员共用装配交出来的那一批；`gui_next` 把设备与画布交出去并把 gpu 那一格装进表（显式清单加两份源） |
| 这份报告 | 五条读数与三处与票面字面不同的地方 |

## 一、这一票落了 ADR 0023 的哪几条

| ADR 那条 | 怎么落的 |
| --- | --- |
| 两个成员共用装配出来的几何与材质段、会话的视图相机、显示声明与 PNG 编码，着色不共用 | 落地。`render_frame` 不再自己造几何：它调 `assemble_viewport_scene`（与视口同一处装配），交出来的 `ViewportScene` 原样翻成一条 `RenderRequest`（索引流、材质段、贴图表、资产几何身份、骨矩阵版本都是借来的那两份），两个成员拿的是同一份。cpu 那一路一行未动（它一个材质字段都不读） |
| 渲染下限冻结，新的观感只往 GPU 那一侧加 | 落地：cpu 那一路没有多一行 |
| RHI 绘制那一半住 `src/gpu_render/`，源文件按显式清单进界面层目标 | 落地：`src/gui_next/CMakeLists.txt` 的显式清单 5 份 → 7 份（多 `gpu_frame.cpp`、`interface_layer_renderers.cpp`），仍是源清单、不是链 Qt 的静态库 |
| 表里没有那一格就是具名拒绝，不是悄悄退回 cpu | 落地：`render_frame` 的 device 那一格由渲染器表的名字拼，绘制也走 `RendererRegistry::find`；表里没有那个名字就点名说没有它 |

## 二、五条读数

### 判据 1：gui_next 两格（cpu、gpu），gpu 真的答得出

```
$ ./build/mmdm_gui_next.exe --api-json          # render_frame 的 device 那一格
111 operators
[['cpu', 'gpu']]

$ ./build/mmdm_gui_next.exe --call set_render_device device=gpu
  log: [OK] set_render_device: this run asks for 'gpu'; the front end keeps the cell and this layer holds none - it is
       not an edit (no undo entry, no dirty bit) and it does not travel with the project
[OK] offscreen session: released devices=1 targets=0 pipelines=0 static_geometry_uploads=0

$ ./build/mmdm_gui_next.exe --call render_frame output=build/pictures/none.png device=vulkan
[FAIL] render_frame cannot draw with 'vulkan': this build of the program has no renderer named 'vulkan' (it draws
frames with cpu, gpu): which renderers a build carries is decided when it is linked; nothing was done
```

`set_render_device gpu` 那一跑里的 `devices=1` 是"真的建了一台"：这一格由真建一次设备来答，不是问属性。

另一半（表里只有 cpu）在这棵树里没有 `mmdm_next`（10c1 那枚还没进来），所以用界面层交空表的那一版读同一个表：

```
$ ./build/mmdm.exe python build/renderers_of_the_cli.py      # mmdm.exe 的 interface_layer_renderers() 交 {}
REFUSED: [FAIL] set_render_device: choosing 'gpu' would not be honoured - this build of the program has no renderer
named 'gpu' (it draws frames with cpu): which renderers a build carries is decided when it is linked
```

影子树里 gpu 那一格的唯一来源是 `src/gpu_render/interface_layer_renderers.cpp`，它只在 `mmdm_gui_next` 的源清单里；
命令行那一版不链它，于是表里只有渲染器库自带的 cpu，`render_frame.device` 那一格也就只有 cpu。

### 判据 2：两枚渲染器必须不同，差异归到材质与叠加层

素材是 `assets/fixtures/material-facts.pmx`（8 段材质各两个三角形）。为了把"渲染器的设计差别"与"两条光栅器的像素
规则"分开，这一组对比把网格与坐标轴关掉（`render_display grid=off axes=off`）：那两条线两边读同一份
`overlay_segments`，但一条直线的像素规则两枚光栅器差一格，那不是设计差别（见第三节 3.4）。

```
$ ./build/mmdm_gui_next.exe --picture build/pictures/s3.png -- add_model path=assets/fixtures/material-facts.pmx \
      -- render_display grid=off axes=off \
      -- render_frame output=build/pictures/plain-cpu.png device=cpu \
      -- render_frame output=build/pictures/plain-gpu.png device=gpu
$ python build/png_diff.py build/pictures/plain-cpu.png build/pictures/plain-gpu.png
differing_pixels=48776 of 410508 box=63,226..755,316 largest_channel_difference=170
```

差异全部落在模型自己那八块几何里（八块各 68×91 并排），画布其余部分一个像素都不动。

**材质只被 GPU 读**：把 `culling-disabled` 那一段的 diffuse 从 `(0.7,0.2,0.7,1.0)` 改成 `(0.95,0.10,0.10,1.0)`
（`build/patch_material.py`，字节长度不变：2947 → 2947），同一帧、同一对像素再画：

```
$ ./build/mmdm_gui_next.exe --picture build/pictures/s2.png -- add_model path=build/pictures/material-facts-red.pmx \
      -- render_display grid=off axes=off \
      -- render_frame output=build/pictures/red-cpu.png device=cpu \
      -- render_frame output=build/pictures/red-gpu.png device=gpu
$ python build/png_diff.py build/pictures/plain-gpu.png build/pictures/red-gpu.png
differing_pixels=6188 of 410508 box=603,226..670,316 largest_channel_difference=145
$ python build/png_diff.py build/pictures/plain-cpu.png build/pictures/red-cpu.png
differing_pixels=0 of 410508 box=none largest_channel_difference=0 identical=yes
```

GPU 那一张变、CPU 那一张逐字节不变（两张都是 `sha256=38583d32b66c7d6b5d122f6d770cef823fbff2335e0b0b676ec64a99ceb7afa4`），
68×91 的包围盒正是被改那一段材质自己的几何。

**叠加层只被 GPU 画**（`render_display grid=off axes=off overlay=on`）：

```
gpu: overlay off vs on -> differing_pixels=190 of 410508 box=370,472..385,503 largest_channel_difference=167
cpu: overlay off vs on -> differing_pixels=0 of 410508 identical=yes
```

**同一份装配再一条**：带一份资产、`grid=off axes=off overlay=on` 时，`render_frame --device gpu` 写出的 PNG 与
视口自己那一张逐字节相同（两张都是 `sha256=38656564ce4a67f1c5988ec9992b8e6a6b3a57ce7acb137c635931be18783819`）：
同一份装配、同一台设备、同一批字节。

### 判据 3：同一枚 exe、同一输入画两次逐字节相同

```
$ ... -- render_display grid=off axes=off overlay=on -- render_frame output=build/pictures/twice-gpu-1.png device=gpu
$ ... -- render_display grid=off axes=off overlay=on -- render_frame output=build/pictures/twice-gpu-2.png device=gpu
twice-gpu-1.png sha256=38656564ce4a67f1c5988ec9992b8e6a6b3a57ce7acb137c635931be18783819
twice-gpu-2.png sha256=38656564ce4a67f1c5988ec9992b8e6a6b3a57ce7acb137c635931be18783819
cmp: the two files are byte for byte identical
```

空场景那一对（`gpu-offscreen.png` 与另一跑里的 `after-format-gpu.png`，两个进程）同样是 `sha256=7e45e55a…`、
1232225 字节。

### 判据 4：离屏上 `--device gpu` 画得出 PNG

```
$ QT_QPA_PLATFORM=offscreen ./build/mmdm_gui_next.exe --call render_frame output=build/pictures/gpu-offscreen.png device=gpu
[OK] render_frame status=ok ok=yes refused=no
  text: render_frame: path='build/pictures/gpu-offscreen.png' bytes=1232225
        sha256=7e45e55a100c46d6dc4408f715aa05228283a73896e3ff5fec783780b3b18af7 width=756 height=543 frame=0
        models=0 camera=vmd-key-defaults renderer=gpu backend=D3D11
        adapter='Intel(R) Arc(TM) 130T GPU (16GB) (vendor=0x8086 device=0x7d51 type=unknown)'
        devices=1 targets=1 pipelines=1 static_geometry_uploads=0 bone_overlay_beats=1 bone_overlay_rebuilds=1
        bone_overlay_capacity_bytes=0; a picture is a product on disk and not a cell: this call wrote none of the three values
[OK] offscreen session: released devices=1 targets=1 pipelines=1 static_geometry_uploads=0
```

`devices=1 targets=1 pipelines=1` 与 `adapter="Intel(R) Arc(TM) 130T GPU (16GB)"` 就是"能不能拿到 QRhi"的答案：问的是
拿不拿得到一台离屏设备，不是平台插件有没有 RHI 组合能力。带资产的那一跑 `static_geometry_uploads=1`。

### 判据 5：影子树、器械、两档测试、旧那枚

| # | 命令 | 读数 |
| --- | --- | --- |
| 5 | 影子树自己的 `#include` 前缀（`grep -rhoP '#include "\K[^/"]+' src/{gui_next,operators_next,session_next,host_next,core,io,report,gpu_render}`），基线 `7051cfda` 与 HEAD 各一次 | `session/` 62 → 60（`gpu_frame.h` 的 `session/bone_overlay.h` 与 `gpu_frame.cpp` 的 `session/offscreen_session.h` 都掉了）；其余前缀只随本票新增的层内 include 动了一两处；新增的 include 行里唯一一条旧层的是 `src/gui/main.cpp` 的 `session/offscreen_session.h` —— 那是旧那枚的前端自己，影子树一条也没有 |
| 5 | 影子树的链接行 | 与改前同一行：`Qt6::Widgets / mmdm_host_next / mmdm_operators_next / mmdm_session_next`（另加 `Qt6::GuiPrivate` 一条，见 3.5） |
| 5 | `./build/shadow_tree_runs.exe` | `instrument done steps=483 failures=0`（与 10e 同一读数） |
| 5 | `mise run build` / `mise run lint` | 都是 exit 0 |
| 5 | `mise run test --tier fast --no-build -j 6` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0，结果文件 `build/test-results/20261113T134835Z-fast-j6.txt` |
| 5 | 先 `mise run portable-build`（exit 0），再 `mise run test --tier full --no-build -j 6` | `cases=196 passed=196 failed=0 errored=0 skipped=0`，exit 0，`dirty=yes`、`stale=no`，结果文件 `build/test-results/20261113T135634Z-full-j6.txt` |
| 5 | 旧那枚 | `mmdm_gui.exe --smoke-test` exit 0（末行 `released devices=1 targets=0 pipelines=0 static_geometry_uploads=0`）、`--self-test` exit 0、`--api-json` 照旧可读 |
| 5 | `./build/mmdm_gui_next.exe --smoke-test` | 20 行（18 个 objectName + 汇总行 + 退出那一行），末行 `released devices=1 targets=1 pipelines=1 static_geometry_uploads=0`，exit 0 |

旧那枚的冒烟行从 `devices=0` 变成 `devices=1`，原因写在 3.1。

## 三、与票面字面不同的地方

### 3.1 旧那枚在离屏上现在也建得起设备了

判定改成"拿不拿得到 QRhi"之后，旧那枚的会话在 offscreen 上问 `gpu` 那一格时得到的是"能"（它真建了一台 D3D11
设备），于是会话留在这个设备上、不再打印"退回 cpu"那句 `[WARN]`。这是这一票要的那条改动的直接后果，不是被忽略
的副作用：同一个判断两枚 exe 共用一处。顺带，旧那枚的 `render_frame --device gpu` 在离屏上现在也画得出 PNG
（`QT_QPA_PLATFORM=offscreen ./build/mmdm_gui.exe python --script build/old_gui_render_frame.py` →
`build/pictures/old-gui-gpu.png`，1232225 字节，退出时 `released devices=1 targets=1 pipelines=1`），改前它在这里是
"the platform plugin 'offscreen' reports no RHI-based rendering capability" 的具名拒绝。

### 3.2 `render_frame` 的画布：多了一格"前端手里那一对像素"

票面没有这一格，但它是"离屏上画得出 PNG"的前提：改前 `--call render_frame` 连 `cpu` 都画不出来
（`the pixels this run draws on are 0x0 … this view carries none`），因为视图那一格只有手势调用会写，而
`--call` 一次只跑一条调用。于是这一票把"这次调用站在哪一对像素上"做成一条缝：`set_the_canvas_in_hand` /
`the_canvas_in_hand(view)`（`operators_next/picture.h`）。读法是"视图带的那一对，视图没带时问前端"，
与 gpu 那一格同一个形状：渲染器表与这条调用都是函数表，问不到控件，所以由窗口把它们挂上来。
`gui_next` 里原有的 `the_site_in_hand` 现在就是它的一个读者（一份实现，两处调用）。

### 3.3 叠加层的事实不再走全局那一格

`RenderRequest` 多一格 `bone_overlay`（借来的指针，cpu 一个字段都不读），装配交出来的那一份直接挂在请求上；
`session::hand_the_bone_overlay_facts` 与 `gpu_frame` 的 provider 一起删掉。这是 ADR 第 9 行"共用叠加层"的落法：
一层事实一个来源，不再有一条"谁先放进来、谁后取走"的约定。

### 3.4 网格与坐标轴：两枚光栅器的像素规则差一格

同一份线段、同一份显示声明，两条直线的采样差一格（cpu 是 DDA 写像素，gpu 是三角形覆盖）：空场景下两张图有
47591 个像素不同，全在网格与坐标轴上。这不是这一票引入的，也不是设计差别，所以判据 2 的对比把网格与坐标轴关掉做；
关掉之后那两类归因（材质、叠加层）是干净的。

### 3.5 `Qt6::GuiPrivate` 还在，但它不再是因为"读平台能力"

那一条私有依赖留着，理由换了：`rhi/qrhi.h` 在这份 Qt 里位于私有 include 路径（去掉这条，`gpu_render` 的五份源连
头都找不到 —— 试过，`rhi/qrhi.h' file not found`）。平台能力那两行（`qguiapplication_p.h`、
`qpa/qplatformintegration.h`）已经从 `viewport_rhi.cpp` 里删掉：这一层现在一个平台能力都不问。

## 四、这一票没做的

- `mmdm_next.exe` 不在这一棵树里（10c1 在做），所以判据 1 的后半用界面层交空表的那一版（`mmdm.exe`）读同一个表；
  影子命令行那一枚接上之后，它的 `render_frame.device` 会是 `cpu` 一格，因为它不链
  `interface_layer_renderers.cpp`。
- 相位账（`session/phase_ledger.h`）那两格仍没有对应物：新视口与新渲染帧都不记时（10e 同样的选择）。
- `the_gpu_cannot_draw_now` 每次都真建一次设备来答（"答得出"的代价）；它不缓存，设备本身留在窗口那一格里复用。
