# 13: 算子就是 Python 函数，签名就是签名

Parent: ../spec.md

**What to build:** `mmdm.ops` 上的每一条算子是模块初始化时按注册表生成的**真 Python 函数**：`inspect.signature` 给出带注解的签名，返回值注解是真的 `TypedDict` 类，闭集参数是 `Literal`，docstring 只留散文（summary、每条参数一句、它写什么）。类型只在一处派生：同一个生成器既喂运行时，也喂随包 `mmdm/ops.pyi`。

**Blocked by:** 12

**Status:** resolved（实验分支，不进主分支）

背景：今天算子对象是 C 造的 `PyCFunction`。CPython 对 C 函数不给注解（`inspect._signature_fromstr` 遇注解直接 `ValueError: Annotations are not currently supported`，`PyCFunction` 没有 `__annotations__`），于是签名只能是名字与默认值的文本、答案只能是散文。要真签名真答案，函数必须由 Python 的 `def` 造出来；仍守 ADR 0028（由注册表建立，不扫源码、不另写名单）。

- [ ] `inspect.signature(mmdm.ops.set_frame)` 返回带注解的签名；`__annotations__` 与 `typing.get_type_hints` 给出真类型（`int` / `Literal[...]` / `TypedDict` 子类）
- [ ] 每条算子的返回值注解是真的 `TypedDict` 类（嵌套按声明的答案形状生成；今天 0 个可选键、0 条 shapeless 之外的情形不需要 `NotRequired`）
- [ ] 可选参数注解写成 `<类型> | None = None`，必填参数无默认值；拼错名字/漏传必填由 CPython 报 `TypeError`（C 里手写的点名检查随之删除）
- [ ] docstring 只剩散文：summary、每条参数一句、它写什么；答案形状不再以文字重复
- [ ] `mmdm.ops.__all__` 仍是 63 个可见名，`dir()` 的公开名仍是那 95 个；私有名字（`_call`、`_typing`、`_...Answer`）以下划线开头
- [ ] 随包 `mmdm/ops.pyi` 由**同一个生成器**产出（stub 形态：函数体 `...`、不含 `_call`），`tools/package_docs/ops_stub.py` 那份渲染器删除，打包判据改跟
- [ ] 导出 `--api-json` 的形状不变（逐字节）：注解不进导出
- [x] 三档全绿；`one_call_cost` 基准读数贴出来（上限 20 us）

## Comments

做完了，但**按调度决定不进主分支**：产物在 `experiment/ops-as-python-functions`（`8f8dd3fa`…`9d0c39ba`，基于 `0c500b2a`），三档全绿（fast 730/730、self-test 392/392、full 799/799），导出逐字节不变（sha256 `672bbc9e…`）。

做了什么：一个生成器（`src/host/python_ops_source.cpp` 加共用的声明树 `src/io/declared_shape.cpp`）按注册表拼出整份 `mmdm.ops` 源码，运行时 exec 进模块字典，`_call` 是唯一的 C 入口；函数是真的 `def`，参数注解是真类型、闭集是 `Literal`、返回是真的 `TypedDict`；`--python-stub` 打印同一生成器的 stub 形态，随包 `mmdm/ops.pyi` 由它写出，`tools/package_docs/ops_stub.py` 删除。

实测（背靠背两趟，取 median）：

- 单次调用**没有**预期的 +0.3–0.5 us：`_no_op` 0.60 → 0.70 us（+0.1），真实算子臂反而快 0.3–1.2 us（旧的 C 路径要先按名字扫一遍关键字）。
- 真正的代价在进程启动：`mmdm python <只 import mmdm>` 111 → 167 ms（+55 ms，约 23 ms 是 `import typing`，其余是编译执行约 2000 行源码、95 个 def、164 个 TypedDict）。

主分支改走保守方案（票 14）：运行时与 docstring 不动，只把随包 `mmdm/ops.pyi` 换成真类型（`Literal` 加 `TypedDict`，102 个答案类）。

以后重新评估这条实验时看这里的两行代价与三档读数即可，票的正文与验收清单都在。
