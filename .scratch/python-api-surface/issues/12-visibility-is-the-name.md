# 12: 可见性就是名字本身

Parent: ../spec.md

**What to build:** 删掉 `OperatorVisibility` 与 `OperatorDeclaration::visibility`：可见性由名字是否以 `_` 开头决定，一处派生、两处读（`--api-json` 的 `visible` 格与 `mmdm.ops.__all__`）。注册表里的名字一个字节都不改，导出的形状一个字节都不改。

**Blocked by:** 08（下划线已进注册表）、11（表面已收口）

**Status:** ready-for-agent

背景：票 08 把 32 个内部条目的下划线放进了注册表名字里，而 `OperatorVisibility` 还留着同一件事的第二份副本；两份可以不一致（改名时漏翻一格），是同一条事实的两处来源，只能留一处。留名字：Python 的下划线约定、`__all__`、两份文档的措辞、每一处调用点都写在名字里；枚举只是它的副本，而且只被两个输出读。

- [ ] `enum class OperatorVisibility` 与 `OperatorDeclaration::visibility` 消失；`Operator(name)` 是唯一构造，注册助手不再收可见性参数
- [ ] 可见性只有一处派生（一个按名字判的函数），导出与 `mmdm.ops.__all__` 都读它
- [ ] 两份 `--api-json` 与改动前逐字节相同（`schema`、`visible` 格、95 条、63/32 全同）
- [ ] `dir(mmdm.ops)` 与 `__all__` 与改动前相同
- [ ] docs 的「可见性」词条说清楚：可见性就是名字的前下划线；不记历史
- [ ] fast / self-test / full 三档全绿
