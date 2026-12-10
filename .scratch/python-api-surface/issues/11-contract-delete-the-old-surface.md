# 11: 收尾：删旧形状并换号

Parent: ../spec.md

**What to build:** 删掉 invoke_operator、四个旧异常类、异常上的 exit_code 与 .result、旧的 scope 与 command。MMDM_API_VERSION 到 2，两份二进制给出同一张表。全量档一次跑。

**Blocked by:** 03, 04, 05, 06, 07, 08, 09, 10

**Status:** ready-for-agent

- [ ] mmdm 上没有 invoke_operator，调它报 AttributeError
- [ ] 自有异常类只剩 OperatorError，异常上没有 exit_code 与 result
- [ ] --api-json 的 schema 是 mmdm.api/2，两份二进制的表逐名相同
- [ ] fast 与 full 两档全绿
- [ ] 一次人工核对：dir(mmdm.ops) 的公开名与导出的可见名、docstring 首句与 summary

