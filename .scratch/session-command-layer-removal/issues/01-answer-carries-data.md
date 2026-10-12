# 01: 算子的答案多一格数据

**What to build:** 一条算子跑完之后，除了文本日志还能带一份**数据**答案；哪几条算子的答案里有这一半，由**声明**说出来，机读出口也报得出。今天没有任何一条算子带它，所以四个前端的行为逐字节不变——这一票是"先扩"，让后面所有票有落脚处。

**Blocked by:** None (can start immediately).

**Status:** ready-for-agent

- [x] 一条算子能声明"我的答案带数据"，另一些不声明；两类算子在四类前端上跑出来的结论与改动前逐字相同。
- [x] 机读出口报得出每条算子的答案里有没有数据那一半，且报的就是注册表上那一份声明（不是第二处手写）。
- [x] 声明带数据的算子跑完之后取得到那份数据；没声明的算子那一格是空的（声明与实现一致），不是"上一次的旧值"。
- [x] 既有判据全绿，且这一票不改动任何一条结论的文本。

## Comments

票 01（分支 `sclr/impl`）—— 先扩：算子的答案多一格**数据**，一格都不改四类前端的结论。

### 落地形状

* **算子那一侧**（`src/operators/registry.h`）：`OperatorResult::data_json`（边界上是一份 JSON 文本、一份对象）与 `Operator::answer_carries_data`（默认 false，紧挨 `writes_edit_data`）。声明住在算子上，因为它是"这条答案带不带数据"的**唯一**出处：前端各列一张名单就有两张会漂的名单，而 `--api-json` 报的必须是 `op->answer_carries_data` 本身。
* **交付点一，Python**（`src/cli/embedded_python.cpp`）：`make_result_dict()` 多一位 `answer_ran`（拒绝那三条路是 false），跑过的那条路上**只在算子声明了**才带 `data`；交出去的是**解析好的对象**——解析那一处从会话状态读取器里提成 `parse_one_json_object()`，会话状态与算子答案各调它一次，所以"这段不是一份 JSON 对象"在两个出口是同一句具名拒绝（ContextRefusedError、exit_code 2）。
* **交付点二，控制端口**（`src/gui/control_port.cpp`）：`PortOutcome::data` + `declares_data_answer()`（与 `declares_edit_writes` 同一写法，问的是同一份注册表声明）+ `response_json()` 里按需的那一格（raw 嵌进去，不是引号字符串）。别的答案一个字都不动 —— 所以 `test_92` 的信封字段表（`run_operator` 那一份的键集）不受影响。
* **交付点三，机读出口**（`src/cli/api_json.cpp` + 形状注释在 `.h`）：逐算子多一格 `answer_carries_data`，直接读 `op->answer_carries_data`。`tools/api_doc.py` 与 SKILL 的渲染一个字没动，所以**包里那两份文档逐字节不变**；schema 串仍是 `mmdm.api/2`（票 09 的事）。
* **旧值那条路不存在**：`call_operator()` 是 `out = op->execute(...)`（整份赋值），所以"上一次那一格"没有留下的路；这条**被判到**（见下面器械的第 4 条检查）。

### 判据（票面要的"不许是空判"）

新增器械 `tests/test_122_operator_answer_carries_data.cpp`（CMake 目标 `operator_answer_carries_data_test`，住 `src/operators/CMakeLists.txt`）：它**自己 owning** 三条算子 —— `answer_probe`（声明带数据，交一份带嵌套的对象文本）、`answer_probe_bad`（声明了却交一串不是一份对象的东西）、`answer_probe_undeclared`（**填了槽位却不声明**）。于是三个交付点各被真的驱动一次：注册表上的声明、`api_json_text()` 逐算子那一格、以及 Python 出口（**真解释器**跑一段脚本读回来那份 dict，脚本里 `probe['data']['nested']['n']` 这种下标是真的在索引）。产品注册表里一条声明者都没有：多注册一条会让四类前端的结论各变一行（`--api-json` / `--help` / 包里那两份文档），而票 01 是"先扩"。

判据 `tests/test_122_operator_answer_carries_data.py`（9 条）钉两向一致：器械出口 × 器械注册表（两向，出口要是手写一张名单就红）、`build/mmdm.exe --api-json` × 注册表的产品那一半（两向）、"今天没有一条产品算子带数据"（每格都是 false，而既有判据读的正是那几份结论）。反证常驻：翻转一条算子那一格 / 摘掉一格 ⇒ 必须红并点名 `version`；控制臂先自证真读数本来是绿的。

**反证臂（手工做过的三跑）**：把 `make_result_dict()` 那一处接线摘掉（`if (answer_ran)` → `if (false)`）**并**把 `api_json.cpp` 那一行删掉 ⇒ 判据 5 failures + 2 errors（点名 `mmdm --api-json: the registry declares version and the exit does not list it` 一族）；修回后 ⇒ 9/9 绿。器械自己也真的红了（`[FAIL] decl: the answer that declares the data half carries exactly one more cell than before` 等）。

### 没做 / 驱动不了的

* **控制端口那一格的正面驱动不了**：它要一个真窗口，而且那份注册表里得真的有声明者 —— 今天没有（票 01 就是"先扩"）。那一格的**反向**（产品算子一个都不带它 ⇒ `run_operator` 的信封字段一个都不变）由既有的 `tests/test_92_control_port.py` 钉着（未改动、绿）。这是这一票里唯一一处"接线在、但正面没有判据驱动"的地方，票 03 落地第一条真声明者时会自动接上（那时信封字段表与器械那一族都会看见它）。
* **改动了两张声明表**（不是改结论的措辞）：`tests/run_all_graph.py` 的 `SOURCE_DIR_OWNERS` 与 `tests/test_85_link_determinism_flag.py` 的 `EXTRA_LINKED_EXES` —— 新二进制必须在那两张表里登记并写明理由（那两张表自己的注释就是这么要求的）。
* 既有判据一条都没改，四类前端结论的文本一个字节没动。

### 验收

```
mise run build            -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\sclr\build\mmdm.exe
mise run test --tier fast --no-build
[RESULT] passed 2390, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 397 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
```

（快档收集集 2381 → 2390，多出来的 9 条正是新模块那 9 条；main 上的基线没动。）
