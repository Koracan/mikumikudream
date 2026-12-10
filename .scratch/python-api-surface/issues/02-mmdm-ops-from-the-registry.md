# 02: mmdm.ops 从注册表生成

Parent: ../spec.md

**What to build:** 脚本可以按名调算子：mmdm.ops.set_frame(frame=7)。成功时拿到的是算子的 data 本身；算子说了不抛 mmdm.OperatorError；参数名拼错、必填漏传、类型不对由 CPython 报 TypeError；没有那个名字报 AttributeError。模块由注册表在初始化时建立，docstring 取 summary、每条参数的 help 与一句它写什么；__all__ 是可见那 63 个名字。打包时由同一份 --api-json 渲染 .pyi。invoke_operator 与四个旧异常类照旧，两条路并存。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 脚本能按名调到每一条已注册的算子，参数就用它声明的 Python 类型
- [ ] 成功调用返回 data 本身，没有 ok 与 error 两个键
- [ ] 算子说了不抛 OperatorError；参数错抛 TypeError；名字不存在抛 AttributeError
- [ ] docstring 首句是导出的 summary，每条参数的说明来自导出的 help
- [ ] .pyi 与模块出自同一份导出，没有第二处名字清单
- [ ] invoke_operator 与旧异常类的行为未变，现有用例全绿
- [ ] 实现完成时人工核对一次：公开名与导出的可见名逐个对上（不写成判据）

