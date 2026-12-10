# 04: 用例走上新表面

Parent: ../spec.md

**What to build:** 01 收出来的那一份适配器改成按名取 mmdm.ops 的函数，并把两种失败映射回同一套 {ok, data, error} 三态，好让 168 个模块的断言一行不动。仍然直读答复的地方清掉。这一步之后，用例树里不再有 invoke_operator。

**Blocked by:** 01, 02

**Status:** ready-for-agent

- [ ] 用例树里不再出现 invoke_operator
- [ ] 适配器对算子说了不与参数错都交出与今天等价的 ok=false 与句子
- [ ] 拒绝句子里不再有命令行前缀
- [ ] 168 个模块的断言未改，fast 档全绿

