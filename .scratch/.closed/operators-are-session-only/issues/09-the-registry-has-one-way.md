# 09: 注册表只剩一种路

**What to build:** 「路」这一族整段删除：位的定义与常量、参数属于哪条路的那一格、「一条名字两半合成一条」的规则（ways 取并、参数表必须一致、一半内部整条内部）、按路径校验的判词，以及「没有这一路」的两个调用状态。一条名字只注册一次、只有一条实现函数。`phases` 与 `generate_fixtures` 改成会话侧的算子实现（它们的实现不看会话）。

**Blocked by:** 07, 08.

**Status:** resolved

- [x] 注册表里一条名字只有一条声明、一条实现；没有位格、没有路径校验、没有合成规则
- [x] 调用状态只剩四种（一个「被拒」分成两个状态：FlagScopeRefused / ContextRefused）；机读出口里的 ways 一栏消失，每一行不再报它是哪一半
- [x] `phases` 与 `generate_fixtures` 仍在算子表里，仍然只读（它们不改会话），仍然能被脚本调用 —— 但它们今天仍注册在 `execute` 那一槽（见下面「与票文的偏差」）
- [x] 调一个存在但没有实现的路径这件事不再可表达（装配期就是恰好一格实现），不是靠运行时判词
- [x] 判据：拿机读出口全表为证，出口里根本没有那一栏；装配清单对账里「没有路」那条判词删除，其余臂留着

## Comments

做了什么：

- 「路」这一族整段删除：`Ways` 与五个常量（`kWayExecute` / `kWayInvoke` / `kAsAPinOnTheSessionWay` /
  `kWaysNowhere` / `kWaysNotWritten`）、`Way`、`OperatorParam::ways`（构造签名少一格）、
  `OperatorDeclaration::ways`（构造签名少一格）、`OperatorPreflight` / `WayRuleAnswer`、
  `param_way_problem`、`the_way_in_words` 全部没了。
- 一条名字两半合成一条的规则整段删：`registration.cpp` 不再按名字把多条声明拼成一条
  （`the_declaration_of` / `take_the_declaration` / `fill_the_parameter_ways` / `compose_the_preflight`
  四段一起删）。同一条名字被两个模块声明，现在是装配问题（注册表不收第二条），而不是一条合成规则。
- 装配检查改成「一条名字恰好一处实现」：`execute` / `reads` / `does` 三者恰好一格。都不设、设两格
  都是装配问题；`reads` 与 `does` 同时设那条旧判词留着（它就是「设了两格」那一支）。
- 算子自己的 flag 判词不再收 `Way`：`rules_of_the_way` 改名 `rules_of_the_call`（签名
  `std::string(const Params &)`），`gate` 直接问这一格；`ik_takeover` 里只为 execute 那一半存在的
  `--chain` 分支随那半边一起去掉。
- `CallStatus` 从 7 个减到 5 个：`Ran` / `UnknownOperator` / `InvalidParams` / `FlagScopeRefused` /
  `ContextRefused`；`NoExecute`、`NoInvoke` 删除。产出点：
  - `UnknownOperator`：`registry.cpp` 的 `the_gate`（`Registry::find` 没这条名字）；
  - `InvalidParams`：`the_gate` 里 `validate_params` 拒了；
  - `FlagScopeRefused`：`the_gate` 里这条算子自己的 `rules_of_the_call` 拒了（今天有 5 条 eval 算子带这一格）；
  - `ContextRefused`：`call_operator` 里 `rules_of_the_context` 拒了（会话行、窗口算子、render_frame）；
  - `Ran`：两条调用面各一次。
  `exit_code_for` 那边：`Ran` 按答案给 0/1/2，其余四个都给 2。
- 「这一版在这里没有这一条」不再是一个调用状态，而是调用面自己的回答：注册表里两格
  `there_is_no_headless_entry` / `there_is_no_session_entry`（名字、参数、这条调用自己的判词都过了之后
  才为真 —— 那三种各有自己的状态）。生产点是命令行那一处（已知名字、没有 headless 实现 → rc=3，
  `main.cpp`）与脚本入口那两处 RuntimeError（`embedded_python_module.cpp`），文案与改前一字不差。
  `exit_codes` 表里 `no_entry` 那一行的 `outcomes` 原来写 `NoExecute | NoInvoke` 两个状态名，现在写
  `the front end's own entry table`（它今天确实不再由任何调用状态产出；窗口那边的入口表仍在产出它）。
- 会话声明表：`SessionDeclParam::ways` 与 `SessionDeclFaceKind`（`Interactive` / `TwoWays` 那一格，
  每一行都写着它）删掉；`face_note` 仍是「这一行不成为算子」的唯一来源。`session_decls.cpp` 的 68 处
  参数行与 50 处行标记跟着去掉一格。
- 机读出口：算子行与参数行都没有 `ways`。算子行的键从
  `name / summary / visible / ways / readonly / answer_carries_data / params` 变成
  `name / summary / visible / readonly / answer_carries_data / params`；参数行从
  `name / required / ways / help / values / type` 变成 `name / required / help / values / type`。

量到的数字（`./build/mmdm.exe --api-json`，前后同一条命令）：

- 条数：前 57（可见 52 / 内部 5：`build_ik_graph` `cancel_export` `discard_candidate_pose`
  `generate_fixtures` `phases`），后 57（同样的 52 / 5，名字一条没动）。
- 带 `ways` 那一栏的行：前 57 条算子行 + 100 条参数行 = 157 行；后 0 行（整份出口里 `ways` 出现 0 次）。
- `CallStatus`：前 7 个，后 5 个。
- 装配器械 `build/operators_install_test.exe`：`PROBLEM` 0 行（57 条声明 / 57 条算子 / 100 条参数）。

结构保证（不是运行期判词）：

- 「一条名字在一条调用面上存在但没有实现」这件事在装配期就没了：三者恰好一格，少一格或两格都装不上。
  装配期反证原文（临时改 `src/runtime/version_operator.cpp` 给 `version` 多设一格 `reads`，
  build 之后还原）：

  ```
  PROBLEM version: it carries 2 implementation(s), and one name carries exactly one (the headless one, the one that reads the session, or the one that changes it)
  [FAIL] version: it carries 2 implementation(s), and one name carries exactly one (the headless one, the one that reads the session, or the one that changes it)
  ```

  再把那一格拿掉（三个槽都不设）：

  ```
  PROBLEM version: it carries 0 implementation(s), and one name carries exactly one (the headless one, the one that reads the session, or the one that changes it)
  [FAIL] version: it carries 0 implementation(s), and one name carries exactly one (the headless one, the one that reads the session, or the one that changes it)
  ```

  （`[FAIL]` 那一行是 `mmdm.exe --api-json` 自己打的：装配问题会 abort。）
- 一条名字只有一条实现函数这一件事的另一半由类型说：`reads` 收 `ReadingContext &`、`does` 收
  `InteractionContext &`，两处类型不同，所以「只读那一条里写场景」仍然编译不过；两格都设由装配检查点名。

判据的处置（删掉/改写的每一份与为什么）：

- 删：`tests/test_142_operators_install.py` 里那三条 —— `test_every_operator_carries_at_least_one_way`
  （「没有路」那条判词）、`test_the_installed_ways_are_the_ways_the_declarations_give`（判的是合成规则）、
  `test_the_exit_reports_the_ways_the_install_put_on_each_entry`（出口与装配的 ways 逐条对账），
  以及只为它们存在的 `ways_by_name` / `installed_ways` / `way_problems` / `wayless` /
  `exit_ways_problems`。规则没了，判它们就是判一件不存在的事。
- 删：`tests/test_84_api_json_exit.py` 里那个空壳类 `TheWayCellsAndTheNewNumberArriveTogetherTest`
  （它原来装着 ways 那一格的两向对账，早就是空的）。
- 立（新的一条，判「这一版没有第二半」）：`NoOperatorReportsAWayTest`（`tests/test_84_api_json_exit.py`）
  两条 —— 出口里每一条算子行与每一条参数行都没有 `ways` 这一栏；并且它真的读了整份算子面
  （至少两条、整份字节里没有那个键）。它读的是产品自己那份机读出口，不读 `src/` 下的文本。
  `tests/api_json_support.py` 的 `ways_cell_problems` 从「每一行都带一格合法的 ways」翻成
  「每一行都不许带」。
- 改写（判的是留下来的东西，形状变了）：`tests/test_142_operators_install.cpp` 的 `OPERATOR` 行
  6 格 → 5 格、`DECLARATION` 行 3 格 → 2 格（`tests/instrument_self_report.py` 的行形跟着改）；
  `tests/test_27_invalid_params_exit_code.py` 的「内部入口仍按名存在」那一臂不再读 ways 那一栏，
  改成「这一条在本判据里登记了调用就跑（rc=0），没登记就答 rc=3 且不答 unknown operator」；
  `tests/test_150` / `test_154` / `test_184` / `test_185` / `test_212` / `test_378` 里逐格对 ways
  的那几处删掉（它们判的是被删的那一栏），`test_378` 的比较格只剩 readonly 与参数表；
  `tests/test_182_the_internal_operator_list_ships.py` 的夹具与 `no_entry` 那一行跟着出口的新形状；
  `tests/test_122_operator_answer_carries_data.cpp` / `test_380_the_python_side_grows_three_cells.cpp`
  里判据自己造的那两条算子跟新的构造签名。
- `tools/api_doc_prose.md`：那一句引用了 `{{exit_code:NoInvoke}}`，状态没了不改就渲染不出来；
  这是这个提交里唯一碰随包文本的地方，其余四栏归 13。
- `tests/test_143_the_operator_api_is_a_leaf.py` 一个字没改：它判的是链接边与构建图的输入，从来不读
  ways；这一版它仍然绿。

验收跑的命令与读数：

- `mise run build`：`[OK] build/mmdm.exe`（之后 `compiler cache: no compile request this run`；
  exe 的 sha256 = `f6c8a465988e541431a0ac3c2f95bdd4fdcb2eb28eee3170fe947112e0d05b59`）。
- `./build/mmdm.exe --api-json`：57 条；算子行 6 个键、参数行 5 个键（上面列的）；`ways` 出现 0 次。
- 手跑：`mmdm version` rc=0；`mmdm motion_restore_record --bone x --frame 0` rc=3 并点名它；
  `mmdm no_such_operator` rc=2 且说 unknown operator。
- `mise run test --tier fast -j 4`：
  `[RESULT] passed 1091, failed 0, errored 0, skipped 6, unknown 0`；
  `counts: cases=1097 passed=1091 failed=0 errored=0 skipped=6 unknown=0 => green`。
  例数的账：删 3 条（`test_142` 的那三条），立 2 条（上面那两条），净 −1（1098 → 1097）。

与票文的偏差与原因：

- `phases` 与 `generate_fixtures` 仍然是 `execute` 的实现，没有改成 `reads` 那一槽。原因：今天它们只从
  `mmdm <name>` 与 `mmdm.execute_operator(...)` 到达，而这两条通路都不借会话 —— 改成 `reads` 就要求
  `ReadingContext`，也就是要求 11 的「命令行只剩自己的手势 / `mmdm python` 在临时会话里跑」。
  实测代价：`execute_operator('phases')` 出现在 15 个判据模块里，`mmdm generate_fixtures` 出现在 8 个里
  （`test_02` / `test_232`–`test_235` / `test_24` 是写样机字节的判据，没有第二条通路）。所以本票把
  「一条名字一处实现」的槽位收敛到恰好一格，把这两条搬进 `reads` 留给 11；`version` 同理（11 说版本那一行
  不再由算子产出）。
- schema 号仍是 `mmdm.api/20`（换号是 13 的）。
- `tools/api_doc.py` 仍然渲染 `ways:` 那一行与参数表里的 `| ways |` 一栏；出口没有那一格，于是它渲染成
  `[]`。那是 13 的「四个位格从随包文本里一起消失」那一半。
- `SessionDeclParam::session_values` 那一格还留着（全表都是 `""`、今天无人读）：它是两半合成的残留，
  删它要动每一行参数的位置初始化；留给 12/13 的机械重排更安全。

边界外但必须有人做的事：

- 11：`Operator::execute` 与 `call_the_headless_operator` 的退场；`main.cpp` 里那条 rc=3 的产出点
  （「这是算子，请在脚本里调」）与 `embedded_python_module` 的两处 RuntimeError；`phases` /
  `generate_fixtures` / `version` 搬进 `reads`；`execute_operator` 退场。
- 13：schema 换号；`tools/api_doc.py` 的 ways 行与 ways 列（今天渲染成 `[]`）；`api_doc_prose.md` /
  `api_doc_internal_prose.md` / manifest 文案；`portable_common.py` 里那句「the ways」。
