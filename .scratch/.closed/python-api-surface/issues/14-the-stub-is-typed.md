# 14: ops.pyi 换成真类型（保守方案）

Parent: ../spec.md

**What to build:** 只把随包 `mmdm/ops.pyi` 从 `dict[str, Any]` 换成真类型：闭集参数是 `Literal[...]`，可选参数 `| None = ...`，返回值是真的 `TypedDict`（按声明的答案形状嵌套生成）。运行时不动（仍是 C 造的 PyCFunction），docstring 不动，随包 API 文档不动。

**Blocked by:** 13（实验，不合并；本票与它无关，只是把同一批事实写进静态面）

**Status:** resolved

背景：运行时给真注解要把算子换成 Python 函数，代价是每调用约 +0.3–0.5 us（见票 13 的实验分支）；主分支不走那条路。但没有理由让编辑器与类型检查器继续只看 `dict[str, Any]`——同一份导出已经带着参数类型、闭集取值与答案形状，静态面可以一次说清。

- [x] `ops.pyi` 里每条算子的返回注解是真的 `TypedDict` 类（嵌套按声明的答案形状；可选键用 `NotRequired`），不是 `dict[str, Any]`
- [x] 带取值表的参数是 `Literal[...]`；可选参数写成 `<类型> | None = ...`
- [x] 仍在同一个渲染器里生成（tools/package_docs/ops_stub.py），不新增名字/类型清单；`--api-json` 与运行时一个字节不动
- [x] 打包对账（包里那份 == 同一份导出渲染的那份）与名字集合判据照旧绿；`mmdm/ops.pyi` 能通过语法解析（能装到类型检查器就再跑一次）
- [x] fast / self-test / full 三档全绿

## Comments

分支 pas-14，提交 `tools: the packaged stub is typed`。改的只有两处：`tools/package_docs/ops_stub.py`（渲染器与形状判据）与 `tools/portable/check_portable_docs.py`（把形状判据接进 stub 那一条）。`src/` 一个字节没动，`--api-json`、docstring、随包 API 文档都没变。

读数：`mise run build` 绿；`./build/mmdm.exe --api-json | sha256sum` = 672bbc9e9d20…549ff，与基线 `build/api-after-visibility.json` 同一个 sha256；fast 723/723、self-test 392/392、full 792/792；stub 1285 行、63 条签名、102 个 TypedDict 类，`ast.parse` 通过；`pack_portable.py --stage-only` + `check_portable.py` 退出码 0（144 条 [OK]、0 条 [FAIL]），stub 那条字节、名字集合与形状三项都绿。

与票的出入：今天的导出里 95 条算子（63 条可见）都有 `data` 格、都有键，`shapeless` 全为空，所以「1 条算子没有 data 格」不成立；那条分支照导出实现（写 `api_doc` 对同一格写的那个词），今天一张都没走到。`Literal[...]` 只给 `text` 参数：`switch` 的 true/false 是布尔的两种拼法、`curves` 的名字是那个字典的键，收成 Literal 就是假话。`move_model` 的答复有一个键叫 `from`，类体里写不下，那个类用 `TypedDict` 的函数写法，键名不改。

本机没有 mypy/pyright（也没装），所以没跑类型检查器；换成形状判据：它按语法树读包内那份 stub，把每个类的键集合与导出逐个对上（另有一组改坏探针证明它会红）。

`mmdm/py.typed`（PEP 561）本票没加：需要另开一票，代价是 `pack_portable.py` 多写一份生成的标记文件并进清单、`check_portable_docs.py` 的白名单与判据各多一条、`ops_stub.py` 多一个路径常量；`src/` 不用动。

补记：票 13 合并进主分支之后，随包 stub 改由算子模块的生成器直接写出（同一个生成器、stub 形态），
`tools/package_docs/ops_stub.py` 与它的形状判据随之删除——本票那套类型化的结论被票 13 原样接了过去，
只是换了产出它的人。这里留作记录，不再有活的代码。
