# 06: 撤销的一层叫 undo_group

Parent: ../spec.md

**What to build:** scope() 改名 mmdm.undo_group()，叙述只说一次撤销的一步。已经开着一步时再开报错，而不是悄悄加入；@mmdm.callback 包住的函数在已经开着的一步里加入，不报错。这处不对称写进 docstring：前者是用户的选择，后者是菜单行、插件行、脚本收尾本来就有的那一步。

**Blocked by:** 02

**Status:** resolved

- [x] 一条脚本的两次写落成一步撤销（脚本自己那一层就是这一步，见 Comments 第 1 条）
- [x] 一步里再开 undo_group 报错，且这一层照旧收尾、没有留下半格
- [x] 一步里调用包装过的函数不报错，它写的东西进这一层
- [x] 三条各有用例

## Comments

分支 pas-06，基于 d3a7a51e。提交：`28a58b0e` docs: claim ticket 06；实现收在 host: undo_group is one step and refuses a second；票的状态与下面这段读数在那之后的一次登记提交里。

新文件 `tests/modules/test_184_undo_group_is_one_step_and_refuses_a_second.py`（三个用例）。实现：`mmdm.undo_group()` 走新加的 `CommandFront/SessionHost::open_a_new_scope()`（空答案 = 已有一层开着，这一层不开），包装器仍走 `open_a_scope()` 的加入那一条；`scope()` 一个字节没动。模块入口表加了一行 undo_group；`docs/glossary/operator-layer.md` 的「作用域」词条把 Python 名字改成 `mmdm.undo_group()`，并从定义与 _Avoid_ 里去掉「进第二层是加入」。

读数（本工作树，全部自己跑过）：

- `mise run build`：绿。
- `mise run test --tier fast -j 6`：passed 720 / failed 0 / errored 0 / skipped 0（读数 20261210T185156Z-fast-j6；717 条既有加 3 条新）。新模块逐条：`test_one_script_is_one_step_and_one_undo_brings_both_writes_back` pass 0.745s、`test_a_second_step_is_refused_and_the_open_layer_still_closes` pass 0.737s、`test_a_wrapped_function_joins_the_step_it_is_called_in` pass 0.665s（整模块 rc=0，2.5s）。
- `mise run test --tier self-test -j 6`：passed 392 / failed 0（读数 20261210T185449Z-self-test-j6）。
- 临时脚本 `build/tmp_undo_group.py`（未提交）：`./build/mmdm.exe python build/tmp_undo_group.py` 打印 `REFUSED type=OperatorError runtime=True sentence=mmdm.undo_group(): one undo step is already open, so this one opened nothing`，之后脚本照旧写到 frame=11 并打印 `STILL RUNNING frame=11`，rc=0。
- `./build/mmdm.exe --api-json` 的 python_module.entries：新行 `{"name": "undo_group", "needs_context": true, "summary": "hold one undo step open for as long as a block runs, so the writes inside it go back together on one undo"}`，scope 与 command 两行照旧。

口径与偏差：

1. 票面自相矛盾：Implementation Decisions 的「已经开着一步时再开，报错而不是加入」加上 Further Notes 的「菜单行、插件行、脚本收尾本来就都在一步里」，读出来是「脚本自己那一层就是一步，脚本顶层写 undo_group 必被拒」；而 spec 的 Solution 代码块与本票第一条用例要求 `with mmdm.undo_group():` 在脚本里开出来。每个脚本入口（cli/script_entry.cpp、gui/script_entry.cpp、控制端口的 run_script、窗口控制台行）都在整段脚本外开一层，后者在今天开不出来。经 lead 定口径，以规则为准：用例 a 写成「脚本自己那一层就是一步：脚本里写两次，撤销一次两处都回去」（不出现 undo_group），用例 b 正是脚本顶层的一次 undo_group。spec 的代码块没有改，留给用户验收时决定要不要回头改那句例子。
2. 用例 b 判的是类与句子：`type(failure) is mmdm.OperatorError`、`isinstance(failure, RuntimeError)`、句子里有 "already open"；同一次请求里被拒之后还写了第三次，收尾时那一层仍只推一格，撤销一次把两次都带回去，即没有半格。
3. 用例 c 用的包装器是今天还叫 `mmdm.command` 的那一个；票 05 改名 callback 时，这个文件里有一行要跟着改。
4. 边界外的两处改动（lead 同意）：`tools/package_docs/api_doc.py` 的 `API_DOC_ENTRY_SECTIONS` 把 undo_group 并进现有 "scope and command" 段的映射；`tools/package_docs/api_doc_prose.md` 在那一段加一句讲 undo_group 的话（散文 117 -> 118 行，仍在 120 行上限内）。不这么做的话，新入口没有介绍段，test_100 的 api_doc_problems 会红；票 10 会重写这段散文。
5. 没有动 `kModuleDoc`（help(mmdm) 的散文里没有 undo_group 一段）：票 10 重写散文，undo_group 自己的 docstring 与模块入口表已经有它。
