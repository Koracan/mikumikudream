# 01: 会话实现住进一个不链 Qt 的库

**What to build:** 会话实现（会话本体、撤销、选择、编辑数据摘要、会话账）从界面层搬到一个不链 Qt 的库里，而两个程序都链得到它；窗口那一跑照样能用会话，且行为与产物**一个字节没变**。这一票是让后面每一票都变小的前置：做完它，"谁持有会话"还没有动。

**Blocked by:** None (can start immediately)

**Status:** landed（落地：main `b1a1fe4a`，一笔；分支就是 main —— 这是本 feature 唯一一票走主树的）。**tech lead 复核（独立于它的自测：在主树重跑）**：

- **快档** `passed 2620, failed 0, errored 0, skipped 0, unknown 0`（`build/test-results/20261014T153720Z-fast-j8.txt`，elapsed 234.7s，perf=6）；
- **全量档** `passed 3022, failed 0, errored 0, skipped 0, unknown 0`（`…-full-j8.txt`，elapsed 482.9s，perf=18）—— 它替这一票把 `test_66` / `test_69`（那两条只在全量档里）看着；
- **自检档** `passed 260, failed 0, errored 0, skipped 0, unknown 0`（`…-self-test-j8.txt`；判据侧动过测试机器那一半，所以这一档必跑）；
- **库图**我独立复核过：`src/session` 16 个 TU 的编译命令里没有一条带 Qt 的 `-I` 或 Qt 宏；`build.ninja` 的链接行里 `mmdm.exe` 有 `mmdm_session.lib` 而 **Qt 库一格都没有**（Qt6Widgets/Gui/Core 只出现在 `mmdm_gui.exe` 那条）；库里 grep 不到 Qt 头、也 grep 不到 `"gui/`（只有注释提到界面层）。

**两条拍板（它报上来要我拍的）**：

① **判据侧那些改动：认**。只动"读哪份文件"，不是重锚 —— 我按结构比对验过（不看它的话）：CJK 白名单前后各 591 条，把 `src/gui/` 与 `src/session/` 归一化之后**逐条相等、0 条对不上**；12 个判据模块 + `tools/check_portable.py` + `tools/window_batch.py` 的 diff 逐行都是路径替换（含 `os.path.join(ROOT,"src","gui",…)` 这种拆参数的写法）。`tests/run_all_graph.py` 那一格是"新目录必须登记"那条**既有守卫**要求的登记，登记的是构建图事实（按 `mmdm.exe` 配方编的那个器械取模块列表的时点更早，所以它不含 session），不是把期望值写小。`docs/` 那几处 file:line 指针里 4 个号按内容重算过 —— 全量档绿即这条成立。
② **`editor_camera` 跟着搬：认**。它是**会话的导航状态与算术**（会话那几条导航命令 `Orbit/Pan/Zoom/AlignCamera` 读写它、`TimelineSession` 按值持有它），不是渲染；留在 `src/gui` 会让库里长出界面层的头，把"命令行那个程序的构建图里没有一格 `src/gui`"这条既有普查判据弄红 —— 那是更强的约定。要它留在 gui 就得先把导航命令搬出会话（另一票）。`spec.md` 那条清单已按实测收窄。

- [x] 那份实现编进一个不链 Qt 的库：它不 include 任何 Qt 头，也不 include 界面层的头。
- [x] 两个程序都链得到它（今天只有窗口那一跑真的用它）。
- [x] 窗口那一跑的行为与产物逐字节不变：既有判据全绿，无一条改口径。
- [x] "谁持有会话"没动（窗口仍然持有它）：这一票只搬位置，不搬权力。

## Comments

- tech lead 记（收账时查实，交给后面几票）：
  - `HostFacts` 每一格都是**有守卫**的（`host_.platform_name ? … : ""` 这类），所以"没有界面层的宿主"构造得出来、不会因为空 `std::function` 当场抛；而**用到**那一天的接口（缺省那一份 = 没有界面层的宿主）还没人走 —— 票 03 / 05 / 10 会走，注意 `usage_text` / `ask_a_path` 那两条今天给的是什么样的空。
  - 库里的 namespace 仍是 `mmdm::gui`（内部名不是承诺，改名会牵动一百多处引用）—— 将来要改是单独一件事。
  - 本票走的是**主树**（不是工作树）：从票 02 起本 feature 一票一工作树、主树归 tech lead，见 `.scratch/cli-session-host/plan.md`。
