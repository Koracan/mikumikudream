# 02: 会话命令返回数据，不返回数据的文本

**What to build:** `mmdm.session.state()` 与其余会话命令返回**解析好的对象**，`log()` 保持返回字符串列表。今天它们返回的是那串 JSON 的**文本**，所以试用里 `state()["frame"]` 报的是 "string indices must be integers"，而 agent 得记住"哪一条要 json.loads、哪一条不要"。解析失败是**具名拒绝**（既有那条 `ContextRefused` 的路）：那串字节是同一个可执行文件自己拼的，解析不了就是 bug，不退回一段文本。

**Blocked by:** None（can start immediately）

**Status:** done（合入 3e28186：实现 c2e9620 + 复核补丁 da59248，票面收账 3981ad1；验收证据见文末 ## Comments）

- [x] `state()` 与其余会话命令在脚本里直接当对象用（下标、键访问都行）；`log()` 仍然是字符串列表 —— 控制台与脚本入口两条缝上都有判据（直接下标、改东西那条命令**自己那条**返回值、log() 的 list of str）
- [x] 规则只有一条（会话命令返回数据）；"返回 JSON 文本"那句从包内文档里消失，包内文档与机器可读出口仍然同源、双向对账 —— 如实说明：**那句字面的话全仓本来就不存在**（扫了三遍：JSON text / JSON 文本 / json.loads(mmdm.session…）；实际改/加的是**两处**（见 Comments）：`mmdm.session.__doc__` 那一句，以及包内 `docs/PYTHON-API.md` 的会话命令一节里**新加**的一条规则（那一节原本对返回值一个字都没说）。对账仍绿：`test_84_api_json_exit.py` passed 103 / failed 0
- [x] 解析失败那条路具名，并且有一条判据能把它造出来（可控注入，不靠真信号）—— `$MMDM_SESSION_STATE_JSON`（照 `$MMDM_CONTROL_PORT_MODAL` 的先例）；句子里点名 `session.state:` 与 "it produced is not one JSON object"。**"不是一份对象"两种拼坏法各一档**：读不开的文本（截断的一份对象）与**读得开但那不是对象**的文本（`[1,2]` ⇒ 复核时补的 `PyDict_Check`）
- [x] 既有调用方与判据全部重锚；反证：把返回值改回文本 ⇒ 必须红 —— 重锚四处（test_91 两处、test_28 一处、test_15 一行）；反证做了两次（成功那一步改回文本 / 整条解析都不做），两次都红并点名 "string indices must be integers, not 'str'"，摘掉之后转绿
- [x] 产品字节：否（本票只动 C++ 一处 helper + 一处 docstring + 判据 + 一份渲染器里的散文；没有一个产物字节）

## Comments

**分支** `impl/tf2-client`，**提交** `c2e9620`（`trial-feedback-2 02：会话命令返回数据，不返回数据的文本`），基于 `3a3f124`（票 01）之上。

**落地的东西**（七个文件，194 行增 / 29 行删）：

- `src/cli/embedded_python.cpp` —— 新增共用 helper `session_state_object(name, produced)`：那串状态文本喂给**运行期那个解释器自己的 json.loads**（`PyImport_ImportModule("json")` + `loads`），交回解析好的对象；解析不了（或 json 模块不在）`PyErr_Clear()` 之后按 `ContextRefusedError` 具名拒绝，那句句子只写一处（`not_one_json_object_refusal()`）。两个调用点改成它：`state()` 那条与最后那条通用路径（`result.state_json`）。`log()` 一个字没动。`mmdm.session.__doc__` 跟着改。
- `tools/api_doc.py` —— `API_DOC_SESSION_LEAD` 里**新加**三行：会话命令返回数据（解析好的对象，直接下标 `state()['frame']`），`log()` 是唯一例外（字符串列表）。那份包内 `docs/PYTHON-API.md` 是同一个渲染器出的（打包时同一趟、同一个出口），所以文档与机器可读出口仍是**一份来源**；SKILL 那些行号指针也是同一趟按同一串字节数的，跟着自动重算。
- `tests/test_91_console_and_executor.py` —— 判据（见下）+ 两处重锚。
- `tests/test_28_gui_screenshot.py` —— 控制台回显改按 repr 求值（`ast.literal_eval`），顺手删掉随之不用的 `import json`。
- `tests/test_15_packaged_acceptance_extended.py` —— **一行**重锚（那个文件是另一条 lane 的地盘，见下）。
- `tests/test_98_mcp_can_act.py` —— 顺手补漏：`relay_once()` 还在半关，摘掉（tech lead 的补充指示）。
- `tests/run_all_collect.py` —— `test_91_console_and_executor` 的窗口预算 32 → **34**（两笔都是注入那两次：各自设了 `$MMDM_SESSION_STATE_JSON`，注入是启动时从环境里读的，所以两种拼坏的文本各需一次真跑；那两个窗口与任何别的运行都共不了，也没有哪一次既有冷启能顺手带上它们）。

**判据一／控制台与脚本入口（复用既有窗口，零新增冷启）**

- `TheConsoleDrivesTheSessionInFrontOfTheUserTest.test_reading_the_state_back_from_the_console_agrees_with_the_window`：`mmdm.session.state()["frame"]` / `["selected_bone"]` 直接下标（不再是 `json.loads(...)`），并与那一行的窗口 [STEP] 读数比；新加两条 op：`log()` 的 kind（`list True`）与**改东西那条命令自己那条**返回值 `mmdm.session.set_frame(9)["frame"]` ⇒ 屏幕上是 `9`、同一行的窗口读数也读到 `frame=9`。
- `TheScriptEntryGetsItsOwnSessionTest`：`DRIVE` 那份脚本里的 `json.loads` 包装删掉（`def state(): return mmdm.session.state()`），末尾多印两行 `DATA dict 3` 与 `LOG list True`，由新判据 `test_a_session_command_hands_data_back_and_log_hands_strings` 读。

**判据二／那条具名拒绝（`TheUnreadableStateTextIsRefusedByNameTest`，注入；本票唯一新增的一次窗口）**

一次真跑，三条 op：`import mmdm` / `mmdm.session.state()` / 一条把拒绝接住再印出来的 op。读数：

```
row2 ok=1 status=ok      log_delta=1      # import mmdm
row3 ok=0 status=refused log_delta=1      # 注入之后的 state()
   msg: python console (20 bytes of code): session.state: the text it produced is not one JSON object
        (this front end builds that text itself, so that is a bug, not a caller error); it is refused
        rather than handed back as text
   state: {'frame': '0','undo_depth': '0','undo_cursor': '0','selected_bone': '-1','bones': '4', ...}
row4 ok=1 status=ok                       # 接住那条拒绝
   msg: python console (156 bytes of code): REFUSED 2 ContextRefusedError WHY session.state: the text
        it produced is not one JSON object (…)
```

也就是：具名拒绝（点名 `session.state:` 与 `not one JSON object`）、它自己的 `exit_code=2` 与类型名在同一跑里读得到、`log_delta=1`（只多了执行器那一行账）、会话那几格一个都没动 —— **什么都没做**。注入那份文本取的是**截断的一份对象**（`{"frame": 0,`），"拼坏了"最像的样子。

**验收 1／`mise run test --pattern "test_91_console_and_executor.py"`**

```
[OK] D:\…\build\mmdm.exe
[INFO] tier=pattern jobs=1 (asked for 8, there are only 1 blocks to hand out, in 1 modules) pattern=test_91_console_and_executor.py elapsed=18.0s perf=0
[RESULT] passed 61, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FILE] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\tf2-client\build\test-results\20261008T181847Z-pattern-j8.txt
[OK] tests
```

冷启那一行对得上预算：`[MODULE] module=test_91_console_and_executor cases=61 blocks=1 window_cold_starts=33 window_cold_start_budget=33`。

**验收 2／`mise run test --no-build --pattern "test_84_api_json_exit.py"`**

```
[INFO] tier=pattern jobs=1 … pattern=test_84_api_json_exit.py elapsed=5.5s perf=0
[RESULT] passed 103, failed 0, errored 0, skipped 0, unknown 0
[FILE] …\build\test-results\20261008T181906Z-pattern-j8.txt
[OK] tests
```

**验收 3／`mise run test --no-build --pattern "test_97_mcp_skeleton.py|test_98_mcp_can_act.py"`**

```
[INFO] tier=pattern jobs=2 (asked for 8, there are only 2 blocks to hand out, in 2 modules) … elapsed=38.6s perf=2
[RESULT] passed 56, failed 0, errored 0, skipped 0, unknown 0
[FILE] …\build\test-results\20261008T182000Z-pattern-j8.txt
[OK] tests
```

**验收 4／预算表（自检档）**：`mise run test --tier self-test --no-build --pattern "test_run_all_cold_start_budget.py|test_run_all_tiers.py"`

```
[INFO] tier=pattern jobs=2 (asked for 8, there are only 2 blocks to hand out, in 2 modules) … elapsed=30.8s perf=1
[RESULT] passed 40, failed 0, errored 0, skipped 0, unknown 0
[FILE] …\build\test-results\20261008T182121Z-pattern-j8.txt
[OK] tests
```

**顺手复跑的两条既有缝**（我这一改碰了执行器那条共用路，所以把它们也看了一遍）：

```
mise run test --no-build --pattern "test_28_gui_screenshot.py"   -> passed 30,  failed 0
mise run test --no-build --pattern "test_92_control_port.py"     -> passed 136, failed 0   (20261008T182355Z-pattern-j8.txt)
```

（test_92 是另一条 lane 的端口族：没有被这一改动到。）

**反证一／把返回值改回文本（成功那一步）**

`session_state_object()` 成功那一步临时改成 `Py_DECREF(parsed); return PyUnicode_FromString(text.c_str());` ⇒ 重建之后：

```
test_a_session_command_hands_data_back_and_log_hands_strings … FAIL
AssertionError: 'DATA dict 3' not found in "… / [INFO] entry 'python': the script ran on this session;
  session commands=1 undo=0/0 frame=0 / …" : a session command did not hand data back …
test_reading_the_state_back_from_the_console_agrees_with_the_window … FAIL
AssertionError: '0' != '1' : the console did not run this one: a session command that hands back the
  text of its data breaks at the subscript itself: python console (29 bytes of code): Traceback (most
  recent call last):   File "<console>", line 1, in <module> TypeError: string indices must be integers, not 'str'
Ran 5 tests in 3.343s
FAILED (failures=2)
```

注入那三条仍绿 —— 因为那一步里解析还在，注入走的是**解析失败**那条分支（所以下面再来一次更强的反证）。

**反证二／整条解析都不做（直接交回文本）**

`session_state_object()` 临时改成整条函数只做 `return PyUnicode_FromString(text.c_str());` ⇒

```
TheUnreadableStateTextIsRefusedByNameTest.test_that_refusal_is_exit_code_two_and_a_named_type … FAIL
AssertionError: 'REFUSED 2 ContextRefusedError' not found in 'python console (164 bytes of code): (no output)'
  : the refusal is not exit_code 2 of the named type: …
TheUnreadableStateTextIsRefusedByNameTest.test_that_state_read_is_refused_by_name … FAIL
TheUnreadableStateTextIsRefusedByNameTest.test_the_refusal_did_nothing … ok
test_a_session_command_hands_data_back_and_log_hands_strings … FAIL
test_reading_the_state_back_from_the_console_agrees_with_the_window … FAIL
  … TypeError: string indices must be integers, not 'str'
Ran 5 tests in 3.490s
FAILED (failures=4)
```

（`test_the_refusal_did_nothing` 在两种世界里都绿是**对的**：那条判的是"会话没被动过"，不是"拒绝了没有"；正控与判据分开正是这个意思。）

**摘掉之后转绿**（同五条用例）：

```
test_that_refusal_is_exit_code_two_and_a_named_type … ok
test_that_state_read_is_refused_by_name … ok
test_the_refusal_did_nothing … ok
test_a_session_command_hands_data_back_and_log_hands_strings … ok
test_reading_the_state_back_from_the_console_agrees_with_the_window … ok
Ran 5 tests in 3.274s
OK
```

**重锚的调用点（全仓 grep 之后只剩这几处，一个都没漏）**

扫描口径：`json.loads(mmdm.session state…)` 那两处（test_91:668 / 766，tech lead 点名的）、`session.名字(` 在 tests/ 里的全部命中（test_91 / test_92 / test_98 / test_15 / test_28）、以及"把响应/回显当文本解析"的全部命中（`json.loads(...text)`）。真把会话命令返回值当**文本**用的只有四处：

1. `tests/test_91_console_and_executor.py:668` —— `reader = "json.loads(mmdm.session.state())"` ⇒ `reader = "mmdm.session.state()"`（那条 op 里的 `import mmdm, json` 收成 `import mmdm`）;
2. `tests/test_91_console_and_executor.py:766` —— `return json.loads(mmdm.session.state())` ⇒ `return mmdm.session.state()`;
3. `tests/test_28_gui_screenshot.py` 的 `session_responses()` —— 面板回显从 `json.loads` 改 `ast.literal_eval`;
4. `tests/test_15_packaged_acceptance_extended.py:904` —— `json.loads(literal_text(response.get("text")))` ⇒ `literal_text(response.get("text"))`。

其余（test_92 那 14 处、test_98 那 9 处）比的是**两个前端之间的逐字节相同**或**请求字节**，不是"那一格是一份 JSON 文本"，所以不用改 —— 复跑 test_92 = 136 passed / 0 failed 佐证。

**没做／不在这一份里的**

- **`tests/test_15…py` 那一行**：按票 01 的边界那个文件是另一条 lane（`impl/tf2-wire`）的地盘，但它是**我这一改会弄红的一处调用点**（`literal_text` 已经求值出对象，再 `json.loads` 会 TypeError），所以只改那一行并带进这一份提交；那边若同时在改同一个类，合的时候以这一行为准即可（一行，注释里写着票号）。
- **包内那份控制端口文档**与**裸 socket 客户端**（票 01 的另一半）：不在本票范围。
- **整档全跑**没做（全量档要先 `mise run pack`）；射程自报按本仓规矩用 `--list` 取过（快档 2096 条 / 120 模块、全量档 2493 条 / 137 模块、自检档 15 个模块未跑）。
**复核补丁／`PyDict_Check`（复核对出来的那处小编号）**

原 helper 只在 `json.loads` 抛异常时拒绝，所以注入 `"[1,2]"`（读得开、但不是一份对象）会被原样交给调用方 —— 那句 is not one JSON object 就不成立了。补上一条 `!PyDict_Check(parsed)` ⇒ `Py_DECREF` + 同一句具名拒绝；注入那三条判据改成**两档**（两种文本各一次真跑，按 `subTest` 分档报）。

绿（两档都过）：

```
test_that_refusal_is_exit_code_two_and_a_named_type … ok
test_that_state_read_is_refused_by_name … ok
test_the_refusal_did_nothing … ok
Ran 3 tests in 1.785s
OK
```

反证（只摘掉那条 `PyDict_Check`，别的不动；第二档必须红、第一档必须仍绿）：

```
test_that_refusal_is_exit_code_two_and_a_named_type … FAIL
AssertionError: 'REFUSED 2 ContextRefusedError' not found in 'python console (164 bytes of code): (no output)'
  : the refusal is not exit_code 2 of the named type: …
test_that_state_read_is_refused_by_name … FAIL
AssertionError: '1' != '0' : the injected state text was accepted anyway: python console (20 bytes of code): [1, 2]
test_the_refusal_did_nothing … ok
Ran 3 tests in 1.612s
FAILED (failures=2)
```

（`[1, 2]` 就是那串数组被原样交出去的证据；第一档仍绿说明这两档各判各的。还原 ⇒ 上面那三条全绿。）

复跑与预算：

```
mise run test --no-build --pattern "test_91_console_and_executor.py"  -> passed 61, failed 0  (20261008T183744Z-pattern-j8.txt)
  [MODULE] module=test_91_console_and_executor cases=61 blocks=1 window_cold_starts=34 window_cold_start_budget=34
mise run test --tier self-test --no-build --pattern "test_run_all_cold_start_budget.py|test_run_all_tiers.py"
  -> passed 40, failed 0  (20261008T183833Z-pattern-j8.txt)
```

**复核这一轮没做的**：只重跑了 test_91 那一族与自检档那两条（这一轮的改动只在 C++ 那条 helper 里加了一条类型检查）；test_28 / test_92 / test_84 / test_97|98 的读数取自票 02 上一轮，与这一处无关。

