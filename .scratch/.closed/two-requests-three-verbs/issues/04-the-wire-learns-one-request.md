# 04: 线扩出第一条请求

**What to build:** 端口在旧请求之外认一条新请求：带上代码，宿主在会话上跑它，答回恒定的五格（status / result / stdout / stderr / message，没东西时是空串）。请求本身不对（不是 JSON、type 不认识、code 不是字符串、超过大小限额）走同一条 error 通道。一个只认新形状的客户端从此能端到端跑一段 Python 并拿到 `result`、两个流与那一行人话。测试侧那份薄客户端（跑一段代码、杀一条）与线这条缝上的第一条判据跟着落地。

**Blocked by:** 02

**Status:** done

- [ ] 一个新形状的客户端发代码、收到五格答案：`result` 等于脚本放进去的东西，`stdout` 与 `stderr` 等于脚本写到两个流上的文字，`message` 是空串
- [ ] 脚本抛异常时 `status` 是 error，`message` 那一行点名异常与位置，`result` 仍然交出抛之前放进去的东西，`stderr` 带整条 traceback
- [ ] 请求本身不对的四种情形各答一封 error 加点名的 message，没有一条落到「拒绝」那种旧形状上
- [ ] 旧请求与旧答案逐字节不变（这一票只加不改）
- [ ] 测试侧只有一个客户端薄壳在说这条线，新的判据落在它上面

## Comments

- 实现并合入 main（merge commit 5da26f73）。
