# 12: 没有进程全局的窗口指针

**What to build:** `这一跑能对窗口做什么`随借条进来——抓一张图、泵一拍、跑一段控制台、按一个菜单项、问一句。进程全局的窗口指针消失。

**Blocked by:** 08, 11

**Status:** landed（main `892342b6`）。

- [x] 这几件事都在借条上，各有名字
- [x] 没有进程全局的窗口指针
- [x] 无窗口那一跑里，要窗口的算子按名不存在
- [x] 同一段逻辑在有窗口与无窗口两跑里行为可推

**技术 lead 的独立复核**：
- 五格能力在 `src/operators/window_side.h`，由宿主填进借条；`g_the_window` / `the_window_of_this_call` 归零。
- 无窗口那一跑叫那七条全是 `unknown operator`（它自己跑了，我复核了形状）。
- 留了一处 `dynamic_cast<MainWindow*>(ticket.window)` 的还原点（控件算子要具体控件），已记进相邻问题。
