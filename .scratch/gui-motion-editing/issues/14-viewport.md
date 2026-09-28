# 14: 视口

**What to build:** 在窗口里看见模型，且看到的就是求值器算出来的几何。

**Blocked by:** 04, 05, 13

**Status:** done（分支 `impl/t14-viewport`；落地记录见下面的 Comments）

- [x] QRhiWidget 视口，默认 D3D11 后端；启动时**断言实际后端是 D3D11**，不是就报错
- [x] 几何来自求值器自己的蒙皮结果（CPU 算完上传），仓库里**只有一套蒙皮实现**
- [x] 轨道相机使用 04 的语义参数到矩阵的函数
- [x] 实例变换（05）在视口里生效；两个实例各自摆位
- [x] 反证：把后端强制成不可用时必须**失败**，不能静默退回软件光栅
- [x] 反证：把蒙皮结果的某个顶点改掉，视口数据源必须跟着变（证明它不是在用另一套几何）

## Comments

### 0. 一句话结构：视口是两半，**因为 offscreen 下拿不到 RHI**

`QRhiWidget` 的 RHI 不是它自己建的：顶层窗口的 RHI 由 `QBackingStoreRhiSupport::create()` 建
（`qrhiwidget.cpp` 的 `ensureRhi()` 走 `QWidgetPrivate::rhi()`），而它**要求平台插件有
`QPlatformIntegration::RhiBasedRendering` 能力** —— offscreen 插件没有（实测：构造 `QRhiWidget` 时
Qt 自己打 `QRhiWidget: QRhi is not supported on this platform.`，paintEvent 里
`qWarning("QRhiWidget: No QRhi")` 然后 `renderFailed()`，连 `initialize()` 都不进）。

所以视口拆成两半，各有一条**可验证的缝**：

| 半边 | 文件 | 缝 |
|---|---|---|
| 数据路径（相机矩阵 / 实例变换 / 蒙皮顶点缓冲） | `src/gui/viewport_scene.{h,cpp}` | `--viewport-dump <file.json>`（无头，不建窗口） |
| 渲染路径（QRhiWidget + D3D11 断言 + 管线） | `src/gui/viewport.{h,cpp}`、`src/gui/viewport_rhi.{h,cpp}` | 真窗口 `--viewport-render`；后端判定的无头版本 `--rhi-probe` |

两条路**打同一份数据**：`viewport_scene_fingerprint()` 对"上传的那批字节"（顶点 float32 紧接索引
u32）算 sha256，dump 报它、渲染路径在 `uploadStaticBuffer()` **之后**按**同一批 vector** 再算一次并
打 `uploaded_fingerprint=`。实测（miku，无动作，无头 vs 真窗口）：

```
headless dump fingerprint : d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
render   fingerprint      : d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
same data: True
```

### 1. 交付物

* `src/gui/viewport_scene.{h,cpp}`（新）：数据路径。装载 → 逐帧求值 → `SkeletonEvaluator::skin()`
  → 交错顶点（`float32 x6 = position.xyz normal.xyz`，24 字节）→ 指纹 → JSON。
  **一行蒙皮数学都没有**：实例变换只把 `core/instance_transform.cpp` 的 `instance_transform_basis()`
  摆进行主序 4x4（一个赋值循环），相机只调 `eval/camera.cpp` 的 `camera_view_projection()`。
* `src/gui/viewport.{h,cpp}`（新）：`QRhiWidget` 子类。`initialize()` 里跑后端断言，
  过了才建资源；`render()` 一个 `view*projection` + 每实例一套顶点/索引缓冲。
* `src/gui/viewport_rhi.{h,cpp}`（新）：后端判定的**唯一**一份（环境变量判定 + 运行期后端/设备判定
  + 无头探针）。删除 `RhiRequest` 的名字表或 `validate_rhi()` 任何一条判据 ⇒ 相关用例红。
* `src/gui/viewport_cli.{h,cpp}`（新）：`--viewport-dump` / `--viewport-render` / `--viewport-shot` /
  `--rhi-probe` / `--rhi` 与它们的数据参数（`--model/--motion/--camera/--frame/--start/
  --viewport-size/--instances/--viewport-print-vertices`）。
* `src/gui/shell.cpp`：占位控件换成 `Viewport`（**控件树与 objectName 一个字都没变**，票 13 的冒烟
  照旧；`mmdm_viewport_hint` 那个提示标签删了 —— 压在 RHI 纹理上只会挡画面）。
  `MainWindow::viewport()` 给渲染模式直接拿指针（本仓不开 AUTOMOC、控件类没有 `Q_OBJECT`，
  `findChild<Viewport*>` 过不了静态断言 —— 理由写在 shell.h 里）。
* `src/gui/main.cpp`：只加**入口**与 `--help` 那一段（数据路径不需要 QApplication；渲染/探针模式
  自己建）。平台默认值（`QT_QPA_PLATFORM` 为空 ⇒ offscreen，票 12 的决定）**一个字没改**。
* `src/gui/CMakeLists.txt`：链 `Qt6::GuiPrivate`（**只借 include 路径** —— RHI 的公开头住在
  `<Qt>/include/QtGui/6.11.2/QtGui/rhi/qrhi.h` 这一层；Qt 自己的 RHI 例子 rhiwindow 也这么链）。
  `.cpp` 由既有的 `file(GLOB CONFIGURE_DEPENDS)` 自动收，**没有**新增 `src/<dir>`、**没有**新增可执行目标
  （票 22 census 表不用动：`gui` 那一行本来就是 `("mmdm_gui.exe",)`）。
* `tests/test_14_viewport.py`（新，**25 个用例**）。
* `docs/build/qt-gui.md`：追加 §13（结构、命令、判据、反证、记账）。

### 2. 判定与"期望值"的来源（不猜，全在源码里）

* **后端**：`QRhiWidgetPrivate::init()` 在 Windows 上默认 `D3D11` 并把顶层窗口的 RHI 打开；
* **环境变量能带偏它**：`q_evaluateRhiConfig()` → `checkForceRhi()`（`qbackingstorerhisupport.cpp`）
  —— `QT_WIDGETS_RHI_BACKEND` 会盖掉 `setApi()`；`QSG_RHI_PREFER_SOFTWARE_RENDERER` 会加
  `QRhi::PreferSoftwareRenderer`；`QT_WIDGETS_RHI` / `QT_WIDGETS_HIGHDPI_DOWNSCALE` 强制 RHI 合成（回显，不致命）；
* **软件光栅必须自己拦**：Qt 在 D3D11 建不出来时会**静默**改软件设备
  （`qbackingstorerhisupport.cpp:88-93`）⇒ 光"后端名对"不够。软件设备在 `QRhiDriverInfo` 里是
  `deviceType == CpuDevice`（`qrhid3dhelpers.cpp` 由 `DXGI_ADAPTER_FLAG_SOFTWARE` 得出）；
* **HLSL 而不是 .qsb**：D3D11 后端**运行期**用 `D3DCompile` 编 HLSL（`qrhid3d11.cpp` 的
  `compileHlslShaderSource()`：key `{HlslShader, 50}` ⇒ `vs_5_0`/`ps_5_0`），
  顶点输入语义名固定 `TEXCOORD<location>`（同文件 :4878-4891），无 native map 时资源按 1:1
  （`mapBinding()`）；钉死的 Qt 只装了 qtbase，**没有 qsb/Qt6ShaderTools** ⇒ 直接把 HLSL 塞进
  `QShader::setShader(QShaderKey, QShaderCode)`（公开 API）；
* **矩阵约定**：本仓 `Mat4` 是**行主序内存布局 + 列向量**（`mat4_transform_point` 就是 `M*v`，平移在
  最后一列）⇒ cbuffer 里 `row_major float4x4`（内存布局对齐）+`mul(viewproj, float4(p,1))`，上传 `P*V`。
  **这一条我一开始写反了**（当成行向量约定 ⇒ 顶点全被裁掉 ⇒ 视口一片背景色），修法与证据：
  第一帧把上传的矩阵打出来对账（`p·(P*V)` 的 `w` 分量必须等于相机空间 z）。

### 3. 验收证据（原始输出）

**① 全量：`MMDM_QT_ROOT=<Qt> cmd //c "tools\test.bat"`**

```
Ran 811 tests in 288.453s

OK
[SKIP-CENSUS] 跳过 0 条（skip 不是失败；rc 仍只由失败/出错决定）
[SKIP-CENSUS]   0 条：本机所有用例都真的跑了
[OK] 811 个用例全部通过
[OK] tests
```

786（基线）+ 25（本票）= 811；skip 0 条不变。

**② 真窗口下的 D3D11 断言（`QT_QPA_PLATFORM=windows`）**

```
> build\mmdm_gui.exe --viewport-render --model <repo>\.dsh\tda\miku.pmx \
      --viewport-shot build\tmp\vp-miku-win.png --viewport-dump build\tmp\vp-miku-render.json
[OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) 130T GPU (16GB)"
     vendor=0x8086 device=0x7d51 type=unknown env.QT_WIDGETS_RHI_BACKEND=<unset> env.QT_WIDGETS_RHI=<unset>
     env.QSG_RHI_PREFER_SOFTWARE_RENDERER=<unset> env.QT_D3D_ADAPTER_INDEX=<unset>
     env.QSG_RHI_BACKEND=<unset> env.QT_RHI_BACKEND=<unset> instances=2 vertices=50328 triangles=66822
     scene_fingerprint=d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
[OK] gui viewport shot: path=...\build\tmp\vp-miku-win.png size=1640x1302 bytes=484014
     sha256=09fd0bbec84d12bbd4a3ce5efadec7c78a69c0aa0a858afb2f04c37f8ff3bca9 colors=434 nonblank=true
     platform=windows
[OK] gui viewport render: platform=windows size=1280x800 backend=d3d11 frames=4 submitted=1
     uploaded_fingerprint=d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
     viewport_pixels=820x651 aspect=1.259601
rc=0
```

同一条渲染路径在 offscreen 下**必须失败**（无头可验，也是自动化用例里那条）：

```
> set QT_QPA_PLATFORM=offscreen && build\mmdm_gui.exe --viewport-render --model assets\fixtures\chain-hang.pmx
QRhiWidget: No QRhi
[FAIL] gui viewport render: initialize() 到超时都没被调用 —— 平台 offscreen 的顶层窗口根本没有 RHI
       （offscreen 平台插件没有 RhiBasedRendering 能力就是这种：QRhiWidget 在 ensureRhi() 拿不到
       rhi() 时直接失败返回，我们的钩子一次都没进）。请求后端 d3d11（来源 默认（票面要求：D3D11））。
[FAIL] gui viewport render: 后端断言没过 ⇒ 视口**一个像素都没画**（rc=1；请求 d3d11，来源 默认…）
rc=1
```

**③ 反证"后端不可用 ⇒ 必须失败"（先红 → 还原 → 绿）**

```
> build\mmdm_gui.exe --rhi-probe --rhi metal          rem 红
This platform has no Metal support
[FAIL] viewport: 请求后端 'metal'，QRhi::create() 返回 nullptr（本机/本构建建不出这个后端）。
       拒绝：不许悄悄改用别的后端。
[FAIL] gui rhi probe: 请求的后端 'metal' 没有通过判定（见上面逐条点名）
rc=1

> build\mmdm_gui.exe --rhi-probe                      rem 绿
[OK] gui rhi probe: requested=d3d11 rhi=created backend=D3D11
     adapter="Intel(R) Arc(TM) 130T GPU (16GB)" vendor=0x8086 device=0x7d51 type=unknown <env.*>
rc=0
```

**④ 反证"不许静默退回软件光栅"（真的 WARP）**

```
> set QSG_RHI_PREFER_SOFTWARE_RENDERER=1 && build\mmdm_gui.exe --rhi-probe
[FAIL] viewport: 环境变量 QSG_RHI_PREFER_SOFTWARE_RENDERER='1' 请求**软件光栅**
       （QRhi::PreferSoftwareRenderer ⇒ D3D11 的 WARP 设备）。视口要求真 GPU 设备（票面：不许静默退回
       软件光栅）。拒绝执行。
[FAIL] viewport: 后端名字对（'d3d11'），但**设备是软件光栅**：adapter="Microsoft Basic Render Driver"
       vendor=0x5140 device=0x140 type=cpu-software。拒绝（票面：不许静默退回软件光栅；WARP/Basic
       Render Driver 是 CPU 设备）。想要真 GPU：别设 QSG_RHI_PREFER_SOFTWARE_RENDERER，
       也别让 D3D11 创建失败。
[FAIL] gui rhi probe: 请求的后端 'd3d11' 没有通过判定（见上面逐条点名）
rc=1
```

（两条判定各自点名一次 ⇒ 就算把环境变量那条拿掉，**设备**那条仍然会拦住 WARP。）

**⑤ 反证"改一个蒙皮顶点 ⇒ 视口数据源跟着变"**

会失败的路（源码级，改完**重建**）：

| 反证 | 动作 | 红（实测） | 还原后 |
|---|---|---|---|
| A 视口在用另一套几何 | `viewport_scene.cpp` 里把 `vertex_positions = positions`（蒙皮结果）换成资产静置顶点 `instance.vertices[v].origin` | `AssertionError: 0.05123992300000002 != 0.0 : 视口的顶点与 dump_bones --vertices **不是**同一份蒙皮结果（最大偏差 0.0512399）：视口在用另一套几何？` | 25/25 OK |
| B 相机不是 04 的那一份 | 把 `camera_view_projection(...)` 换成自己写的单位阵 | `AssertionError: Lists differ: [1,0,0,0,...] != [1,0,0,0, 0,0.995004177,...]` | 25/25 OK |

显式注入（命令行，防"另一套几何"埋雷）：

```
> set MMDM_VIEWPORT_CORRUPT_VERTEX=0:3:100,0,0 && build\mmdm_gui.exe --viewport-dump … --viewport-print-vertices 0
[WARN] viewport: $MMDM_VIEWPORT_CORRUPT_VERTEX='0:3:100,0,0' 已注入：实例 0 的第 3 个蒙皮顶点
       += (100.000000, 0.000000, 0.000000)。这是**测试注入**（票 14 的反证②），不是正常路径。
```

自动化用例断言：只有第 3 个顶点的 x 变了（float32 精确 +100）、其余顶点与其它实例逐位不变、
`vertex_bytes_sha256` 与整体 `fingerprint` 都变了。注入语法写错/越界 ⇒ 点名报错（三条用例）。

**⑥ 无头数据路径 + 它与真渲染是同一份数据的证法**

```
> build\mmdm_gui.exe --viewport-dump build\tmp\vp-miku-headless.json --model <miku> --viewport-print-vertices 4
[INFO] viewport: instance 0 transform translation=(0, 0, 0) rotation=(0, 0, 0, 1)
[INFO] viewport: instance 1 transform translation=(12, 0, 0) rotation=(0, 0, 0, 1)
[INFO] viewport: camera source=vmd-key-defaults frame=0 look_at=[0,10,0] angle=[0,0,0] distance=-45
       fov=30 perspective=true eye=[0,10,-45] aspect=1.60000002
[INFO] viewport: vertex format=interleaved float32 x6: position.xyz normal.xyz stride=24 bytes,
       vertices 50328 + indices 200466 (1207872 + 801864 bytes),
       fingerprint=d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
[OK] gui viewport dump: path=… frame=0 camera_source=vmd-key-defaults instances=2 vertices=50328
     triangles=66822 fingerprint=d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
instances differ: True
vertex_counts: [25164, 25164]
first vertices inst0/inst1: [0.498470038, 19.1391106, -0.634959996, …]
                            [12.4984703, 19.1391106, -0.634959996, …]
headless fingerprint : d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
render   fingerprint : d84bf786eca3d08c222bf52c63aa0196f0631d07a94b4328ac66d0fa3329e622
same data: True
```

"同一份数据"的**结构性**证法（不是口号）：

1. 两个模式都调 `build_viewport_scene()`（只有这一份装配代码）；
2. 渲染路径 `uploadStaticBuffer()` 直接吃 `ViewportInstanceData::vertices / ::indices` 这**两个
   vector 的数据指针**（没有第二份拷贝）；
3. 两边的指纹都来自 `viewport_scene_fingerprint()`（同一个函数），渲染路径那次是在**上传之后**
   按同一批 vector 再算的 ⇒ 上游改一个字节，两边的指纹会同时变（反证 A 与注入②动的就是这个上游）；
4. 无头那半还能被**独立**验：dump 出来的顶点用 Python 重算 sha256 与实现报的
   `vertex_bytes_sha256` **逐位相同**（`%.9g` 文本是 float32 的精确往返），而且与既有 CLI 出口
   `dump_bones --vertices` **逐顶点相同**（最大偏差 0）；相机矩阵与既有 CLI 出口
   `camera_dump --aspect` 在同帧同 aspect 上**逐位相同**。


**⑦ 两张截图（★给眼睛用的，都不是验收）**

* `tools\gui_screenshot.bat`（offscreen，票 28 的接口）：`build\screenshots\mmdm_gui.png`
  尺寸 1280x800 bytes=27209 sha256=`8c095818463822cdff0bde7e42a1f7ec38d86269cca74d50beaa26b0f06a7cd4`
  colors=279 nonblank=true（视口区是空的：offscreen 没有 RHI —— 这是老实话，不是没画）；
* **真窗口里 D3D11 真的画出来的那张**（`--viewport-shot` = `grabFramebuffer()`；窗口 `grab()`
  在 windows 平台拿不到 RHI 纹理的内容，所以这是唯一能"看见"GPU 结果的路）：
  `build\tmp\vp-miku-win.png` 尺寸 **1640x1302**（窗口 1280x800、视口控件 820x651 @ DPR 2）
  bytes=484014 sha256=`09fd0bbec84d12bbd4a3ce5efadec7c78a69c0aa0a858afb2f04c37f8ff3bca9`
  colors=434 nonblank=true；画面里是**两个 TDA ミク**（同一 PMX 两次装载、实例 1 沿 x +12），
  各自摆位、Lambert 实色着色；
* 顺手也跑了一次真窗口的**窗口**截图（同一份 grab 代码，`QT_QPA_PLATFORM=windows`）：
  `build\screenshots\mmdm_gui_windows.png` 1000x600 bytes=26699
  sha256=`8e3c664528635e778155e868f0851ed61c2d2545eb6cb3786e1afe32475bd9f6` colors=232；
  它只证明"票 28 的接口在 windows 平台同样成立"，**不是**本票的渲染证据（`--screenshot` 不装载模型）；
* 产物全在 `build\`（已 gitignore）：`git status --short` 里**没有** PNG。

### 4. 没做成 / 没证到（照实说）

1. **"真窗口的 D3D11 断言"没有进自动化用例**。它需要桌面会话（`QT_QPA_PLATFORM=windows`），
   在 CI / 无桌面环境里必然是红的，而本仓的红必须永远意味着"出了问题"。所以：
   * 能无头跑的那一半（后端判定 + 三种"必须红"）**进了** `tests/test_14_viewport.py`；
   * 真窗口那一半是**手工验收**，原始输出照抄在 §3②。
   代价说清楚：如果有人把 `Viewport::initialize()` 里的断言删掉，**自动化用例抓不到**
   （`--rhi-probe` 与控件共用 `validate_rhi()`，所以"判据本身"仍有反证，
   但"控件真的叫了它"只有手工证据）。
2. **没有任何像素级判据**（与票 28 同一条纪律）：截图只给眼睛，视口"看起来对不对"由人看图。
3. **"两个实例各自摆位"在真窗口里的证据是一张图**（§⑦），不是断言；无头那半有断言
   （实例矩阵能解释顶点 + 两个实例的顶点逐位不同 + 只有被点名的顶点会变）。
4. 视口**不含物理、不含材质/贴图**（范围外，见 docs/build/qt-gui.md §13.7 的记账）。
   `--profile` 没接（接了就要处理 substeps / 校验重复逻辑，留给后续票）。
5. `--rhi vulkan` 在本机**建不出来**（这台的 Qt 没有 `<vulkan/vulkan.h>`，探针拒绝为它构造
   `InitParams`）⇒ 点名失败。**不是缺陷**，是"请求的后端不可用必须失败"的又一个实例。

### 5. 需要裁决的问题（两条——裁决与落地见 §6）

1. **不需要新的 eval 入口**（票面要求的提前确认；tech lead 裁决 ① = **批准**，并要求把它写成更强的形态）：
   视口的顶点 / 相机 / 实例变换全部复用既有入口 —— `SkeletonEvaluator::evaluate/skin`、
   `sample_camera`、`camera_view_projection`、`instance_transform_basis/parse`；
   `src/eval/**` **一个字都没改**。
   更强的形态 = **显式验收：边界内复用穷尽**：视口需要的四类东西（蒙皮顶点、相机语义参数→矩阵、
   实例变换→矩阵、模型/动作装载）**每一类都指向已存在的出口**，`src/gui/` 里没有第二份实现；
   判据是两张清单对得上 —— 调用点（`grep` 得到的只有既有出口）+ 与独立生产者逐位对账的用例
   （`dump_bones --vertices` 顶点最大偏差 0 / `camera_dump --aspect` 矩阵逐位相同）。
   这比"我没改"强：它证明的是**能力已经在边界内**，而不是"我忍住了没写"。
2. **两条实现层的决定**（都写在注释与 docs §13.7，但值得你点头或否掉）：
   a. `src/gui/CMakeLists.txt` 链 `Qt6::GuiPrivate` —— RHI 的**公开**头住在模块的私有 include
      布局里（`<Qt>/include/QtGui/6.11.2/QtGui/rhi/qrhi.h`），不链它就没有 `<rhi/qrhi.h>`。
      只借 include 路径，一行私有 API 都没用；运行期依赖没变（Qt6Core/Gui/Widgets 三个 DLL）。
   b. **着色器是运行时 HLSL**，不是 `.qsb`：钉死的 Qt 只有 qtbase（没有 qsb / Qt6ShaderTools），
      而 D3D11 后端本来就用 `D3DCompile` 在运行期编 HLSL —— 它是公开 API + 上游支持的路径，
      但它把两条上游约定（顶点语义名 `TEXCOORD<location>`、无 native map 时 binding 0 → `register(b0)`）
      写死在我们这边：换 Qt 大版本时要重新对一次 `qrhid3d11.cpp`。


### 6. tech lead 裁决（已落地）

tech lead 独立复跑了关键主张（**不用我的日志**）：`--rhi-probe` rc=0 / `backend=D3D11` / 适配器名；
`--rhi metal` rc=1 点名；`QSG_RHI_PREFER_SOFTWARE_RENDERER=1` rc=1（两条判定各自点名）；
`tests/run_all.py --pattern test_14_viewport.py` ⇒ Ran 25 / OK / `[SKIP-CENSUS] 0 条`；并看了真窗口那张画面
（两个 TDA ミク、Lambert 实色、实例 1 沿 x +12）—— 结论："视口是活的；这是这个项目第一次把求值器算出来的
几何画到窗口里"。

| # | 裁决 | 落地 |
|---|---|---|
| ① 不需要新 eval 入口 | **批准**；要求写成"显式验收：边界内复用穷尽"（比"我没改"强） | §5.1 已改写；`src/eval/**` 未动 |
| ② `Qt6::GuiPrivate` | **批准**；注释写清"公开 API / 私有 include 布局 / **不含私有符号依赖**"，并记成**有意识的披露** | `src/gui/CMakeLists.txt` 注释 + docs §13.7 |
| ③ 运行期 HLSL | **批准**；两条上游约定**连出处**（函数名 + 行号）写进**代码注释**，当作换 Qt 大版本时的核对清单 | `src/gui/viewport.h` ③ + `src/gui/viewport.cpp` 着色器注释 + docs §13.7 |
| ④ 真窗口断言不进自动化 | **明确要求保持手工**；写清"哪一部分只有手工证据 + 后果"；**不许**补"grep 源码里有没有调用"那种文本守卫（不跑行为、改名就骗过） | docs §13.7 最后一条（票面 §4.1 表述保持原样） |
| ⑤ `Mat4` 行主序 + 列向量 | **点头**，保持记录（"静默错图"类坑：症状只有背景色、没有任何报错） | `src/gui/viewport.cpp` 注释 + docs §13.7 |
| ⑥ 人体工学：`sys.path` | 要求补（**不是缺陷**：规范入口本来就绿） | 提交 `3105a36`：`tests/test_14_viewport.py` 自己补 `sys.path`（照抄 test_02/test_29 的写法）。**红→绿**：旧版在 `python -m unittest tests.test_14_viewport` 下 `ModuleNotFoundError: No module named `"test_13_gui_shell"`（Ran 1 / FAILED errors=1）；新版三种入口各 25/OK |

收下不补的四条：无像素级判据（同票 28 纪律）、视口不含物理/材质/贴图（照实打 `physics_not_advanced`）、
`--rhi vulkan` 本机无 `<vulkan/vulkan.h>` ⇒ 同样走"点名失败"、offscreen 那张的视口区是空的（照实说）。
