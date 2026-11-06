# 11: 窗口不再持有会话

**What to build:** 窗口上那条返回会话的公开访问器消失，绑定对象不再长期持有会话，进程全局的会话绑定消失、改由作用域携带。此刻"控件伸手"不是被禁止，是编译不过。

**Blocked by:** 05, 07, 09, 10

**Status:** landed（main `86d03df7`）。

- [x] 窗口上没有返回会话的公开访问器
- [x] 绑定对象只在一次调用里持有借条，不长期持有会话
- [x] 进程全局的会话绑定不存在
- [x] 控件那一侧写一句会话读法，编译不过
- [x] `python` 那一个子命令的脚本作用域由宿主开，不再从窗口要一份会话
- [x] 窗口仍真能用：菜单、脚本、控制台、探针各走一遍

**技术 lead 的独立复核**：
- `MainWindow::session()` 与成员 `session_` 删除；`src/gui` 里"为了调算子拿会话"的四种写法一处不剩。
- 编译器证据：控件里 `host_->session().state()` → `use of undeclared identifier 'host_'`；驱动里 `window.session()` → `no member named 'session'`。
- 进程全局的会话绑定全删；集成快档 `20261105T152807Z-fast-j3` 绿。
