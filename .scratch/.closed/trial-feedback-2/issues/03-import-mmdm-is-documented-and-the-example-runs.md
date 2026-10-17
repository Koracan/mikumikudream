# 03: import mmdm 进文档，那段示例原样可跑

**What to build:** 全仓第一份说清"每个脚本以 `import mmdm` 开头"的文档，配一段**原样可跑**的示例（用的是票 02 之后的返回类型，所以它必须等 02 落地）。包装程序的 `py` 用法行补一句同样的意思。判据是"把文档里那段示例原样喂给 `py`"必须跑通——文档自己被执行一遍，而不是靠散文。今天这条常识全仓零命中，试用为此白烧了一轮 NameError。

**Blocked by:** 02

**Status:** done（合入 3e28186：实现 38e4ff6，票面收账 effe00a；验收证据见文末 ## Comments）

- [x] 文档里那段示例**原样**（不改一个字）喂给 `py` 能跑通；判据从一次真跑里读结论 —— `tests/test_98_mcp_can_act.py` 的 `TheDocumentedExampleReallyRunsTest`：从 `--api-json` 渲染出文档（同一份渲染器）、取出 `## The module` 下第一个围栏块、逐字喂给包装程序的 `py`（指向那台离屏窗口的数据根），判 rc=0 / `exit_code=0` / 不拒 / 无 traceback / 真的跑在会话上
- [x] 那句散文住生成器拥有的那一节（`## The module`）；SKILL 仍然只是指针，不许长出第二张表（既有双向判据继续绿）—— 散文与示例都加在 `tools/api_doc.py` 的 `## The module` 那一节里；`tools/skill_prose.md` 一个字没动，SKILL 的行号区间由同一趟的 `skill_doc.py` 从同一串字节重算（`test_84_api_json_exit` 里的 `TheSkillDocumentTest` / `TheSkillPointerCounterProofTest` 绿）
- [x] `py` 的用法行补一句同样的意思，不新开第二份说明 —— `mcp/mmdm-mcp.py` 的 `usage_text()` 与文件顶部那张动词表
- [x] 反证：把示例里的 `import mmdm` 摘掉 ⇒ 判据必须红并点名那个 NameError —— 红得有名有姓：`rc=1`、`NameError: name 'mmdm' is not defined`；散文与用法行那两条仍绿（红只落在该红的那几条上）
- [x] 产品字节：否（改的是渲染器里的散文/示例、包装程序的一句用法、与判据）

## Comments

**分支** impl/tf2-client，**提交** 38e4ff6（trial-feedback-2 03：import mmdm 进文档，那段示例原样可跑），基于 da59248（票 02 复核补丁）之上。

**落地的东西**（三个文件，182 行增 / 2 行删）

1. `tools/api_doc.py`
   * 新的常量：`API_DOC_CODE_FENCE = "```"`、`API_DOC_CODE_FENCE_LANG = API_DOC_CODE_FENCE + "python"`、`API_DOC_MODULE_EXAMPLE_LEAD`（那几句散文 + 那个围栏块）。**渲染与判据读的是同一对常量**（判据按"这一节下第一个围栏块"读示例）。
   * `## The module` 那一节里，原有一句（"Both entries … return the result dict"）之后插进那段（英文）：
     * "Every script starts with import mmdm: the module is embedded in that binary, so there is nothing to install. The two-line script below is the shortest one that really runs:"
     * 围栏块 `python`：`import mmdm` / `print(mmdm.session.state()["frame"])`（票 02 之后的返回类型：会话命令返回解析好的对象，直接下标）。
   * 新的 reader `api_doc_module_example(text)`：`## The module` 那一节里**第一个**围栏块的内容（行序原样、围栏那两行不算）。判据喂给 `py` 的就是这里读出来的那几行。
2. `mcp/mmdm-mcp.py`：`usage_text()` 的 `py` 那一条后面加两行（"Every script starts with import mmdm: the module is embedded in the mmdm.exe in this package, so there is nothing to install"），文件顶部那张动词表里 `py` 那一行补同一句（中文注释里）。不新开第二份说明。
3. `tests/test_98_mcp_can_act.py`：新加 `rendered_api_doc()` 与 `TheDocumentedExampleReallyRunsTest`（五条判据，复用那台离屏窗口 ⇒ **不新起窗口**，预算仍 3）。

**判据的五条**（`## The module` 那一节是它们的共同入口）

* `test_the_example_is_a_fenced_block_under_the_module_heading`：正控 —— 那一节在、围栏块读得出来、而且是**两行脚本**；
* `test_the_prose_says_every_script_starts_with_import_mmdm`：散文说了这层意思（判意思，不判措辞逐字；示例那个块与表格行不算散文）；
* `test_the_example_itself_imports_mmdm`：与上一条**分开判** —— 示例里就有那一行；
* `test_that_very_example_runs_on_the_live_session`：把会话先开起来（`new_project` + `open_model` + `open_motion`，与别的类同一套做法）并停在一个**不是刚才那个**的帧上（7），然后把文档里那两行**原样**喂给 `py` ⇒ `rc=0`、`exit_code=0`、`refused=false`、`traceback` 空、`state.has_session=true`、`state.frame=7`、印出来的那个数就是 7（判完把帧还回原处）；
* `test_the_py_usage_line_says_the_same_thing`：包装程序自己那份用法（`mmdm-mcp` 不带参数 ⇒ stdout 那份用法，rc=0）里也有同一句。

**绿（原始输出）**

```
$ mise exec -- python -m unittest -v tests.test_98_mcp_can_act.TheDocumentedExampleReallyRunsTest
test_that_very_example_runs_on_the_live_session … ok
test_the_example_is_a_fenced_block_under_the_module_heading … ok
test_the_example_itself_imports_mmdm … ok
test_the_prose_says_every_script_starts_with_import_mmdm … ok
test_the_py_usage_line_says_the_same_thing … ok
Ran 5 tests in 5.160s
OK
```

验收 1：

```
$ mise run test --no-build --pattern "test_98_mcp_can_act.py"
[RESULT] passed 33, failed 0, errored 0, skipped 0, unknown 0
[FILE] …\build\test-results\20261008T184620Z-pattern-j8.txt
[MODULE] module=test_98_mcp_can_act cases=33 blocks=1 window_cold_starts=3 window_cold_start_budget=3
[OK] tests
```

（预算 3 没涨：这一族一条窗口都没新起，它用的是 setUpModule 那台离屏窗口 + 包装程序。）

验收 2：

```
$ mise run test --no-build --pattern "test_84_api_json_exit.py|test_97_mcp_skeleton.py"
[RESULT] passed 131, failed 0, errored 0, skipped 0, unknown 0
[FILE] …\build\test-results\20261008T184713Z-pattern-j8.txt
[OK] tests
```

（`test_84_api_json_exit` 里含 `TheSkillDocumentTest` / `TheSkillPointerCounterProofTest`：SKILL 仍只是指针、它那些行号区间与那份文档对得上。）

**反证（三次：红 → 还原 → 绿）**

改的只有一处：把渲染器里那段示例的 `import mmdm` 摘掉（别的什么都不动）。

```
$ mise exec -- python -m unittest -v tests.test_98_mcp_can_act.TheDocumentedExampleReallyRunsTest
test_that_very_example_runs_on_the_live_session … FAIL
AssertionError: 1 != 0 : the documented example did not run under py (rc=1): {…"text":"","traceback":"Traceback (most recent call last):
  File \"<console>\", line 1, in <module>
NameError: name 'mmdm' is not defined\n",…
test_the_example_is_a_fenced_block_under_the_module_heading … FAIL
AssertionError: 1 != 2 : the documented example is not the two-line script it says it is: ['print(mmdm.session.state()["frame"])']
test_the_example_itself_imports_mmdm … FAIL
AssertionError: 'import mmdm' not found in ['print(mmdm.session.state()["frame"])'] : the documented example does not start with the import line it is told to use
test_the_prose_says_every_script_starts_with_import_mmdm … ok
test_the_py_usage_line_says_the_same_thing … ok
Ran 5 tests in 5.277s
FAILED (failures=3)
```

还原（同一份示例回到两行）：

```
Ran 5 tests in 5.043s
OK
```

（那一次真跑把 NameError 原样带出来了 —— 判据的失败信息里就有它；`rc=1` 是"判定否"那个码，不是拒绝。）

**没做／边界**

* **`test_84b`（打包那一份文档与 SKILL）与 `test_15`**：这两个要便携包（`mise run pack`），这一轮没做 —— 渲染器这一侧的两向对账（`api_doc_problems(payload, text) == []`）与 `test_84_api_json_exit` 都绿，包内那一份要等全量档。
* **`tools/skill_prose.md` 一个字没动**（SKILL 仍然只是指针；票 04 的分工不在这里长第二张表）。
* **票 02 那一半**（会话命令返回数据）在本分支的 da59248 / c2e9620 里；这段示例用的就是票 02 之后的下标访问。
