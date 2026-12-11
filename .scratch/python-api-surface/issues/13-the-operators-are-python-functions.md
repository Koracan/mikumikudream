# 13: 算子就是 Python 函数，签名就是签名

Parent: ../spec.md

**What to build:** `mmdm.ops` 上的每一条算子是模块初始化时按注册表生成的**真 Python 函数**：`inspect.signature` 给出带注解的签名，返回值注解是真的 `TypedDict` 类，闭集参数是 `Literal`，docstring 只留散文（summary、每条参数一句、它写什么）。类型只在一处派生：同一个生成器既喂运行时，也喂随包 `mmdm/ops.pyi`。

**Blocked by:** 12

**Status:** ready-for-agent

背景：今天算子对象是 C 造的 `PyCFunction`。CPython 对 C 函数不给注解（`inspect._signature_fromstr` 遇注解直接 `ValueError: Annotations are not currently supported`，`PyCFunction` 没有 `__annotations__`），于是签名只能是名字与默认值的文本、答案只能是散文。要真签名真答案，函数必须由 Python 的 `def` 造出来；仍守 ADR 0028（由注册表建立，不扫源码、不另写名单）。

- [ ] `inspect.signature(mmdm.ops.set_frame)` 返回带注解的签名；`__annotations__` 与 `typing.get_type_hints` 给出真类型（`int` / `Literal[...]` / `TypedDict` 子类）
- [ ] 每条算子的返回值注解是真的 `TypedDict` 类（嵌套按声明的答案形状生成；今天 0 个可选键、0 条 shapeless 之外的情形不需要 `NotRequired`）
- [ ] 可选参数注解写成 `<类型> | None = None`，必填参数无默认值；拼错名字/漏传必填由 CPython 报 `TypeError`（C 里手写的点名检查随之删除）
- [ ] docstring 只剩散文：summary、每条参数一句、它写什么；答案形状不再以文字重复
- [ ] `mmdm.ops.__all__` 仍是 63 个可见名，`dir()` 的公开名仍是那 95 个；私有名字（`_call`、`_typing`、`_...Answer`）以下划线开头
- [ ] 随包 `mmdm/ops.pyi` 由**同一个生成器**产出（stub 形态：函数体 `...`、不含 `_call`），`tools/package_docs/ops_stub.py` 那份渲染器删除，打包判据改跟
- [ ] 导出 `--api-json` 的形状不变（逐字节）：注解不进导出
- [ ] 三档全绿；`one_call_cost` 基准读数贴出来（上限 20 us）
