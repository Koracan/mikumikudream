# 03: 窗口只有一把把手

Parent: ../spec.md

**What to build:** mmdm.ui 与 mmdm.dialogs 合成 mmdm.window。今天在这两个模块上的每个入口在 window 上同名可用、语义不变：气泡、问话、按键、指针、控件刷新、窗口对象本身。没有窗口的跑法里，这些入口照旧打印一句到 stderr 并返回同一个没有窗口的答案，脚本继续。69 个引用点跟改，旧两个模块删除，ADR 0026 里点名 ui 的那一句改成 window。

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] 脚本 from mmdm import window 之后，今天在 ui 与 dialogs 上的入口逐个同名可用
- [ ] 没有窗口时每个入口仍打印一句 stderr、返回同一个答案，不抛
- [ ] mmdm 下不再有 ui 与 dialogs
- [ ] 涉及问话、按键、指针、控件刷新的用例全绿
- [ ] ADR 0026 里那把把手叫 window

