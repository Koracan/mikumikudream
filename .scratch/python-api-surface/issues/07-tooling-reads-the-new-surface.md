# 07: 工具链走上新表面

Parent: ../spec.md

**What to build:** 生成调用文本的那几处（开场调用串、打包验收、mcp 客户端、benchmark、vendor harness）改成生成 mmdm.ops 的函数调用，不再生成字符串入口。旧形状在这些地方不留消费点。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] 开场调用串、打包验收、mcp、benchmark、vendor harness 里不再出现 invoke_operator
- [ ] 开场调用串生成的脚本在新表单下跑得通
- [ ] 打包验收与 benchmark 都绿
- [ ] mcp 的 run 动词仍能把脚本的答复带回来

