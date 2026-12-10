# 10: Python API 文档重写

Parent: ../spec.md

**What to build:** 散文重写到 60 行以内，只留怎么调那一段、脚本与插件那几节（按决定保留）、以及逐条算子。退出码表与那张四行表移出 Python 文档；九种参数类型那段话删除；writes 与 data 的小语言换成每段一句它写什么加一个用 Python 类型写的答案形状；架构词（调用口、作用域、宿主、前端、模块入口、作业）消失，但可写面的事实留在每一段。入口表只留 ops、undo_group、callback 三行且没有要会话那列；拒绝表只剩一行。渲染器与打包判据跟改，包内文档与 SKILL 索引随章节自动跟。

**Blocked by:** 02, 05, 06, 08, 09

**Status:** resolved

- [x] 散文里不再出现 invoke_operator、scope、command、退出码表、九种参数类型、可写面这个词的解释、调用口 / 宿主 / 前端 / 模块入口 / 作业
- [x] 每条算子那一段有一句它写什么，答案形状用 Python 类型写
- [x] 入口表三行且没有要会话那列；拒绝表一行
- [x] 包内 PYTHON-API.md 由这一份渲染，打包文档判据绿，散文不超过 60 行
- [x] SKILL.md 的章节索引按首句自动跟，没有手改

## Comments

分支 `pas-10`；认领 `5035340e`，正文 `d1b06299`（10 个文件，157 增 404 删）。

读数：

- `mise run build` 过（两份二进制都重建）。
- `mise run test --tier fast -j 12`：719/719 绿，53.7s，跑在 `d1b06299`（dirty=no）。
- `mise run test --tier self-test -j 12`：392/392 绿，138.0s。
- 渲染：`build/mmdm.exe --api-json` 的 payload 跑 `api_doc_text` / `api_doc_problems`，`prose_lines() == 57`（改前 118，上限常量 120 → 60），`problems == []`，文档 806 行；`build/mmdm_gui.exe --api-json` 的 payload 同样 `problems == []`。
- 打包面：`mise run portable-build` 过；`mise exec -- python tools/portable/pack_portable.py --stage-only` 过；`python tools/portable/check_portable.py --root build/dist/stage/MikuMikuDream-0.1.0-win64-portable` rc=0，其中 `docs/PYTHON-API.md == that exit`（逐字节，63 个可见算子、129 条参数）、`python_scripts/mmdm/ops.pyi == that exit`、`docs/PYTHON-API-INTERNAL.md == that exit`（32 个内部算子）、`docs/SKILL.md == that exit`（74 行指针，逐段落在标题上）、`docs/CONTROL-PORT.md == that exit`。
- 导出形状：`python_module.entries` 三行 `ops` / `undo_group` / `callback`（`needs_context` 那格仍在导出里，只是文档不再渲染它），`python_module.refusals` 一行 `{"exception":"OperatorError","base_class":"RuntimeError","when":"the operator took the call and judged no: it answered that it did nothing"}`，`exit_codes` 那一块一字未动。
- grep 散文（`tools/package_docs/api_doc_prose.md`）：`invoke_operator`、`scope(`、`exit code`、调用口 / 宿主 / 前端 / 模块入口 / 作业 / 作用域 都是 0 处；`command` 只命中内置脚本那一节里的文件名 `commands.py`。

偏差：

- `callback` 的 summary 改写成 `wrap one function something else calls later, and report its failure once`：沿用旧句子会把 `scope` 这个词带进渲染出的入口表，与 S11 相悖。`ops` 与 `undo_group` 的 summary 逐字未动（`ops` 是新写的那句）。
- `docs/agents/operator-usage.md` 第 5 行（Python 面）跟改；第 31 行 `refusals` 的形状与第 60 行「包内文档 `writes:` 之后那行 `data:` 由它渲染」两处也跟改，因为它们讲的正是这次变了的形状，不改就是假话。`--api-json` 的其余部分未动。
- 删掉 `api_doc.py` 里没人读的标题常量（`API_DOC_TITLE`、`SCRIPTS` / `SYS_PATH` / `BUILTIN_SCRIPTS` / `PLUGINS` / `FRONT_END` / `PYSIDE6` / `CODES`）与 `prose_forms.py` 里再没有散文使用的 `{{exit_code:…}}` 内联类（它的唯一读者是退出码表）。`prose_forms.py` 里没有「四种拒绝」的字眼，只有这一处 exit code 语义。
- 历史那三条按声明组合：`push_checkpoint` → `Edits the history.`，`undo` / `redo` → `Edits the document, moves the view and edits the history.`。
- 答案形状写成 `{"键": 类型}`：object 字段带声明时是嵌套的 `{…}`，list 字段写 `list`（本仓没有声明元素的列表），声明了 shapeless 的格写 `dict`（两份二进制都没有这种格）；`one_key_two_kinds` 不再进文档（同样一处都没有）。参数表的 type 列直接复用 `ops_stub.PARAM_ANNOTATIONS`，没有第二张表。
- 判据：入口表只剩「有没有这一行」，`entry-session` 那条随列一起删；拒绝表改判 `raised when` 那一格；每段算子判「有没有那句它写什么」（`writes-line-missing`）与「答案形状与导出是否一致」（`answer-drift`）。
- SKILL.md 与 PYTHON-API-INTERNAL.md 都是渲染出来的，没有手改；`tests/` 一个字节没动——两档全绿说明没有判据钉着旧文档形状。
- 注释：`api_doc.py` 新写两条（「写什么」这一句按声明组合的来历、答案形状按 Python dict 写的理由），其余注释按原样。

