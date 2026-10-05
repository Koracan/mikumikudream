# 01: 无头判否不再等满等待预算

**What to build:** 在"顶层窗口永远拿不到 RHI"的无头环境里，`viewport_render` 与 `gizmo_window` 立刻按已有的那句措辞判否（rc=1），而不是先等满 15s / 20s。两个等待预算常量与"有窗口"路径的等待原样不动。

**Blocked by:** None（可立即开始）

**Status:** ready-for-agent

- [ ] 无头跑这两条入口（各自带声明的全部参数）的单次耗时从 ~15.6s / ~20.6s 降到远小于等待预算；实测值与负载前提写进票面
- [ ] 判否的措辞逐字保留（`initialize() was never called before the timeout - the top-level window of platform offscreen has no RHI at all`）、rc=1、不留产物 —— 已经在断言这三样的三个模块（`test_14_viewport` / `test_18_keyframing_loop` / `test_87_gui_entries`）不改一行就绿
- [ ] 提前的依据是"RHI 永远不会来"这件**事实**，不是"平台名等于 offscreen"这个开关；两条等待循环的预算常量原样
- [ ] **控制**：把新增的前置判断去掉 ⇒ 那两条入口的耗时回弹到 15.6s / 20.6s 量级（证明这条判据看得见差别，而不是恒绿）
- [ ] 票面记清楚每轮快档的账：3 次 `viewport_render` + 3 次 `gizmo_window` = 108.6s（`test_87` 一个人 4 笔、`test_14_viewport` 与 `test_18_keyframing_loop` 各 1 笔）

## 为什么

判否的那句话说的就是"offscreen 平台的顶层窗口根本没有 RHI"——程序**知道**它等不到，却还要把预算等满。实测：这两条等待循环在 15.5s 里转了 968 圈、20.6s 里转了 1287 圈（约 62 圈/秒 ≈ 每圈一次 `msleep(5)` 加一次注定失败的绘制尝试）。

钱付在三个模块里，其中 `test_87` 一个人付 72.4s —— 而它正是整跑唯一的尾巴。这一票单独就让快档从 282s 掉到约 207s。

## 边界

- **不动**两个常量（`kRenderWaitMillis` / `kWindowWaitMillis`）：有窗口的场合那笔余量是给慢机器留的，属产品行为。
- **不动** `window_probe` 那条同类等待：它本来就在 `if (!headless)` 之下，无头下不付（实测 0.6s）。
- 判否措辞是别处的判据正在断言的东西，逐字保留是本票的硬条件，不是"尽量"。
