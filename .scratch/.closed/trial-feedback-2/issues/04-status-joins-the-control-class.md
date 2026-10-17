# 04: status 进控制类

**What to build:** 窗口线程被一条**慢脚本**占住时，agent 手上有一条**答得出来**的命令：`status` 由端口自己答出——报端口、限额、端口号、pid、地址与端口自己那组计数，外加"在跑的是哪条、跑了多久"；答案里**不含**任何会话状态（那些只有窗口能给）。会话读数改由 `session state`（一条普通的、排队的会话命令）提供；用法文本与 SKILL 各一句话说清分工。协议号随这次语义移动升到 `/4`（旧号的读法不许被悄悄改写）。

**Blocked by:** None（can start immediately）

**Status:** done（端口那一侧合入 b57f62a：ede76a1；用法文本与 SKILL 那一半合入 3466187：8f52030。验收证据见文末 ## Comments）

- [x] 窗口被占住时 `status` 在阈值内答出（沿用 `kill` 那条 5 s 口径），且答案里**没有**会话状态那一块；反证：把它改回非控制类 ⇒ 必须红（老行为实测等到 `waited_ms=118815` 才答）
- [x] 答案里那一格点名"在跑的是哪条、跑了多久"（复用既有那个事实，不新造机制）
- [x] 协议号升到 `/4`，既有那几处断言跟着重锚；`control` 那一块的字段清单双向对账
- [x] 用法文本 + SKILL 的一句散文说清 `status` 与 `session state` 的分工；SKILL 不新增名字表 —— **由另一条 lane 补上**（`impl/tf2-client`，提交见下面 Comments 那一小节）；SKILL 仍然只是指针、既有双向判据继续绿
- [x] 包验收那条链改成从 `session state` 读会话读数（今天它从 `status` 的答案里读）
- [x] `widgets` 不搬进控制类（它答的是活控件的读数，本来就要窗口线程），并有一条判据看着这件事没被顺手做掉
- [x] 产品字节：否

## Comments

**落地**（提交 `ede76a1`）

- `control_port_ops()` 里 `status` 那一行 `control=true` 并写明它为什么必须由端口线程当场答；`control_port_control_requests()` 照旧从那张表派生。`control_port_control_block_fields()` 长出 `running`（op / connection / peer / running_ms）——读的是 `kill` 早就读的**同一处** `RunningRequest` 事实（窗口线程取件时置、答完清），取值在**处理之后**（于是 `kill` 自己的答案里 `running` 是 null）。`run_request()` 里那条 `status` 分支是死代码，删掉。
- `control_response_json()` 照旧把 `state / window / log / outputs / traceback` 全部排除（没有把 window 塞回来）；`control_port_protocol()` `/3` → `/4`，全仓三处（声明 + `tools/portable_common.py` + `tests/test_92` 的字面量）一起动，`test_97/98/99` 里的 `mmdm.control/999` 是 decoy、未动。

**验收读数（原始输出）**

1. `mise run test --pattern "test_92_control_port.py|test_99_mcp_kill.py"`
   → `passed 164, failed 0, errored 0, skipped 0, unknown 0`（elapsed 46.4s；test_92 cases=141、test_99 cases=23）
   结果文件 `build/test-results/20261008T173748Z-pattern-j8.txt`
2. `mise run test --no-build --pattern "test_84_api_json_exit.py"`
   → `passed 103, failed 0, errored 0, skipped 0`（elapsed 6.1s）`build/test-results/20261008T173811Z-pattern-j8.txt`
3. `mise run test --no-build --pattern "test_97_mcp_skeleton.py|test_98_mcp_can_act.py"`
   → `passed 52, failed 0, errored 0, skipped 0`（elapsed 38.0s）`build/test-results/20261008T173902Z-pattern-j8.txt`

**反证：`status` 那一行改回 `control=false` 重建**

- → `passed 137, failed 9, errored 2`，结果文件 `build/test-results/20261008T173256Z-pattern-j8.txt`。新判据点名的两句：
  `the status never came back while the window's thread was stuck in an endless loop (8.0s): it waited for the request in front of it instead of being answered on the wire thread - TimeoutError: timed out`
  与 `state={…}: a control-class answer carries no session readings …`（同一批里还有 `window=…`）。
  （`status` 不再进队列之后那一行改回 `false` 只会让它排队等窗口线程；旧行为在 `waited_ms=118815` 才答的那个读数来自 ADR-0033 记下的原型实测，本机这一轮没有重测它，如实记。）
- 还原 ⇒ 上面第 1 条的 `passed 164`。

**重锚的既有判据**（按名字）

- `tests/test_92_control_port.py`：`TheClientGetsAResponseTest.test_the_declared_response_fields_are_exactly_the_fields_that_came_back` 对 status 答案改成"控制类那一封"（新常量 `CONTROL_ANSWER_FIELDS = RESPONSE_FIELDS − CONTROL_ABSENT_FIELDS + control`），并另留一条"普通那一封逐格等于声明表"（样本是一条 `widgets` 请求的答案）；`CONTROL_BLOCK_FIELDS` 加 `running`，`control_class_problems()` 用 `named_request_problems()` 把 `killed` / `running` 双向判形（null 或同形四格）；`test_all_three_reporting_places_name_the_same_port` 的状态栏那一格改从一条 `widgets` 请求读。
- 会话读数从 status 答案改读一条普通答案（`widgets`）或会话命令的类：`ThePortsInvokeEditLandsOnTheOneUndoStackTest`、`TheRefusalsDidNothingTest`、`TheIdleWindowStillAdvancesTest`、`TheBusyWindowDoesNotFreezeThePortTest`、`TheControlClassCarriesNoSessionReadingsTest`、`TheKillRunsWhileTheWindowThreadIsWedgedTest`（`before` 那一格）、`TheLargeResponseArrivesWholeTest`。
- 新增（`test_92`，复用既有那台被死循环卡住的窗口，`window_cold_starts` 预算未变）：窗口被占住时一条 `status` 在 5 s 口径内答出、没有会话读数、`control.running` 点名在跑的那条，而且它与 `kill` 的 `control.killed` 指的是**同一条 connection**；`test_99` 那一族从"status 排在长活后面等"整段重锚成"当场答出并点名"（`window.event_polls` 那格改从一条 `widgets` 请求读）。
- `widgets` 一条没动：它的声明与派发原样，`TheWindowFollowsThePortTest` 那一族继续按 `before/after` 的 widgets 读数判它仍是窗口线程答的。
- `tests/test_15_packaged_acceptance_extended.py`：`test_the_shim_reaches_that_window_and_names_its_pid` 的会话读数改经 shim 跑一条 `session state`；`test_the_three_reporting_places_name_the_same_port` 的 `window.statusbar_port` 改读一条 `widgets` 请求的答案。

**不在本分支的那一半**：`mcp/mmdm-mcp.py` 的用法文本与 `tools/skill_prose.md` 那句分工 —— **已由 `impl/tf2-client` 补上**（见下面那一小节）；`tests/test_84_api_json_exit.py` 那一族读出口，自动绿（第 2 条）。
**用法文本 + SKILL 那一句（包装程序这一侧补上：分支 `impl/tf2-client`）**

票 04 那次改动之后 `status` 是控制类请求（端口自己当场答），答案里**没有**会话状态 —— 而 `mcp/mmdm-mcp.py` 有两处还在说它报会话状态（文件顶部那张动词表与 `usage_text()`）。这一半随票 04 的清单第 4 条在另一条 lane 上收掉：

* `mcp/mmdm-mcp.py` 那两处改成分工写法（一处中文表、一处英文用法，意思一致）：`status` 报的是**端口自己那一份账** —— 协议、三条限额、端口号、pid、地址、端口线程自己那组计数（清掉几条 / 有几条没人要 / 杀过哪一条 / 此刻在跑的是哪条、跑了多久）；**不含任何会话读数**；会话读数走 `mmdm-mcp session state`（一条普通的、排队的会话命令）。
* `tools/skill_prose.md` 的「How to call it」那一节加**一句**散文说清同一件事（先问 `mmdm-mcp status`，会话本身问 `session state`）；**没有**长出第二张名字表、没有抄那张动词表，SKILL 仍然只是指针。

验收读数（合并 master（fast-forward 到 `3e28186`）之后、重建之后跑的）：

```
$ mise run test --pattern "test_97_mcp_skeleton.py|test_98_mcp_can_act.py|test_84_api_json_exit.py"
[RESULT] passed 165, failed 0, errored 0, skipped 0, unknown 0   (elapsed=51.0s)
[FILE] …\build\test-results\20261008T192108Z-pattern-j8.txt
[MODULE] module=test_84_api_json_exit cases=103 blocks=1 window_cold_starts=0 window_cold_start_budget=-
[MODULE] module=test_97_mcp_skeleton  cases=29  blocks=1 window_cold_starts=1 window_cold_start_budget=1
[MODULE] module=test_98_mcp_can_act   cases=33  blocks=1 window_cold_starts=3 window_cold_start_budget=3
[OK] tests
```

（`test_84_api_json_exit` 里那两条 SKILL 判据 `TheSkillDocumentTest` / `TheSkillPointerCounterProofTest` 都在这 103 条里；加那一句之后 `skill_doc.skill_doc_problems(...)` 仍是空表、指针仍是 43 条 —— 散文那几行不是指针行的形状，行号区间一个都没漂。）

另外顺手对过（同一件事实的两处写法，没有新判据）：动词表那一行与 `usage_text()` 那几行现在说的是同一件事 —— 端口自己那份账 + 会话读数走 `session state`，两处都没有再提「会话状态」。

