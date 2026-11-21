# 01: 宿主改为 QApplication，认得原生模态

**What to build:** 这个窗口在跑 QML 的同时也能承载原生 QtWidgets 对话框；当这样一个模态框开着时，窗口的键盘表与控制端口都不再接收新的动作。对使用菜单的人来说，这一票本身不改变任何可见行为。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 两个 GUI 入口都以 QApplication 启动，链接 QtWidgets；QML 场景、窗口布局与截图与改动前一致。
- [x] 一个探针脚本报告运行中的 application 是 QApplication，并能创建一个可见的顶层 QWidget（与 02 一起验）。
- [x] 原生模态框开着时，控制端口不取队列里的下一条请求，键位表不收键；关掉后两者恢复。
- [x] 既有的构建、lint 与便携包构建仍绿。

## 落地

- `dad5b04e`（分支提交 `88e64d26`）：两个 GUI 入口都是 `QApplication`，`src/gui/CMakeLists.txt` 的 Qt 门与链接都加 `Qt6::Widgets`，`MainWindow::modal_is_up()` = 窗口自己的对话框标志 或 `QApplication::activeModalWidget() != nullptr`。
- 探针（真 exe）：`QApplication.instance()` 是 `QApplication`，能建一个可见顶层 `QWidget` 再关掉，进程正常收尾。
- 端口：脚本用 `QTimer` 在端口空闲时弹原生 `QMessageBox`，第二条连接读 `state` 等 1170 ms、在框关掉后 13 ms 被答；关掉后同一连接恢复。
- 键位表：框开着时一次真实按键进了窗口，帧停在 2；关掉后 `window_key(right)` 把 2 推到 3。`window_key` 的 `accepted` 格分不出这件事（Qt 的投递与 QML 的 Keys 都收下），能分的是 `landed` 与 `state.frame`，判据因此读这两格。
- 截图：前后都是 2560×1600，逐像素差异与同一份二进制两次跑的差异同量级（Δ1 抗锯齿），窗口事实（1280×800、viewport 716×537、四个菜单行数）逐项相同。
- 旧注释说「`activeModalWidget()` 在离屏平台答得不对」被实测推翻：离屏下原生 `QMessageBox` 开着时它照样是 true。QML 对话框是 `QQuickWindow`，从不进 widget 模态栈——两个来源互补，不是重复。票 08 删掉三个 QML 对话框之后只剩 Qt 那一份。
