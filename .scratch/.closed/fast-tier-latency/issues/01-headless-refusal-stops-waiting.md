# 01: 无头判否不再等满等待预算

**What to build:** 在"顶层窗口永远拿不到 RHI"的无头环境里，`viewport_render` 与 `gizmo_window` 立刻按已有的那句措辞判否（rc=1），而不是先等满 15s / 20s。两个等待预算常量与"有窗口"路径的等待原样不动。

**Blocked by:** None（可立即开始）

**Status:** done（分支 `ftl01-headless-refusal`，已合入；前置判断是 `rhi_can_arrive()` —— 读 Qt 平台集成自报的 `RhiBasedRendering`，不是平台名开关）

- [x] 无头跑这两条入口（各自带声明的全部参数）的单次耗时从 ~15.6s / ~20.6s 降到远小于等待预算；实测值与负载前提写进票面
- [x] 判否的措辞逐字保留（`initialize() was never called before the timeout - the top-level window of platform offscreen has no RHI at all`）、rc=1、不留产物 —— 已经在断言这三样的三个模块（`test_14_viewport` / `test_18_keyframing_loop` / `test_87_gui_entries`）不改一行就绿
- [x] 提前的依据是"RHI 永远不会来"这件**事实**，不是"平台名等于 offscreen"这个开关；两条等待循环的预算常量原样
- [x] **控制**：把新增的前置判断去掉 ⇒ 那两条入口的耗时回弹到 15.6s / 20.6s 量级（证明这条判据看得见差别，而不是恒绿）
- [x] 票面记清楚每轮快档的账：3 次 `viewport_render` + 3 次 `gizmo_window` = 108.6s（`test_87` 一个人 4 笔、`test_14_viewport` 与 `test_18_keyframing_loop` 各 1 笔）

## 为什么

判否的那句话说的就是"offscreen 平台的顶层窗口根本没有 RHI"——程序**知道**它等不到，却还要把预算等满。实测：这两条等待循环在 15.5s 里转了 968 圈、20.6s 里转了 1287 圈（约 62 圈/秒 ≈ 每圈一次 `msleep(5)` 加一次注定失败的绘制尝试）。

钱付在三个模块里，其中 `test_87` 一个人付 72.4s —— 而它正是整跑唯一的尾巴。这一票单独就让快档从 282s 掉到约 207s。

## 边界

- **不动**两个常量（`kRenderWaitMillis` / `kWindowWaitMillis`）：有窗口的场合那笔余量是给慢机器留的，属产品行为。
- **不动** `window_probe` 那条同类等待：它本来就在 `if (!headless)` 之下，无头下不付（实测 0.6s）。
- 判否措辞是别处的判据正在断言的东西，逐字保留是本票的硬条件，不是"尽量"。

## Comments

本票正文中文。下面每一段读数都是本机实测的**原始输出**摘录；产物（脚本与结果文件）留在工作树的
`build/_t01/` 下（未提交）：`time_entries.py`（计时）、`probe_fact.py`（探针）、`real_window_arm.py`（真窗口那一臂）。

### 0. 改了什么（4 个文件，全在「我拥有的文件」清单里）

- `src/gui/viewport_rhi.h` / `viewport_rhi.cpp`：新增 `bool rhi_can_arrive()`。它读 Qt 平台集成**自报的能力**
  `QPlatformIntegration::RhiBasedRendering`（经 `QGuiApplicationPrivate::platformIntegration()` 取；头是
  `<QtGui/private/qguiapplication_p.h>` + `<QtGui/qpa/qplatformintegration.h>`，两者都由
  `src/gui/CMakeLists.txt` 里那一条**已经链接好的** `Qt6::GuiPrivate` 带进来，没有新增依赖）。
- `src/gui/viewport_cli.cpp`：那条 15s 的等待循环被 `if (rhi_can_arrive())` 包住。
- `src/gui/gizmo_cli.cpp`：那条 20s 的 `wait_for_frames` 调用前加同一个前置判断。

**硬条件逐条核对**

- `kRenderWaitMillis = 15000`（`viewport_cli.cpp:37`）与 `kWindowWaitMillis = 20000`（`gizmo_cli.cpp:278`）
  **一个字没动**（这两个常量不在 `git diff` 的改动行里）。
- `src/gui/main.cpp` 的 `window_probe` 那条同类等待（在 `if (!headless)` 之下）**一个字没动**。
- 判否措辞 / rc=1 / 不留产物全部由两处**原有的**那一段判否负责 —— 那一段没被碰过一行：
  `report.attempted == false && report.failure.empty()` ⇒ 走的就是
  `initialize() was never called before the timeout - the top-level window of platform … has no RHI at all …`
  那一支。改前 / 改后逐字对照见 §4 与 §5（同一句话、同一个 rc、同为 0 个产物）。
- `tests/**` **一行没改**：`git diff --name-only -- tests/` 输出为空（§7）。

### 1. 先定事实：「RHI 永远不会来」这一格读的是什么

票面禁止把 `platformName() == "offscreen"` 当开关。选中的是**候选 1**：Qt 的平台集成自报它没有
`QPlatformIntegration::RhiBasedRendering` 能力。它解释「loop 转了 968/1287 圈、`initialize()` 一次没跑」
的机制是：**`QRhiWidget::ensureRhi()` 在能力那一关就退回来**（`rhi()` 是空的），
`Viewport::initialize()` 作为 RHI 钩子根本没有被调用过 —— 不是「慢」，是**永远不会**。

探针是临时件（只有 `MMDM_PROBE_RHI_FACT=1` 时才印；量完就从源码里删掉，**没有提交**）。它在
「QApplication 建好之后、MainWindow 建之前」与「`window.show()` 之后」各印一次那一格，连上
`QRhiWidget::renderFailed()` 数它有没有响，再数那条等待循环真转了几圈。**探针跑在没有前置判断的
（改前的）代码上**，所以它量的是「没有这一格时到底发生了什么」。

### 2. 探针原始输出（`build/_t01/probe-raw.txt` 全文）

```
load premise: 14 logical CPUs, no other build/test process on this machine
MMDM_PROBE_RHI_FACT=1 on both entries; QT_QPA_PLATFORM is the only thing that changes

#### QT_QPA_PLATFORM=offscreen  viewport_render (test_14's verbatim command)  elapsed=15.58s  rc=1  'QRhiWidget: No QRhi' lines=977
    [PROBE] platform=offscreen integration=present RhiBasedRendering=0 [after QApplication, before MainWindow]
    QRhiWidget: QRhi is not supported on this platform.
    [PROBE] platform=offscreen integration=present RhiBasedRendering=0 [after window.show()]
    [PROBE] loop_rounds=975 waited_ms=15014 report.attempted=0 report.frames=0 report.uploads=0 renderFailed_signal=1
    [FAIL] gui viewport render: initialize() was never called before the timeout - the top-level window of platform offscreen has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like: QRhiWidget fails and returns as soon as ensureRhi() gets no rhi(), and our hook never ran once). requested backend d3d11 (source default (D3D11)). env.QT_WIDGETS_RHI_BACKEND=<unset> env.QT_WIDGETS_RHI=<unset> env.QSG_RHI_PREFER_SOFTWARE_RENDERER=<unset> env.QT_D3D_ADAPTER_INDEX=<unset> env.QSG_RHI_BACKEND=<unset> env.QT_RHI_BACKEND=<unset>
    [FAIL] gui viewport render: the backend assertion did not hold => the viewport drew NOT ONE PIXEL (rc=1; requested d3d11, source default (D3D11))
    product left behind: []

#### QT_QPA_PLATFORM=offscreen  gizmo_window (test_18's verbatim command)  elapsed=20.89s  rc=1  'QRhiWidget: No QRhi' lines=1285
    QRhiWidget: QRhi is not supported on this platform.
    [PROBE] platform=offscreen integration=present RhiBasedRendering=0 [gizmo window, after window.show()]
    [PROBE] loop_rounds~=4000 waited_ms=20002 report.attempted=0 report.frames=0 uploads=0 renderFailed_signal=1 drew=0
    [FAIL] gizmo window: initialize() was never called before the timeout - the top-level window of platform offscreen has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like). requested backend d3d11 (source default (D3D11)). env.QT_WIDGETS_RHI_BACKEND=<unset> env.QT_WIDGETS_RHI=<unset> env.QSG_RHI_PREFER_SOFTWARE_RENDERER=<unset> env.QT_D3D_ADAPTER_INDEX=<unset> env.QSG_RHI_BACKEND=<unset> env.QT_RHI_BACKEND=<unset>
    [FAIL] gizmo window: the backend assertion did not hold => the viewport drew NOT ONE PIXEL and there was no upload at all (rc=1; requested d3d11, source default (D3D11))
    product left behind: []

#### QT_QPA_PLATFORM=minimal  viewport_render (test_14's verbatim command)  elapsed=15.57s  rc=1  'QRhiWidget: No QRhi' lines=965
    [PROBE] platform=minimal integration=present RhiBasedRendering=0 [after QApplication, before MainWindow]
    QRhiWidget: QRhi is not supported on this platform.
    [PROBE] platform=minimal integration=present RhiBasedRendering=0 [after window.show()]
    [PROBE] loop_rounds=962 waited_ms=15003 report.attempted=0 report.frames=0 report.uploads=0 renderFailed_signal=1
    [FAIL] gui viewport render: initialize() was never called before the timeout - the top-level window of platform minimal has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like: QRhiWidget fails and returns as soon as ensureRhi() gets no rhi(), and our hook never ran once). requested backend d3d11 (source default (D3D11)). env.QT_WIDGETS_RHI_BACKEND=<unset> env.QT_WIDGETS_RHI=<unset> env.QSG_RHI_PREFER_SOFTWARE_RENDERER=<unset> env.QT_D3D_ADAPTER_INDEX=<unset> env.QSG_RHI_BACKEND=<unset> env.QT_RHI_BACKEND=<unset>
    [FAIL] gui viewport render: the backend assertion did not hold => the viewport drew NOT ONE PIXEL (rc=1; requested d3d11, source default (D3D11))
    product left behind: []

#### QT_QPA_PLATFORM=minimal  gizmo_window (test_18's verbatim command)  elapsed=20.85s  rc=1  'QRhiWidget: No QRhi' lines=1288
    QRhiWidget: QRhi is not supported on this platform.
    [PROBE] platform=minimal integration=present RhiBasedRendering=0 [gizmo window, after window.show()]
    [PROBE] loop_rounds~=4000 waited_ms=20002 report.attempted=0 report.frames=0 uploads=0 renderFailed_signal=1 drew=0
    [FAIL] gizmo window: initialize() was never called before the timeout - the top-level window of platform minimal has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like). requested backend d3d11 (source default (D3D11)). env.QT_WIDGETS_RHI_BACKEND=<unset> env.QT_WIDGETS_RHI=<unset> env.QSG_RHI_PREFER_SOFTWARE_RENDERER=<unset> env.QT_D3D_ADAPTER_INDEX=<unset> env.QSG_RHI_BACKEND=<unset> env.QT_RHI_BACKEND=<unset>
    [FAIL] gizmo window: the backend assertion did not hold => the viewport drew NOT ONE PIXEL and there was no upload at all (rc=1; requested d3d11, source default (D3D11))
    product left behind: []

#### QT_QPA_PLATFORM=windows  viewport_render (test_14's verbatim command)  elapsed=1.28s  rc=0  'QRhiWidget: No QRhi' lines=0
    [OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) Graphics" vendor=0x8086 device=0x7d51 type=unknown env.QT_WIDGETS_RHI_BACKEND=<unset> env.QT_WIDGETS_RHI=<unset> env.QSG_RHI_PREFER_SOFTWARE_RENDERER=<unset> env.QT_D3D_ADAPTER_INDEX=<unset> env.QSG_RHI_BACKEND=<unset> env.QT_RHI_BACKEND=<unset> instances=2 vertices=48 triangles=48 scene_fingerprint=29d5a20f62d3e81cb39ebc3631132ee12f25a757bb2b80bc120c8c14d026e060
    [OK] gui viewport shot: path=D:\Koracan\source\cpp\mikumikudream\.dsh\wt\wt-ftl01\build\_t01\probe-vr.png size=1392x1286 bytes=10039 sha256=95ce3ad463fda26c8e4e336e2ce4cd09a198cc885a4003dafafb43a09c107dc8 colors=1 nonblank=false platform=windows
    [OK] gui viewport render: platform=windows size=1280x800 backend=d3d11 frames=4 submitted=1 uploaded_fingerprint=29d5a20f62d3e81cb39ebc3631132ee12f25a757bb2b80bc120c8c14d026e060 viewport_pixels=696x643 aspect=1.082426
    [PROBE] platform=windows integration=present RhiBasedRendering=1 [after QApplication, before MainWindow]
    [PROBE] platform=windows integration=present RhiBasedRendering=1 [after window.show()]
    [PROBE] loop_rounds=1 waited_ms=66 report.attempted=1 report.frames=3 report.uploads=1 renderFailed_signal=0
    product left behind: ['D:/Koracan/source/cpp/mikumikudream/.dsh/wt/wt-ftl01\\build\\_t01\\probe-vr.png']

#### QT_QPA_PLATFORM=windows  gizmo_window (test_18's verbatim command)  elapsed=2.05s  rc=1  'QRhiWidget: No QRhi' lines=0
    [OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) Graphics" vendor=0x8086 device=0x7d51 type=unknown env.QT_WIDGETS_RHI_BACKEND=<unset> env.QT_WIDGETS_RHI=<unset> env.QSG_RHI_PREFER_SOFTWARE_RENDERER=<unset> env.QT_D3D_ADAPTER_INDEX=<unset> env.QSG_RHI_BACKEND=<unset> env.QT_RHI_BACKEND=<unset> instances=1 vertices=25164 triangles=33411 scene_fingerprint=e77fdb1bafbd63242347bd92edd9e9bd6487219a431dfd77ceafc26086d95924
    [OK] gizmo window | op 0 select_bone: bone #2 'センター'
    [FAIL] gizmo window | op 0 grab: [FAIL] gizmo: rotate_view only accepts constraint=view (it rotates the line of sight); constraint=axis is undefined here. handle_hit[mode=rotate hit=1 handle=rotate_view distance=5.28392029 pixels/tolerance 8]
    [OK] gui viewport shot: path=D:\Koracan\source\cpp\mikumikudream\.dsh\wt\wt-ftl01\build\_t01\probe-gw.png size=2560x1600 bytes=19835 sha256=93c4e23a58dbed3ac24df8d10e7b8addab1c04c85c643c925336f6d996c96d2e colors=1 nonblank=false platform=windows
    [OK] gui gizmo window: platform=windows viewport=1280x800 uploaded 2 times (fingerprint e77fdb1bafbd63242347bd92edd9e9bd6487219a431dfd77ceafc26086d95924 -> e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855; changed=true) ops=2 delivery failures=0 frames=4 submitted=4
    [PROBE] platform=windows integration=present RhiBasedRendering=1 [gizmo window, after window.show()]
    [PROBE] loop_rounds~=0 waited_ms=0 report.attempted=1 report.frames=3 uploads=1 renderFailed_signal=0 drew=1
    [FAIL] gizmo window: one of the ones named above did not hold (rc=1)
    product left behind: ['D:/Koracan/source/cpp/mikumikudream/.dsh/wt/wt-ftl01\\build\\_t01\\probe-gw.png']
```

从这段原始输出里读出来的三件事：

1. **它解释得通那 968/1287 圈。** offscreen 下 `loop_rounds=975`（`waited_ms=15014`）、
   `QRhiWidget: No QRhi` 印了 **977** 行；gizmo_window 那条印了 **1285** 行 —— 与票面记的 968/1287 同量级。
   同一段时间里 `report.attempted=0 report.frames=0 report.uploads=0`：**每一圈都在打一次注定失败的
   `update()`，而 `initialize()` 一次都没跑过**。这一格为 0 就是原因。
2. **它不是平台名那个开关。** `minimal`（另一个平台名）也报 0、也同样等满 15.57s / 20.85s；
   `windows`（又另一个名字）报 1、**等待只跑了 1 圈 66ms 就 break**，并且真的画出来了
   （`backend=D3D11 adapter="Intel(R) Arc(TM) Graphics"`，`rc=0`）。所以它既不等于「名叫 offscreen」，
   也不等于「名叫 windows」。
3. **本机有可用的桌面会话**，所以「不触发」的那一格是真起了一个窗口量出来的，不是盲区（§8 只登记剩下的）。

### 3. 为什么不是候选 2（`QRhiWidget::renderFailed()`）

在 offscreen / minimal 下它**也**确实响了（上面 `renderFailed_signal=1`），在 windows 下不响（`=0`）——
它是一条同样成立的判据。没选它的理由是它表达的是另一件事、而且晚一步：它是 **`show()` 之后的观测**
（Qt 先试过一次才说「这次起不来」），而 `RhiBasedRendering` 是**进入循环之前**就能问的**前提事实**；
并且「这一帧没画出来」与「这台机器上的 RHI 永远不会来」不是同一句话（设备创建失败也会画不出来，
那时候 `rhi_can_arrive()` 是 1，我们照等、照旧由 `validate_rhi()` 去点名真正的病因）。
本票只要「立刻判否」，能力那一关正好是最早、最贴题的那一格。

### 4. 控制臂：把新增的前置判断去掉 ⇒ 耗时回弹

做法（临时、**没有提交**）：把 `rhi_can_arrive()` 的函数体临时换成 `return true;`，`mise run build`
重编，跑同一批命令行，再把函数换回来重编。原始输出（`build/_t01/timing-control-offscreen.txt`）：

```
### A:declared-set control viewport_render  platform=offscreen  elapsed=15.81s  rc=1
### A:declared-set control gizmo_window      platform=offscreen  elapsed=20.67s  rc=1
### B:test_14-cmd control viewport_render    platform=offscreen  elapsed=15.43s  rc=1
### B:test_18-cmd control gizmo_window        platform=offscreen  elapsed=21.02s  rc=1
    （四条的 products_requested 里留下的产物都是 []，rc 都是 1，判否那句一字不差）
```

对照 §5 的改后读数（0.53s / 0.53s / 0.52s / 1.05s）：**同一条判据看得见 15 倍 / 39 倍的差别**，
而 rc、措辞、产物三样在两个臂里**逐字相同** ⇒ 这一次提前来自那一条前置判断，不是把余量改小了。

### 5. 无头单次耗时：改前 / 改后（负载前提 + 原始输出）

**负载前提**：本机 14 个逻辑核（`python -c "import multiprocessing;print(multiprocessing.cpu_count())"` → 14）；
跑之前用 `Get-Process | Where-Object {$_.ProcessName -match 'python|ninja|cmake|cl|link|mmdm'}` 看过，
**没有别的构建 / 测试进程**（只有本 worktree 自己）；三次跑都在同一台机器、同一份 `build/mmdm_gui.exe`、
串行执行，没有并发。runner 那一侧写进结果文件头的那句负载前提是 `$MMDM_TEST_LOAD`，本次手工跑的两条
入口用的是 `build/_t01/time_entries.py`，它按同一份 exe / 同一份 Qt / 同一个 `QT_QPA_PLATFORM=offscreen`
起进程（env 与 `tests/test_59_window_wiring.py:run_raw` 逐字同形）。

两组命令行，都带**各自声明的全部参数**：

- **A 组** = `test_87_gui_entries.run_entry_with_declared()` 按声明表拼出来的逐字形式
  （`--output/--shot/--camera/--frame/--instances/--print-vertices/--backend/--model/--motion/--start/--viewport-size`
  与 `--op select:1/--frame/--radius/--shot/--shot-before/--model/--motion/--start/--profile/--substeps/--end/--ik-graph/--viewport-size`）。
- **B 组** = 既有模块里那两条命令的**逐字形式**：`tests/test_14_viewport.py:425` 与 `tests/test_18_keyframing_loop.py:454`。

原始输出（改前 `build/_t01/timing-baseline-offscreen.txt` / 改后 `build/_t01/timing-after-offscreen.txt`，取计时行与判否行）：

| 命令 | 改前 | 控制臂 | 改后 |
|---|---:|---:|---:|
| A `viewport_render`（声明全参） | 15.53s | 15.81s | **0.53s** |
| A `gizmo_window`（声明全参） | 20.55s | 20.67s | **0.53s** |
| B `viewport_render`（test_14 逐字） | 15.52s | 15.43s | **0.52s** |
| B `gizmo_window`（test_18 逐字） | 21.07s | 21.02s | **1.05s** |

四条改后读数的 rc 全是 1、留下的产物全是 `[]`，判否那句逐字是：

```
[FAIL] gui viewport render: initialize() was never called before the timeout - the top-level window of platform offscreen has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like: QRhiWidget fails and returns as soon as ensureRhi() gets no rhi(), and our hook never ran once). requested backend d3d11 (source …) …
[FAIL] gui viewport render: the backend assertion did not hold => the viewport drew NOT ONE PIXEL (rc=1; requested d3d11, source …)
[FAIL] gizmo window: initialize() was never called before the timeout - the top-level window of platform offscreen has no RHI at all (that is what an offscreen platform plugin without the RhiBasedRendering capability looks like). requested backend d3d11 (source …) …
[FAIL] gizmo window: the backend assertion did not hold => the viewport drew NOT ONE PIXEL and there was no upload at all (rc=1; requested d3d11, source …)
```

### 6. 「有窗口」路径一分不少 + 不是恒真的观测

改后在 `QT_QPA_PLATFORM=windows` 下跑同样两条命令（原始输出 `build/_t01/real-window-after.txt`）：

```
#### viewport_render (test_14's verbatim command)  elapsed=1.22s rc=0  'QRhiWidget: No QRhi'=0
    [OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) Graphics" … instances=2 vertices=48 triangles=48 scene_fingerprint=29d5a20f…
    [OK] gui viewport shot: path=…real-vr.png size=1392x1286 bytes=10039 sha256=95ce3ad463fda26c8e4e336e2ce4cd09a198cc885a4003dafafb43a09c107dc8 colors=1 nonblank=false platform=windows
    [OK] gui viewport render: platform=windows size=1280x800 backend=d3d11 frames=4 submitted=1 uploaded_fingerprint=29d5a20f… viewport_pixels=696x643 aspect=1.082426

#### gizmo_window (test_18's verbatim command)  elapsed=1.74s rc=1  'QRhiWidget: No QRhi'=0
    [OK] gui viewport: requested=d3d11 backend=D3D11 adapter="Intel(R) Arc(TM) Graphics" … instances=1 vertices=25164 triangles=33411 scene_fingerprint=e77fdb1b…
    [OK] gizmo window | op 0 select_bone: bone #2 'センター'
    [OK] gizmo window: platform=windows viewport=1280x800 uploaded 2 times (fingerprint e77fdb1b… -> e3b0c442…; changed=true) ops=2 delivery failures=0 frames=4 submitted=4
    [FAIL] gizmo window: one of the ones named above did not hold (rc=1)
```

与 §2 里**改前**同一台机器、同一份 exe 的 `windows` 那一臂逐项对照：`sha256=95ce3ad4…` 与
`sha256=93c4e23a…` 两个截图指纹、`frames=4`、`submitted=1`、`scene_fingerprint` 全都**一样**，
`rc` 也一样（`gizmo_window` 在真窗口下 rc=1 是它自己那条 op 判决，与本票无关：`grab:rotate:world:axis`
被点名拒绝）。**那一格不触发 ⇒ 前置判断没生效 ⇒ 等待照跑、照旧成功**；这是「不是恒绿」的实测。
（本机这台机器有可用桌面会话，所以不需要登记「起不了真窗口」那条盲区。）

### 7. 三个模块：改前 / 改后（原始输出）

```
##### BASELINE test_14_viewport.py        [INFO] tier=fast jobs=1 … elapsed=21.2s
                                       [RESULT] passed 25, failed 0, errored 0, skipped 0, unknown 0
##### BASELINE test_18_keyframing_loop.py [INFO] tier=fast jobs=1 … elapsed=33.3s
                                       [RESULT] passed 22, failed 0, errored 0, skipped 0, unknown 0
##### BASELINE test_87_gui_entries.py     [INFO] tier=fast jobs=1 … elapsed=116.1s
                                       [RESULT] passed 35, failed 0, errored 0, skipped 0, unknown 0

##### AFTER    test_14_viewport.py        [INFO] tier=fast jobs=1 … elapsed=6.3s
                                       [RESULT] passed 25, failed 0, errored 0, skipped 0, unknown 0
##### AFTER    test_18_keyframing_loop.py [INFO] tier=fast jobs=1 … elapsed=13.1s
                                       [RESULT] passed 22, failed 0, errored 0, skipped 0, unknown 0
##### AFTER    test_87_gui_entries.py     [INFO] tier=fast jobs=1 … elapsed=48.7s
                                       [RESULT] passed 35, failed 0, errored 0, skipped 0, unknown 0
```

三个文件**一行未改**：

```
$ git diff --name-only -- tests/
（输出为空）
```

顺带跑了五个邻接模块（不是验收项，是怕撞到别的断言），全绿：
`test_88_viewport_entries` 23 passed / 6.0s、`test_28_gui_screenshot` 19 passed / 10.4s、
`test_13_gui_shell` 9 passed / 4.8s、`test_59_window_wiring` 40 passed / 11.8s、
`test_16_selection` 32 passed / 21.2s（`build/_t01/extra-modules.txt`）。

### 8. 每轮快档的账

每轮快档固定付 **6 笔**：`test_87` 一个模块 4 笔（两条用例 × 两条入口），`test_14_viewport` 与
`test_18_keyframing_loop` 各 1 笔。按本机读数换算：

| | 改前 | 改后 |
|---|---:|---:|
| `viewport_render` × 3 | 3 × 15.53s = 46.6s | 3 × 0.53s = 1.6s |
| `gizmo_window` × 3（2 笔是 `test_87` 的小夹具、1 笔是 `test_18` 的 miku 夹具） | 2 × 20.55s + 1 × 21.07s = 62.2s | 2 × 0.53s + 1 × 1.05s = 2.1s |
| **合计** | **108.8s** | **3.7s** |

改前的 108.8s 与票面记的 108.6s（3 × 15.58 + 3 × 20.62）逐字同量级；**这一票每轮省 ≈ 105s**。
模块级实测同向：上面那三个模块合计 **170.6s → 68.1s**（省 102.5s）。整跑墙钟本票**没有声称、也没有量**
（单模块 pattern 会把并发夹到 1，spec 的「两条工具事实」第 1 条）。

### 9. `gizmo_cli.cpp` 那条 `wait_for_upload`（同样 20s 预算）会不会也被等满

**不会，无头路径上它根本不会被调用**，所以本票没有处置它。三条依据：

1. **控制流**：`wait_for_upload` 只在 `run_gizmo_window_mode` 的 op 循环里调用，而那个循环在
   `if (!drew || !viewport->report().ok) { … return 1; }` **之后**。无头下 `drew == false`（前置判断
   直接短路）或 `report().ok == false`（走完等待），两种都 `return 1`，到不了 op 循环。
2. **它自己也依赖 RHI**：它的退出条件是 `viewport->uploads().size() >= want`，而一次上传要
   `build_resources()` 成功，那要 `initialize()` 跑过、要 `validate_rhi()` 放行 —— 无头下这两样
   一次都没发生过。
3. **实测**：改后无头 `gizmo_window`（`test_18` 那条命令，**带两个 op**）总耗时 **1.05s**。如果
   `wait_for_upload` 也被等满，光它就是 20s。真窗口那一臂里它被调用了并且成功
   （`uploaded 2 times (… -> …)`，总耗时 1.74s），所以**在真窗口下它也没有等满**。

### 10. 盲区与已知取舍（`docs/agents/test-disciplines.md` §1.1 / §1.2 的回答）

- **「提速」今天没有任何判据在守。** 反证三问第 3 问：不写这段代码，那三个模块**不会红** ——
  它们只判 rc / 措辞 / 不留产物，改前改后都绿。也就是说本票的唯一守门人就是 §4 那个控制臂读数
  （票面里）。这是结构性盲区，登记在这里；若要它变成一条判据，需要一条「无头判否的耗时 < 等待预算」
  的时间预算判据，那是**另一张票**的范围（会引入机器速度相关的阈值，判据纪律另有讲究）。
  现有的 `WINDOW_COLD_START_BUDGETS` 数的是**冷启次数**不是耗时，对本票无效。
- **「真窗口下余量一分不少」是代码事实，不是本机慢机器上的实测。** 本机 `windows` 那一臂 66ms 就
  break 了，所以没有真的在慢机器上量过「多等一会儿会等到」。可核对的是：两个常量没动 + 跳过分支
  只在「集成自报没有能力」时才进。
- **措辞与「有没有等过」现在不同步**：提前判否时那句仍然写着 `before the timeout`。这是本票的硬条件
  （别处的判据逐字断言它），**有意不改**；作为取舍登记，将来若要改措辞必须连着改那三处判据。
- **`minimal` 也报 0**：顺带被覆盖到了（§2），但常用路径上只有 `offscreen` / `windows` 两个平台，
  `minimal` 这一格不构成产品承诺。

### 11. 越界登记

**没有**。只改了 `src/gui/viewport_rhi.h`、`src/gui/viewport_rhi.cpp`、`src/gui/viewport_cli.cpp`、
`src/gui/gizmo_cli.cpp` 四个文件（本票清单里的）加上本票文件自身。`tests/**`、`docs/**`、
`mise-tasks/**`、`spec.md`、其它票文件一个字没动；工作树外的一切只读。
