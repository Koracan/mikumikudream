# 10b: 对等验收留下的四处

**What to build:** 票 10 的对等验收点出四处差额，其中三处要改产品代码、一处是裁决。改完把三处读数并排给出来。

**Blocked by:** 10

**Status:** ready-for-agent

## 要改的三处

- [ ] **一、发布的读数必须真的是 CPU 时间。** `--self-test` 打出的 `[PUBLISH] … (measured as this thread's own CPU time …)` 用的是 `std::chrono::steady_clock`（墙钟）。这一轮的量化目标是「一次刷新 < 1 ms，**按收尾那一刻的 CPU 时间算**」，所以要么让判据真去量本线程的 CPU 时间（Windows 上 `GetThreadTimes`/线程内核时间+用户时间，或 `QueryThreadCycleTime` 折算），要么把那句话改成它真在量什么——**但这一轮的验收口径是 CPU 时间，所以要真量 CPU 时间**，读数文本不动。环形样本与输出形状不变。
- [ ] **二、未选中筛选按钮的细边。** 旧树：底 `Base`(#2d2d2d)、边 `Button`(#3c3c3c)（比底亮 15）；新树：底 (45,45,45)、边比底暗 −1…−7，等于看不见。改法：边用 `QPalette::Button` 那个角色，经 `palette.{h,cpp}` 出一个角色给 QML（`window.h` 加属性可以，仍只许加最少几行；`qml/TimeViewPanel.qml` 一处改），**QML 里零十六进制**。
- [ ] **三、结构视图的 `left`/`right` 不许写会话的选中行。** 旧树 `structure_view` 的 `current` 一直是 `model:0`；新树现在是 `model:0 → group:0 → bone:0`（04b 的 `left_pressed`/`right_pressed` 顺手写了 Replace 选择）。折叠/展开必须照旧发生，树上自己的当前行可以动，但**会话的主行不许被这两颗键改**（`set_the_current_row` 那条路不走）。

## 一处裁决（不用改代码，票面记下即可）

- **持手时的骨骼手柄**：`candidate_poses=1` 时旧树视口不再画 gizmo/手柄（与未持手那张差 1,422 设备像素），新树照画。**裁决：新树对，保持。** 理由：新手柄是从**视图**算出来的（带着候选姿态），所以它跟着画出来的东西走；旧树把叠加层藏起来，反而让「看见的画」和「画上的手柄」不一致。这条按「有意为之」记，不是缺陷。

## 验收

- 三处各自一条并排读数：① `--self-test` 的 `[PUBLISH]` 行现在写的是本线程 CPU 时间，并给出与墙钟的对照（同一段 playhead 序列，两个数都要）；② 筛选按钮细边的像素读数，旧 vs 新（要 `边 − 底` 的差，旧 +15）；③ `left_right.py` 七颗键：帧不变、折叠真的发生、**`current` 全程 `model:0`**。
- `mise run test --tier fast` 绿、`mise run lint` 绿、`api-compare` 四行不变（`old=114 new=114`、`missing 0`、`only 0`、`declared differently 0`）、`--self-test` rc=0、`--picture --canvas 756x543` 两例 sha256 仍逐字节等于基线、七步 `EXITCODE: 0 (0x0)`。
