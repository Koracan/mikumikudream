# 07: 机读出口增报"路"并涨号，删掉旧入口

**What to build:** 脚本读者能直接读到"这条算子在哪个前端有入口"：机读出口为每条算子增报"有哪几条路"，为每条参数增报适用域，`mmdm.api` 从 `/4` 涨到 `/5`；控制端口跟随判断为**不涨**（信封字段一格没变）。同一票删掉只为"执行路径固定"而存在的两套状态枚举、两个翻译函数与那个固定路径的调用入口，命令行那处分派改读唯一那个状态枚举。

这是本次 feature 唯一允许改变对外形状的一票，因此它必须自带"变了什么、谁读旧号"的说明，并同步随包那三份文本与钉住出口形状的判据。

**Blocked by:** 06（形状定稿）, 04（被删掉的符号住在叶子库里）

**Status:** done

- [x] 机读出口逐算子多一格"路"，逐参数多一格适用域；`mmdm.api` 涨到 `/6`（票面写的是 `/5`，见下面"事实漂移"那一条：`/4`→`/5` 这一号在 ADR-0041 里已经被 `control_port_interface` 那一块用掉了）
- [x] 控制端口协议号不变（`mmdm.control/6`，一次 status 与一次 run_operator 的信封为证），并在票面写明"为什么它不涨"（信封字段一格没变）
- [x] 旧入口删净：**算子层那一套**（两套状态枚举 + 两个翻译 + 两个固定路径入口）删净，`git grep` 三条（原文与退出码见 Comments"旧入口清单"）；命令行那一处的分派只读一个状态枚举（不再有加值静默落格的风险）
- [x] 随包三份文本（Python API 动了、SKILL 与控制端口没有逐算子的格子所以不动）与钉住出口形状的既有判据同步；读旧号的说明写进 ADR 补记（第五、第六条）
- [x] 判据：形状变化与新号一起出现（新的一族五条 + 一处置尺子）；"用旧号的说明存在且点名少了什么"写在 ADR 补记里，没有做成判据 —— 本仓惯例是判据不读 docs 文本（见"判据"那一节）
- [x] 快速档全绿；全量档跑一次（收尾票照惯例）

## Comments

### 一句话

`--api-json` 每条算子多一格 `ways`、每条参数多一格 `ways`，`mmdm.api` 从 `/5` 涨到 `/6`；"只为执行路径固定
而存在"的那一套（两个状态枚举、两个翻译函数、两个入口）删净，四个前端与两个器械改读 `call_operator()` + 唯一
那个 `CallStatus`。`mmdm.control` 不涨。除此之外一个字节都没动（下面"快照 diff"逐块证明）。

### 新号与那两格的口径

- 逐算子那格读的是 `Operator::declaration.ways`（06 起必填的那一格），逐参数那格读的是 `OperatorParam::ways`
  （05 那位集）。出口**不替任何一层推断**：它把声明里那几位渲染成名字，一个名字都不自己写。
- 名字是闭集、顺序固定：`execute` 在前、`invoke` 在后（`src/cli/api_json.cpp` 的 `way_names()`；那一处也是
  "钉子报成 invoke"的唯一定义处）。
- **钉子那一位（`kAsAPinOnTheSessionWay`）报成 `invoke`**：那根钉子是**在会话那条路上**被履行的另一种方式
  （它要与会话自己的值一致），不是第三条路 —— 读的人问的是"这个前端有没有这条入口"，而那条路就是 invoke。
  这条口径同时写进 ADR-0041 的第五条补记，因为它是读者对那一格的承诺的一部分。实物：`dump_bones` 的 `--model`
  声明是 `kWayExecute | kAsAPinOnTheSessionWay`，出口报 `["execute", "invoke"]`（同一条算子的 `--motion` 声明是
  只有 `kWayExecute`，报 `["execute"]`）。
- 参数那一格对**没有交互路**的算子是安装期填好的那几条路（`kWaysNotWritten` 这个哨兵到不了出口 ——
  安装期不留它，这一点 06 的判据在守）。安装期的报错路径（含交互路的算子漏写适用域）在装不上时当场终止，
  不会带病跑出一个空格子。

### 事实漂移（票面写错、按实际做的那一处）

票面 `What to build` 与第 1 条复选框写的是 `mmdm.api` `/4` → `/5`；动手时实际是 **`/5` → `/6`**：
ADR-0041 已有一条补记把 `/4` → `/5` 用在 `control_port_interface` 那一块上了（"补记（会话的持有者是宿主）"那
一条，出口多一块 `control_port_interface`、`control_port.ops` 那一把键少了几条）。写票时的旧事实，所以按实际号
走，并把这两级都写进 ADR 补记（第五条说 `/5`→`/6`，第六条说 `mmdm.control` 停在 `/6`）。

第二处同类漂移在验收那一条 `git grep` 上，见下面"旧入口清单"最后一节。

### 旧入口清单

删掉（`src/operators/registry.h` / `registry.cpp`）：

- `enum class RunStatus`（五个值）与 `enum class InvokeStatus`（五个值）；
- `run_operator()` 与 `run_operator_invoke()`；
- `CallStatus call_status_for(RunStatus)` 与 `CallStatus call_status_for(InvokeStatus)`（两个翻译）。

调用点改读 `call_operator()` + 唯一那个 `CallStatus`：

| 文件 | 改法 |
|---|---|
| `src/cli/main.cpp` | switch 改成 `CallStatus` **七格逐个处理、没有 default**；`exit_code_for(status, result)` 直接读它（不再过一层翻译）。`ContextRefused` 与别的拒绝同一句（无头路上到不了）；`NoInvoke` 说的是它自己那一件事（"has no interactive entry"，无头路上到不了）。 |
| `src/cli/embedded_python_module.cpp` | `execute_operator` 那条 switch 同样七格：`UnknownOperator`→`UnknownOperatorError`、`InvalidParams`→`InvalidParamsError`、`FlagScopeRefused`→`FlagScopeError`、`ContextRefused`→`ContextRefusedError`（无头路上到不了）、`NoExecute`→`RuntimeError "has no headless execute()"`、`NoInvoke`→`RuntimeError "… offers execute only for it"`（无头路上到不了）、`Ran`→按答案分三档（拒绝 / 判定否 / 交答案），逐条与改之前同一句话。 |
| `src/session/edit_seam.cpp` | 三处 call site 改 `call_operator(..., Way::Invoke, &ctx, &problem)`；`status_text()` 读 `CallStatus`：`Ran`→ok / operator-failed，`ContextRefused`→"operator-failed"（这一档从前折进 `InvokeStatus::Ok` 且 `result.ok` 为 false，宿主读到的就是这一句），`NoExecute` 同档（交互这条路上到不了）。 |
| `src/session/app_session_load.cpp` | `ExportJob::status` 换成 `CallStatus`（缺省 `Ran`），判 `status != CallStatus::Ran`、"execute verdict is negative" 那一句的分支也读它。 |
| `src/eval/ik_takeover_probe_operator.cpp` | 十一处 call site；其中两处（无约束图 / 无场景）从"折进 Ok + 结果 ok=false"**收紧**成 `== CallStatus::ContextRefused`（同一条判据，说得更准，不是放宽）。 |
| `tests/test_32_invoke_identity.cpp` | 九处 call site（安全网：execute 与 invoke 逐位相同）。 |
| `tests/test_122_operator_answer_carries_data.cpp` | 两处（整份赋值那一条）。 |
| `tests/test_flag_scope_sinks_into_operators.py` | 读源码的那一条：`mmdm::run_operator(` → `mmdm::call_operator(`（"命令行走那唯一一个入口"这件事不变）。 |
| `src/eval/motion_edit_operator.cpp`、`src/cli/main.cpp` | 两处**注释**里点名旧枚举/旧函数的说法跟着改（注释说的是那几行事实）。 |

验收 grep 的第二处**事实漂移**：`git grep -nE "RunStatus|InvokeStatus|run_operator\(|run_operator_invoke\(" -- src tests`
**不可能**无输出 —— 控制端口那条**请求 op** 就叫 `run_operator`（`src/control/control_port_declaration.cpp` 的
声明表里那一条，协议名字是 `mmdm.control/6` 的承诺，而本票的 Out of Scope 明写"控制端口协议号与信封字段"不动）。
所以验收按收窄后的三条走，残留的 16 行逐条记账：

| 文件:行 | 它是什么 | 为什么不属于"旧入口" |
|---|---|---|
| `src/control/control_port_dispatch.cpp:339` | `if (name == "run_operator") return run_operator(root);` —— 端口那条 op 的分发 | 这是 `mmdm.control` 里那条**请求名**的分发，不是算子层的调用入口；改名就是改协议 |
| `src/control/control_port_dispatch.cpp:395` | `ControlPort::Impl::run_operator(const JsonValue& root)` —— 那条 op 的处理器 | 同上：端口自己的成员函数（C++ 里同名不表示同一件事） |
| `src/control/control_port_internal.h:631` | 上面那个处理器的声明 | 同上 |
| `src/session/app_session_load.cpp:1069` | 一句面向用户的文本：`what run_operator("bake") through the OPERATOR ENTRY runs is` | 它说的是**端口那条请求**（test_63 按字节钉着这句），且计划里的导出文本一字不许动 |
| `tests/test_127_the_answer_says_it_refused.py:130,162,176,192,344,347,527,531` | 判据自己那个发 `{"op": "run_operator"}` 的小工具（名字跟 op 名走） | 判据的小工具，不是被测代码里的入口 |
| `tests/test_59_window_wiring.py:1119,1124` | 切片 `ControlPort::Impl::run_operator` 那段源码的两个切片端点 | 判据在读端口处理器，与算子层无关 |
| `tests/test_63_export_baked_vmd.py:290,398` | 上面那句面向用户的文本的两条断言 | 判据在读那句文本 |

真正收窄到算子层、**无输出**的三条（本票按它们验收；原文与退出码）：

```
$ git grep -nE "RunStatus|InvokeStatus" -- src tests
(no output; exit 1)
$ git grep -nE "mmdm::run_operator\(|mmdm::run_operator_invoke\(" -- src tests
(no output; exit 1)
$ git grep -nE "call_status_for" -- src tests
(no output; exit 1)
```

第三条（`call_status_for`）删完两个翻译函数之后本该也静默 —— 它若还有输出，说明有一处调用点没跟到。

"命令行那一处的分派只读一个状态枚举"：`src/cli/main.cpp` 那个 switch 的七个 `case` 全是 `mmdm::CallStatus::`
（`UnknownOperator / InvalidParams / FlagScopeRefused / ContextRefused / NoExecute / NoInvoke / Ran`），没有
`default` —— 枚举加一格就编译不过，而不是静默落进"跑过了"。

### 三份文本与 ADR 补记

- `tools/api_doc.py`（随包 PYTHON-API 的渲染器与判据同一份实现）：算子那一节多一行 `ways: execute, invoke`
  （`API_DOC_WAYS_PREFIX`），参数表多最后一栏 `ways`（`API_DOC_PARAM_HEADER` 六格）。渲染与对账共用
  `ways_cell()` 这一个写法，**不新增第二处名单**（两格都从出口那一个数组来）。解析侧（`api_doc_sections`）多读
  那一行与那一栏，对账侧多两条判词：`ways-drift`（算子那一行）、`param-ways-drift`（参数那一栏）。
- `tools/api_doc_prose.md`：`invoke_operator` 那一节那句过时的话（"the operator's own poll is asked before
  anything runs" —— 06 之后前置判定由安装期合成，没有"先问那条轮询"这回事了）改成"这条路履行哪几条参数、上下文
  够不够，都在跑之前定下来"。
- `tools/skill_doc.py` / `tools/control_port_doc.py`：**没动**。SKILL 每一节只有指针 + 那一句 summary（它读的
  是文档自己渲染的那一句，所以没跟着变），端口那份整份是端口自己的声明（与算子那两格无关）。两个渲染器连着
  它们的自检在改完之后仍是 0 问题（本票跑过：`api_doc_problems` / `skill_doc_problems` /
  `control_port_doc_problems` 都是空）。
- `docs/adr/0041-the-operator-layer-is-the-only-execution-unit.md` 追加**第五条补记**（`mmdm.api` `/5` → `/6`：
  多了逐算子与逐参数那两格 + `invoke_operator` 那句说明；点名读 `/5` 的人少了什么；钉子报成 invoke 的口径）
  与**第六条补记**（`mmdm.control` **不涨**，停在 `/6`：信封字段一格没变 —— 与那条 ADR 里"字段没变就不涨"
  的判法同源）。

### 判据

| 判据 | 判什么 |
|---|---|
| `tests/api_json_support.py` `API_SCHEMA` | `mmdm.api/6`（这一族所有读这个常量的人跟着走） |
| `tests/api_json_support.py` `ways_cell_problems` | **一处尺子**：每条算子与每条参数都有 `ways`、值只含那个闭集、不重复、顺序固定。射程写在 docstring 里（只判形状，不判某条算子实际有哪几条路） |
| `tests/test_84_api_json_exit.py` `TheWayCellsAndTheNewNumberArriveTogetherTest`（5 条） | ① schema 是 `mmdm.api/6`；② 旧号 `mmdm.api/5` 在整份字节里一个都不出现（两个号不许同时出现）；③ 每条算子与每条参数都报 `ways`（打印判过 48 + 240 格，不许空转）；④ 反证：从副本上摘掉一格 / 换成闭集外的名字，同一把尺子必须红并点名它 |
| `tests/test_84_api_json_documents.py` | 参数表那六格（`ways` 在最末那一栏）的钉子改写；新增"逐算子那一节那两处路与出口逐字一致"；两条反证：改参数那一栏 ⇒ `param-ways-drift`、改算子那一行 ⇒ `ways-drift`，都点名到具体那个算子/参数 |

判据不读 docs 文本（本仓惯例），所以第 5 条复选框的后半（"用旧号的说明存在且点名少了什么"）由 ADR 补记承担，
没有做成判据 —— 若真做成判据，它会去读 `docs/**`，那就是本仓禁止的那条路。出口那一半（形状 + 新号一起出现）
是判据，见上表。

### 快照 diff 逐块

```
$ bash .dsh/operator-registration/snapshot.sh build/mmdm.exe .dsh/operator-registration/snap/07
445
$ diff -rq .dsh/operator-registration/snap/base .dsh/operator-registration/snap/07
Files .../snap/base/api-json.out and .../snap/07/api-json.out differ
```

445 份（与基线同数：`--api-json`、`--help`、`--version`、未知算子、48 条算子的两套帮助 + 那条"未知参数"的
拒绝）。**只有 `api-json.out` 一份不同**，`diff -u` 13 个 hunk，逐块分类：

| hunk | 属于哪一类 |
|---|---|
| `@@ -1,5 +1,5 @@` | schema 那一行（`/5`→`/6`） |
| `@@ -11,7 +11,7 @@` | `invoke_operator` 那句 summary（过时的那句换了） |
| `@@ -25,21 +25,23 @@`、`@@ -50,165 +52,175 @@`、`@@ -219,244 +231,259 @@`、`@@ -467,89 +494,95 @@`、`@@ -560,49 +593,51 @@`、`@@ -613,42 +648,46 @@`、`@@ -659,30 +698,33 @@`、`@@ -693,34 +735,36 @@`、`@@ -751,27 +797,29 @@` | 逐算子 `ways` 一行 + 逐参数 `ways` 一格（同一块里两类都在） |
| `@@ -731,6 +775,7 @@`、`@@ -741,6 +786,7 @@` | 逐算子 `ways` 一行（`undo` 与 `version`：这两个没有参数，所以那块只有这一行） |

前两块原文（逐字）：

```diff
@@ -1,5 +1,5 @@
 {
-  "schema": "mmdm.api/5",
+  "schema": "mmdm.api/6",
   "version": "0.1.0",
   "exit_codes": [
@@ -11,7 +11,7 @@
     "entries": [
       {"name": "execute_operator", "needs_context": false, "summary": "run one operator with pure parameters (the same entry the command line uses)"},
-      {"name": "invoke_operator", "needs_context": true, "summary": "run one operator's interactive entry on the host's session; the operator's own poll is asked first"}
+      {"name": "invoke_operator", "needs_context": true, "summary": "run one operator's interactive entry on the host's session; which parameters this way honours and whether the context is enough are both settled before anything runs"}
```

第三类（两类同块）的样板，取 `bake` 那一块（长行按原样，这里只留头两行参数）：

```diff
@@ -50,165 +52,175 @@
       "name": "bake",
       "visible": true,
+      "ways": ["execute"],
       "requires_context": false,
       "params": [
-        {"name": "model", "required": true, "takes_value": true, "help": "PMX/PMD file to read (one model instance per run)", "values": [], "type": "text"},
+        {"name": "model", "required": true, "takes_value": true, "ways": ["execute"], "help": "PMX/PMD file to read (one model instance per run)", "values": [], "type": "text"},
```

第四类（只有算子那一行）：

```diff
@@ -731,6 +775,7 @@
       "name": "undo",
       "visible": true,
+      "ways": ["invoke"],
@@ -741,6 +786,7 @@
       "name": "version",
       "visible": true,
+      "ways": ["execute"],
```

**"没有别的差异"这一句是判出来的，不是看出来的**：把两份 `api-json.out` 解析回对象之后逐格对账
（脚本跑在下面这段，读数原样）：

```
schema: mmdm.api/5 -> mmdm.api/6
top-level keys equal except the allowed ones: True
operator name set identical: True
operator rows: the only added key is 'ways': True
anything else changed: none
rows: 48 each has ways: True
param rows: 240 each has ways: True
ways values seen: [('execute',), ('execute', 'invoke'), ('invoke',)] param: [('execute',), ('execute', 'invoke'), ('invoke',)]
every param way set is a subset of its operator's way set: True
```

另一侧：**控制端口的协议号与信封一格没动**。一次 `status` 与一次 `run_operator`（`operator=version`，真起一个
`mmdm_gui.exe` 的端口，经 tests/control_port_support.Port 发 NUL 结尾的请求）：

```
STATUS protocol: mmdm.control/6
STATUS keys: ['address', 'authentication', 'context', 'control', 'duration_ms', 'exit_code', 'limits', 'ok', 'op', 'ops', 'pid', 'port', 'protocol', 'queue', 'refusal', 'refused', 'status', 'text']
RUN keys: ['address', 'authentication', 'context', 'duration_ms', 'exit_code', 'limits', 'log', 'ok', 'op', 'outputs', 'pid', 'port', 'protocol', 'queue', 'refusal', 'refused', 'state', 'status', 'text', 'traceback']
RUN exit_code: 0 refused: False text: [INFO] MikuMikuDream 0.1.0 (tool version) … [OK] version
```

### 两次读数

- 快速档：`build/test-results/20261017T211122Z-fast-j14.txt` —— `cases=2840 passed=2840 failed=0 errored=0
  skipped=0 unknown=0`，退出码 0。上一票是 2832，差的 8 条就是本票新增的判据（出口那一族 5 条 + 文档那一族 3 条）。
- 全量档：`build/test-results/20261017T212340Z-full-j8.txt` —— `tier=full jobs=8 elapsed=459.1s`，
  `cases=3255 passed=3255 failed=0 errored=0 skipped=0 unknown=0`，退出码 0（`mise run readings -- verdict`
  读回同一份：`=> green`）。**没有 skip**，所以没有 skip 原因要点名。（那一趟先跑了 `portable-build`；
  `[RESULT]` 那一行另说"not run self-test tier 423 cases"—— 自检档是另一档，不在这条读数里。）
  全量档 = 快速档 2840 + 它自己那一族（窗口 / 打包 / 端口 / mcp / 便携包）415 条；本票新增的 8 条判据在两边
  都算（读数文件自己带着每一行 `[CASE]`，这里不手抄）。

### 谁读旧号、他少了什么

读 `mmdm.api/5` 的脚本，手里**没有**这两格：

- `operators[]` 里没有 `ways`：一条算子在命令行上跑不跑得起来他只能从 `requires_context` 反推 —— 而"要上下文"
  与"没有无头入口"是两件事：`motion_restore_record` 是"要上下文、且只有交互入口"（`requires_context: true`），
  `bake` 是"不要上下文、只有无头入口"，两者都落在"布尔为真假"之外的那两格里，反推不出来；要上下文**却**只跑
  无头（或不要上下文**却**只有交互入口）这种组合他更看不到 —— 那正是 `ways` 那一格要说的事。
- `params[]` 里没有 `ways`：他读不到"这条参数属于哪条路"，于是 `bake --chain …` 这种组合只能靠真跑一次才知道
  会被那句 `is a parameter of the headless way` 拒掉；反过来，一条只在会话路上履行的参数他也看不出为什么
  命令行上写它没有效果。

号一换（`/5`→`/6`），这两格的缺席是他看得见的一件事：他知道要重新读一遍出口。号不换，他会以为形状没变 ——
那正是"少报一格就是另一种承诺"这句话在读者身上的样子。

读 `mmdm.control/6` 的人一个字段都不用改（协议号与信封逐格相同，见上）。

