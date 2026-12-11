# 14: ops.pyi 换成真类型（保守方案）

Parent: ../spec.md

**What to build:** 只把随包 `mmdm/ops.pyi` 从 `dict[str, Any]` 换成真类型：闭集参数是 `Literal[...]`，可选参数 `| None = ...`，返回值是真的 `TypedDict`（按声明的答案形状嵌套生成）。运行时不动（仍是 C 造的 PyCFunction），docstring 不动，随包 API 文档不动。

**Blocked by:** 13（实验，不合并；本票与它无关，只是把同一批事实写进静态面）

**Status:** ready-for-agent

背景：运行时给真注解要把算子换成 Python 函数，代价是每调用约 +0.3–0.5 us（见票 13 的实验分支）；主分支不走那条路。但没有理由让编辑器与类型检查器继续只看 `dict[str, Any]`——同一份导出已经带着参数类型、闭集取值与答案形状，静态面可以一次说清。

- [ ] `ops.pyi` 里每条算子的返回注解是真的 `TypedDict` 类（嵌套按声明的答案形状；可选键用 `NotRequired`），不是 `dict[str, Any]`
- [ ] 带取值表的参数是 `Literal[...]`；可选参数写成 `<类型> | None = ...`
- [ ] 仍在同一个渲染器里生成（tools/package_docs/ops_stub.py），不新增名字/类型清单；`--api-json` 与运行时一个字节不动
- [ ] 打包对账（包里那份 == 同一份导出渲染的那份）与名字集合判据照旧绿；`mmdm/ops.pyi` 能通过语法解析（能装到类型检查器就再跑一次）
- [ ] fast / self-test / full 三档全绿
