# 17: 窗口不设防

**What to build:** 窗口不是需要保护的数据结构：界面层的算子想怎么用它就怎么用。借条上不再有"这一跑能对窗口做什么"那一格——抓图、泵一拍、跑一段控制台、按一个菜单行、问一句这五件事不再经过借条；界面层自己持有这一跑的窗口（窗口造出来时设、拆掉时清），那唯一一处"把借条上的东西还原成窗口"的转换随之消失。无窗口那一跑里，要窗口的算子按名不存在——靠链接，不靠判空。

**Blocked by:** None (can start immediately)

**Status:** landed（main `8d7b1a4c`）。

**技术 lead 的独立复核**：
- `WindowSide` 整个删（`grep WindowSide src tests` = 0）；借条上那一格 `window` 消失；`HostView` 不再继承；`dynamic_cast<MainWindow *>` = 0。
- 界面层自己持有这一跑的窗口（`g_the_window` + `the_window_of_this_call()`，构造设、析构清）；五件事退回 `MainWindow` 的普通方法。
- `--api-json` 改前改后**逐字节相等**；无窗口那一跑里 `screenshot/flush/beat/console/trigger_action/ask_path/ask_choice` 全 `unknown operator`（靠链接，不靠判空）。
- 三处过期文档由 lead 改：ADR 0047 第 10 句（`628408fe`）、ADR 0026（同笔）、glossary 的借条那条（`dfeede04`）。

- [ ] 借条上没有窗口这一格；五件事不再经过借条，界面层的算子直接用这一跑的窗口
- [ ] 没有"把借条还原成窗口"的转换；界面层之外不出现窗口类型
- [ ] 无窗口那一跑里要窗口的算子按名不存在（链接事实，不是运行时判空）
- [ ] 两处 ADR 句子改掉：把"进程全局的窗口指针不存在"撤掉（只留会话那一半）；把"会话账"说成存在的那一处改掉（ADR 由 lead 改，票里只核实现状与给它新句子）
- [ ] 快档整档绿；机读清单里已有算子的名字、参数、可见性一个没变

**不做的事**：不造抽象窗口面；不给借条加别的东西替代这一格；不动会话那一侧的任何约束。
