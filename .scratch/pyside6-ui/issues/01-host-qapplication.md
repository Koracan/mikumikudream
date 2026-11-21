# 01: 宿主改为 QApplication，认得原生模态

**What to build:** 这个窗口在跑 QML 的同时也能承载原生 QtWidgets 对话框；当这样一个模态框开着时，窗口的键盘表与控制端口都不再接收新的动作。对使用菜单的人来说，这一票本身不改变任何可见行为。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 两个 GUI 入口都以 QApplication 启动，链接 QtWidgets；QML 场景、窗口布局与截图与改动前一致。
- [ ] 一个探针脚本报告运行中的 application 是 QApplication，并能创建一个可见的顶层 QWidget（与 02 一起验）。
- [ ] 原生模态框开着时，控制端口不取队列里的下一条请求，键位表不收键；关掉后两者恢复。
- [ ] 既有的构建、lint 与便携包构建仍绿。
