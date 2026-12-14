# 16: 随包的 API 文本让位给 Python

Parent: ../spec.md

**What to build:** 让 Python 自己成为算子的说明书，随包文本只留一份 SKILL.md：

1. 删 `tools/package_docs/api_doc_internal_prose.md` 与 `tools/package_docs/api_doc.py`、`api_doc_internal.py`（随包的 `PYTHON-API.md` 与 `PYTHON-API-INTERNAL.md` 一起消失；内部算子在 Python 里就是 `dir(mmdm.ops)` 里带 `_` 的名字）。
2. 删 `tools/package_docs/api_doc_prose.md`，其中仍然有用的话（怎么调、答案与失败、脚本与插件、窗口与两种预览）并进 `tools/package_docs/skill_prose.md`，不重复已在那里的段落。
3. `SKILL.md` 不再渲染 `PYTHON-API.md` 的标题骨架与行号指针，只渲染可见算子的名字加截断的 summary，一行一条，最简：

```
- camera_key: read one key of the scene's own camera track at (frame)
- camera_set_key: insert or replace one camera key of the scene's own track at frame, leaving every other camera key untouched
```

   一条一行、按名字排序、一条一句（第一个句号截断）并有长度上限；参数、答案形状、写什么不再进文本——`help(mmdm.ops.<名字>)` 给。
4. 生成器先补上这件事：每条算子的 docstring 末尾加一条 `Returns:` 行，内容就是同一棵声明树的平铺 Python 类型表达式（与今天随包文档里那一行同一个渲染器），并把同一个字符串设成该答案类自己的 `__doc__`，于是 `help()` 一次读完签名、说明与答案形状。
5. 打包与判据跟改：清单只留 SKILL.md（与 README、CONTROL-PORT.md），`check_portable_docs` 删掉两份 API 文档的判据、把 SKILL.md 的判据改成新格式（名字集合 == 可见算子、一行一条、截断规则逐条对上），stub 与 py.typed 的判据照旧。
6. 用例与 agent 文档跟改：`test_34_packaged_api_doc`、`test_100`（fast 档，今天判的是 api_doc 的 problems）、`test_16`、`test_11` 的文档清单、`mise-tasks/api-internal.py`（它只服务那份内部文档；删任务，或改成从 `--api-json` 过滤的三行工具，二选一并在报告里说明）、`docs/agents/operator-usage.md`、`docs/build/portable.md`。

**Blocked by:** 13、15

**Status:** resolved

- [ ] 包里不再有 PYTHON-API.md 与 PYTHON-API-INTERNAL.md；`api_doc*.py` 与两份 prose 源删除
- [ ] `help(mmdm.ops.<名字>)` 一次给出签名、每条参数一句、写什么、`Returns: {...}`；答案类的 `__doc__` 同一条
- [ ] SKILL.md 只有一份散文 + 一行一条的可见算子清单（名字加截断 summary），没有行号指针、没有标题骨架
- [ ] 清单、判据、用例、agent 文档全部跟改；`--api-json` 逐字节不变
- [ ] fast / self-test / full 三档全绿；打包那一趟绿

## Comments

- 平铺表达式由 `src/io/declared_shape.cpp` 的 `declared_python_expression` 渲染，读同一次 `declares_data` 写出的 `DeclaredNode` 树；`api_document.cpp` 的 data 格是同一棵树上的另一份渲染（JSON 而不是 Python 表达式），两者不共用函数。kind 到 Python 词的映射只剩一份（`python_type_name`），`python_ops_source.cpp` 的注解也用它，于是 stub 里 `world` 这类「列表装列表」从 `list[_typing.Any]` 变成 `list[list]`。
- docstring 末尾一行 `Returns: <表达式>`，同一个字符串写成答案类的 `__doc__`；stub 只带 docstring，不带那条赋值。
- SKILL 清单：先截到第一个 `:` 或 `.`（票里那两行样例正是冒号前的片段），还超长再截到词边界加 `…`，上限 120 字符；63 行里 5 行带 `…`。顺序就是导出顺序（导出本身是字典序）。
- `mise-tasks/api-internal.py` 删除：它只服务那份内部文档，`--api-json` 里 `visible` 为 false 的名字已经够读。
- `dir(mmdm.ops)` 有 261 个名字（63 个可见函数、32 个内部算子、164 个 `_XxxAnswer`、`_call`、`_typing`），所以 SKILL 写的是「不以 `_` 开头的都是可见算子，`__all__` 就是那一份」，而不是「dir 列可见名字」。
- 用例：删 `test_34`（20 条）与 `test_100` 的两条文档判据；加 `test_187`（4 条）与 `test_100` 的三条清单判据。fast 730 -> 735，self-test 392 不变，full 799 -> 784。
