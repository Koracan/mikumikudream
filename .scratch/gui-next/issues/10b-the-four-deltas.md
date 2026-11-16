# 10b: 对等验收留下的四处

**What to build:** 票 10 的对等验收点出四处差额，其中三处要改产品代码、一处是裁决。改完把三处读数并排给出来。

**Blocked by:** 10

**Status:** resolved

## 要改的三处

- [x] **一、发布的读数必须真的是 CPU 时间。** `--self-test` 打出的 `[PUBLISH] … (measured as this thread's own CPU time …)` 用的是 `std::chrono::steady_clock`（墙钟）。这一轮的量化目标是「一次刷新 < 1 ms，**按收尾那一刻的 CPU 时间算**」，所以要么让判据真去量本线程的 CPU 时间（Windows 上 `GetThreadTimes`/线程内核时间+用户时间，或 `QueryThreadCycleTime` 折算），要么把那句话改成它真在量什么——**但这一轮的验收口径是 CPU 时间，所以要真量 CPU 时间**，读数文本不动。环形样本与输出形状不变。
- [x] **二、未选中筛选按钮的细边。** 旧树：底 `Base`(#2d2d2d)、边 `Button`(#3c3c3c)（比底亮 15）；新树：底 (45,45,45)、边比底暗 −1…−7，等于看不见。改法：边用 `QPalette::Button` 那个角色，经 `palette.{h,cpp}` 出一个角色给 QML（`window.h` 加属性可以，仍只许加最少几行；`qml/TimeViewPanel.qml` 一处改），**QML 里零十六进制**。
- [x] **三、结构视图的 `left`/`right` 不许写会话的选中行。** 旧树 `structure_view` 的 `current` 一直是 `model:0`；新树现在是 `model:0 → group:0 → bone:0`（04b 的 `left_pressed`/`right_pressed` 顺手写了 Replace 选择）。折叠/展开必须照旧发生，树上自己的当前行可以动，但**会话的主行不许被这两颗键改**（`set_the_current_row` 那条路不走）。

## 一处裁决（不用改代码，票面记下即可）

- **持手时的骨骼手柄**：`candidate_poses=1` 时旧树视口不再画 gizmo/手柄（与未持手那张差 1,422 设备像素），新树照画。**裁决：新树对，保持。** 理由：新手柄是从**视图**算出来的（带着候选姿态），所以它跟着画出来的东西走；旧树把叠加层藏起来，反而让「看见的画」和「画上的手柄」不一致。这条按「有意为之」记，不是缺陷。

## 验收

- 三处各自一条并排读数：① `--self-test` 的 `[PUBLISH]` 行现在写的是本线程 CPU 时间，并给出与墙钟的对照（同一段 playhead 序列，两个数都要）；② 筛选按钮细边的像素读数，旧 vs 新（要 `边 − 底` 的差，旧 +15）；③ `left_right.py` 七颗键：帧不变、折叠真的发生、**`current` 全程 `model:0`**。
- `mise run test --tier fast` 绿、`mise run lint` 绿、`api-compare` 四行不变（`old=114 new=114`、`missing 0`、`only 0`、`declared differently 0`）、`--self-test` rc=0、`--picture --canvas 756x543` 两例 sha256 仍逐字节等于基线、七步 `EXITCODE: 0 (0x0)`。

## 验收记录（2026-11-17，分支 `gui-next/10b-the-three-deltas`，base `main` = 18b5f8c8）

收尾时 `main` 已到 63572986（它把本票原文另行提交了），分支已 rebase 到它上面；下面的读数都是 18b5f8c8 的树上取的，两份 `src/**` 逐字相同。

工作树 `.dsh/wt/r2/g10b`。两套 exe 都由这一份 commit 建出来（`mise run build`，386 目标，ccache 358/359 命中）。证据都在 `.dsh/scratch/gui-next/round2/g10b/`：`pics-base`、`pics-after`、`self-test-*.log`、`lr-old`、`lr-new`、`seven-old`、`seven-new`、`palette`、`playhead-1`、`playhead-2`、`cells-1`、`cells-2`、`lint.txt`。真窗口一次一扇，全部经 `with_window_lock.py`；截图只有窗口自己的 `screenshot` 算子，没有整屏抓图。

### 一、发布的读数现在是本线程的 CPU 时间

量法：`QueryThreadCycleTime` 读本线程跑过的周期数，除以同一进程里量一次的周期速率。速率是三次 400 µs 纯计算自旋里最快的一次（被调度器挪开的那次只会多算墙钟），每个自旋里每 100,000 次循环才读一次计数器。

两条实测决定了这个形状：

- `GetThreadTimes`（线程内核+用户时间）在这台机器上一步 15,625 µs：118 µs 与 1.2 ms 的自旋各 25 次，每一次都读 0；自旋长到 15 ms 才出现第一个 15,625。一次发布只会读 0，所以用周期计数器。
- 计数器**不把它自己那次调用的周期算进去**：同一个进程里，纯计算自旋读 3,621 周期/µs，紧循环调计数器只读 2,685（临时打的两行 `[DEBUG]` 实测，两次一致，现已删）。所以校准不能每循环读一次。

速率在窗口构造里量一次（三次自旋合计约 1.2 ms，冷启动读数约 1.5 s），因为第一次被计时的发布之前必须已经有它。环形样本与输出形状没动：还是同一个 `kTheRingSize` 环、还是 `publishes scopes notifies samples last_us median_us p95_us` 那一行。

`--self-test`（offscreen，同一段走法，改前改后各一份）：

| 仪器 | last_us | median_us | p95_us | quiet_us | one_call_us | ten_calls_us |
|---|---|---|---|---|---|---|
| 墙钟（改前这一棵树，`steady_clock`） | 50 | 58 | 214 | 49 | 82 | 57 |
| CPU（改后，五次） | 50–66 | 60–66 | 207–241 | 50–59 | 83–98 | 56–70 |

playhead 序列（content-rich.pmx + append-keys.vmd + 骨 #1）：

| 形状 | 仪器 | publishes | last_us | median_us | p95_us |
|---|---|---|---|---|---|
| 30 次 `set_frame`，各占一条请求 | 墙钟（票 10 的同一形状读数） | 35 | — | 1253 | 8267 |
| 同左 | CPU，第 1 次 | 35 | 121 | 1224 | 7172 |
| 同左 | CPU，第 2 次 | 35 | 122 | 1034 | 7565 |
| 30 对 `set_frame`+`refresh_widgets`，一个 script scope | 窗口自己的墙钟量的那 30 次发布 | — | — | 505.4 | 951.0 |
| 同左 | CPU（环形），第 1 次 | 36 | 121 | 477 | 7180 |
| 同左 | 窗口自己的墙钟，第 2 次 | — | — | 519.1 | 864.3 |
| 同左 | CPU（环形），第 2 次 | 36 | 137 | 471 | 7830 |

最后两行里同一扇窗、同一批发布给出两个数：CPU 471–477 µs 对窗口自己墙钟的 505–519 µs，CPU 那一侧不高过墙钟，差的是收尾前那一点。那两行 CPU 的 p95（7,180 / 7,830）不是同一批：环形记的是这扇窗的每一次发布，里面还有三次「有东西要告诉」的发布（窗口起步那三次，7–8 ms），而墙钟那一列只量了 30 次动帧之后的发布。

量化目标按这个口径：动一帧之后那一次发布 CPU 中位 471–477 µs，< 1 ms；「各占一条请求」那一种形状的中位 1.0–1.2 ms，与票 10 墙钟的 1,253 µs 同量级，它不是「一次刷新」那一格。

### 二、未选中筛选按钮的细边

读数：窗口自己的 `screenshot`（2560×1600），沿每个未选中筛选按钮的中间取一列，从面板底色向下读到填充，最亮的那一格就是细边：

| 树 | 底（未选中按钮的填充） | 细边 | 边 − 底 |
|---|---|---|---|
| 旧 `mmdm_gui.exe` | (43,43,43) | (58,58,58) | +15 |
| 新 `mmdm_gui_next.exe` | (45,45,45) | (60,60,60) | +15 |

改前新树那一格是 `QPalette::Mid`：票 10 第八节第 2 条同一条取样读的是 (38…44) 对 (45,45,45)，即 −1…−7。现在细边取自 `QPalette::Button`（这里 (60,60,60)），和旧树是同一个角色，所以两边各自的 `边 − 底` 都是 +15，差的只是两边填充本身（43 对 45）。

脚本 `g10b-palette.py`，读数与两份截图路径在 `palette/palette-10b.json`，并排裁剪图 `palette/c-filters-old-left-new-right.png`（旧左新右、2 倍）。

改法：`window.h` 两行（`colorButton` 属性与它的一行取值），取值那行走 `palette.cpp` 的 `the_application_colour(QPalette::Button)`——和另外十五个角色同一条路，所以 `palette.{h,cpp}` 与 `selection_paint.h` 都没有新增函数；`qml/TimeViewPanel.qml` 一处（`border.color` 从 `backend.colorMid` 换成 `backend.colorButton`）。QML 里零十六进制。

### 三、结构视图的 `left`/`right`

`left_right.py` 的七颗键，两套 exe 各一遍（`lr-old`、`lr-new`），每颗键后读 `structure_view` 与 `state`：

| 步 | 键 | 旧 exe：帧 / current / folded / visible | 新 exe：帧 / current / folded / visible |
|---|---|---|---|
| 0 | （无） | 12 / model:0 / — / 28 | 12 / model:0 / — / 28 |
| 1 | right | 12 / model:0 / — / 28 | 12 / model:0 / — / 28 |
| 2 | right | 12 / model:0 / — / 28 | 12 / model:0 / — / 28 |
| 3 | left | 12 / model:0 / model:0 / 2 | 12 / model:0 / model:0 / 2 |
| 4 | left | 11 / model:0 / model:0 / 2 | 12 / model:0 / model:0 / 2 |
| 5 | right | 11 / model:0 / — / 28 | 12 / model:0 / — / 28 |
| 6 | left | 11 / model:0 / model:0 / 2 | 12 / model:0 / model:0 / 2 |
| 7 | right | 11 / model:0 / — / 28 | 12 / model:0 / — / 28 |

折叠/展开逐步与旧树相同（28 → 2 → 28 → 2 → 28），新树 `current` 全程 `model:0`、帧全程 12；旧树第 4 颗 `left` 漏到 `step_frame`（帧 12→11）是 04b 已裁「不复刻」的漏，这次照旧记着。

改法：`left_pressed`/`right_pressed` 合成一个 `fold_the_current_row(bool)`——`left` 折叠、`right` 展开，两颗键都不再走 `set_the_current_row`，也不再发 Replace 选择；树上自己的当前行因此不动，会话的主行更没有第二个人写。

### 四、持手时的骨骼手柄：裁决照办，未改代码

按上面那一条裁决保持新树现在的样子（`candidate_poses=1` 时照画 gizmo/手柄）。`viewport.*`、`interface_viewport.cpp` 一行未动，本票没有重拍那两张对照图，票 10 的 1,422 设备像素差仍是这条的读数。

### 五、门与测试

| 条目 | 读数 |
|---|---|
| `mise run test --tier fast` | rc=0，`cases=93 passed=93 failed=0 errored=0 skipped=0`，7.6 s（`build/test-results/20261116T182133Z-fast-j8.txt`） |
| `mise run lint` | rc=0，`source_hygiene.py --all` 一条命中都没有 |
| `api-compare` | `operators: old=114 new=114`、`missing in the new front end: 0`、`only in the new front end: 0`、`declared differently: 0`，rc=0 |
| `--self-test` | 两套 exe 都是 rc=0 |
| `--picture --canvas 756x543` | empty 7e45e55a…b3b18af7、posed 8ad0c1cb…6977a1a8，各 1,232,225 B，与基线逐字节相同（`pics-base` 与 `pics-after` 两份 sha256 相同） |
| 七步 `seven_steps.py` | 旧 `EXITCODE: 0 (0x0)`；新 `EXITCODE: 0 (0x0)`；两张窗口自己的 `screenshot`（`seven-old/window.png` 173,352 B、`seven-new/window.png` 375,400 B） |

### 六、这一轮动了哪几个文件

| 文件 | 改动 |
|---|---|
| `src/gui_next/window.cpp` | 发布读数换成 `QueryThreadCycleTime` 的差值 ÷ 同一进程量一次的本线程周期速率；窗口构造里在第一次被计时的发布之前量速率；加 `<windows.h>`（`WIN32_LEAN_AND_MEAN`、`NOMINMAX`） |
| `src/gui_next/window.h` | 两行：`colorButton` 属性与它的一行取值 |
| `src/gui_next/qml/TimeViewPanel.qml` | 一行：未选中按钮的细边 `backend.colorMid` → `backend.colorButton` |
| `src/gui_next/structure_view.cpp` | `left_pressed`/`right_pressed` 合成 `fold_the_current_row`：只折叠/展开当前行 |
| `src/gui_next/structure_view.h` | 一行：那个私有函数的声明 |

没有动的：`viewport.*`、`interface_viewport.cpp`、`interface_properties.*`、`properties_panel.*`、`time_view.*`、`rows_model.*`、`keymap.*`、`action_table.*`、`window_gesture.*`、`qml/{Main,StructurePanel,PropertiesPanel,ShellMenuBar}.qml`、`src/gpu_render/**`、`src/host/**`、`src/operators/**`、`src/core/**`、`src/gui/**`、`test/**`（`git diff --stat` 只有上面五个文件：72 增、61 删）。

新增的每一处注释与它必须写的理由：

| 位置 | 为什么必须写 |
|---|---|
| `window.cpp` 速率那三个常量 | 三个数的取值不是任意的：为什么每 100,000 次循环才读一次计数器、为什么要取几次里最快的一次，代码本身看不出来 |
| `window.cpp` `the_cycles_this_thread_has_run` | 为什么用这一个计数器（线程的用户/内核时间在 tick 之内不动），否则读的人会以为该用 `GetThreadTimes` |
| `window.cpp` `the_cycles_per_microsecond` | 为什么要先量一次速率、为什么取最快的一次（被调度器挪开的那次只多算墙钟） |
| `window.cpp` `the_microseconds_of_cpu_time` | 一句话钉住单位与来源：这是本线程的 CPU 时间，不是墙钟 |
| `window.cpp` 构造里那两行 | 为什么量速率的位置在这里：第一次被计时的发布之前 |
| `structure_view.cpp` `fold_the_current_row` | 为什么两颗键只折叠：走进/走出是一次选择，这颗键不选 |
