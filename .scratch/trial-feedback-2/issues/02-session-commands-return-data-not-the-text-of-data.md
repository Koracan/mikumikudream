# 02: 会话命令返回数据，不返回数据的文本

**What to build:** `mmdm.session.state()` 与其余会话命令返回**解析好的对象**，`log()` 保持返回字符串列表。今天它们返回的是那串 JSON 的**文本**，所以试用里 `state()["frame"]` 报的是 "string indices must be integers"，而 agent 得记住"哪一条要 json.loads、哪一条不要"。解析失败是**具名拒绝**（既有那条 `ContextRefused` 的路）：那串字节是同一个可执行文件自己拼的，解析不了就是 bug，不退回一段文本。

**Blocked by:** None（can start immediately）

**Status:** ready-for-agent

- [ ] `state()` 与其余会话命令在脚本里直接当对象用（下标、键访问都行）；`log()` 仍然是字符串列表
- [ ] 规则只有一条（会话命令返回数据）；"返回 JSON 文本"那句从包内文档里消失，包内文档与机器可读出口仍然同源、双向对账
- [ ] 解析失败那条路具名，并且有一条判据能把它造出来（可控注入，不靠真信号）
- [ ] 既有调用方与判据全部重锚；反证：把返回值改回文本 ⇒ 必须红
- [ ] 产品字节：否
