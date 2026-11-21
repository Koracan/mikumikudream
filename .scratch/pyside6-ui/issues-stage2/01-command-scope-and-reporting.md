# 01: 命令边界的作用域与失败上报

**What to build:** 一个用 `@mmdm.command` 装饰的函数，在脚本已经返回之后（例如 QTimer 回调里）被调用时，也能像脚本一样调用算子；它失败时状态行只多一行 `failed: …`，成功或取消则什么也不说。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 控制端口脚本安排一个 QTimer；脚本返回后它调用装饰过的函数，函数里的算子写入生效。
- [ ] 装饰过的函数抛拒绝时，statusText 出现裸拒绝文本；抛普通异常时出现 `failed: <headline>`，traceback 写 stderr。
- [ ] 成功与取消不改变状态行。
- [ ] 装饰过的函数里再调一个装饰过的函数，两层都能调算子，退出后门的作用域恢复。
- [ ] `@Slot` 在最外层时，PySide6 仍能看见签名并被 QML 调用。
