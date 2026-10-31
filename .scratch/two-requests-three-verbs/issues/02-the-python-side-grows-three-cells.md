# 02: Python 侧长出三格

**What to build:** 一段在宿主上跑的 Python 从此有三个新事实：命名空间里预置了一个叫 `result` 的全局变量（初值空对象，每次请求一份新的）；写往 stderr 的文字被收下来（今天只有 stdout 装了捕获）；跑完之后 `result` 能被序列化成 JSON 交出去，不可序列化时点名是哪个键、哪种类型。同时记下「这一条是被 kill 打断的」。旧的答案形状一格都不变。

**Blocked by:** None (can start immediately)

**Status:** done

- [ ] 一段脚本把值放进 `result` 之后，宿主能把这件东西取出来并序列化成 JSON；不可序列化时报出的名字与类型是对的
- [ ] 一段脚本往 stderr 写东西之后，那段文字被收下来；未捕获异常的 traceback 也落在那里（今天它只落在一个独立格子里，从不写进 stderr）
- [ ] 两段先后跑的脚本之间没有变量漏过去（每次请求一份新命名空间）
- [ ] 一次跑被 kill 打断时，「这一条是被 kill 打断的」这个事实留得下来，供答案取用
- [ ] 旧的答案（今天的每一条请求）在这之后逐字节不变

## Comments

- 实现并合入 main（merge commit 2eaf1351）。
