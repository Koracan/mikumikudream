# 12: 状态表、读数、帮助：删两向对账与清单数

**What to build:** 按 `audit-03-remaining.md` §2 与 §3 的候选改下列模块；留的不要动。

**Status:** ready-for-agent
**Type:** task
**Worktree:** `.dsh/wt/tc12`（branch `test-cleanup/12-readings`）
**Files:** `tests/test_123_session_state_shape.py`、`tests/test_125_the_readings_are_their_own_operators.py`、`tests/test_122_operator_answer_carries_data.py`、`tests/test_88_viewport_entries.py`、`tests/test_83_operator_declarations.py`、`tests/test_67_help_is_visible.py`、`tests/test_87_gui_entries.py`、`tests/test_141_the_command_line_declares_its_answers.py`、`tests/window_ledger.py`（验收时补：test_125 那一条宿主理由跟着本票改）。其它 `tests/*`、`src/` 禁止改。
**Depends on:** 无

- §2.1 test_123：删格序（missing/extra 留）与谓词自检；§2.2 test_125：删"恰好五个"、timing 配对自检、state 家族同义反复，改手抄 `per_reading` 为从声明表取族；§2.3 test_122：`stdout.count('"data"')` 改成解析 JSON。
- §3.1 test_83：删 `"refusing"`、把 `"60/60 检查通过"` 改成数 `decl` 行、拒绝消息只点名缺的参数；§3.2 test_67：删判据自己的 `"not the same copy"`；§3.3 test_87：删短读数报告措辞、布局前提改成声明表参数数；§3.4 test_88：`assertEqual(sorted(...), ["backend"])` 改成 `assertIn("backend", ...)`；§3.5 test_141：删 `"does not render the parameter"`。
- 每处删/改都按票面"拦的真事"保留 rc、具名格、值；删的覆盖写进票的 Readings。

**Acceptance:**
- [x] `mise run build` 后 `mise run test --no-build --pattern 'test_123*|test_125*|test_122*|test_88*|test_83*|test_67*|test_87*|test_141_the_command_line*' -j 2` 绿。
- [x] 至少两条改写反证：加第六个读数仍绿；`data` 换成嵌套对象仍绿。
- [x] 只改上述文件；没有新测试文件；`## Readings` 写清删掉的覆盖与绿色读数。
- [x] 提交到分支，回报 branch + sha。

## Readings

### 改了什么（按 audit 的行）

1. §2.1 第 1 条（test_123 `shape_problems`）：只判集合（missing / extra），"同一套格写在另一种顺序里"那一段删掉。
2. §2.1 第 2 条：`test_swapping_two_declared_cells_turns_it_red` 整条删掉（交换两份声明再要 `shape_problems` 报红，并钉 `"another order"`）。注入记在下面反证 P1：答案少一格 / 多一格仍红。
3. §2.2 第 1 条：`assertEqual(len(self.names), 5)` 删；那条用例改名 `test_each_named_reading_declares_its_own_name_as_its_face`，只留逐名判面（第 4 条"留"的那半）。
4. §2.2 第 2 条：`timing_owners` 不再算 `problems`。配对（`reading.replace("_","") in when.lower()`）仍是族归属的唯一来源，判据要用它，但不判它；配不上的 timing 记 `None`，那时那一族的格不属于任何读数，留着的那条 `test_every_reading_owns_at_least_one_cell_of_the_state_document` 报红。
5. §2.2 第 3 条：state 家族 == ALWAYS / WITH_THE_SESSION 那一格的对账删（两侧是同一张声明表）。
6. §2.2 第 6 条：`per_reading` 手抄名单删，改成 `family_cells(owners, table, reading, about_a_frame)`；两张面按该读数的整族逐格比。state 从手抄的 8 格变成全部 31 格。
7. §2.3 第 1 条（test_122）：`stdout.count('"answer_carries_data"') == 算子数` 改成解析 JSON 后逐条判 `answer_carries_data in entry`，缺的算子逐个点名。
8. §3.1 第 1 条（test_83）：`assertIn("60/60 检查通过")` 改成数检查自己的行（`[ ok ] ` 行数 == `UNIT_CHECKS`）。audit 写的 "decl 行" 在这里数不出 60：`decl: ` 只标那 18 条声明检查，60 条检查各自一行 `[ ok ] `（实测见反证 P5）。
9. §3.1 第 2 条：`assertIn("refusing")` 删。
10. §3.1 第 3 条：`assertIn("not accepted by the interactive entry")` 改成 `assertIn("--model")`（`--model/--motion/--output` 三样里产品先点 model）。
11. §3.2 第 3 条（test_67）：`assertIn("not the same copy", problem)` 删（判别式自己已经点了行号与两侧的值）。
12. §3.3 第 1 条（test_87）：短读数报告的措辞六类断言删（标记、条目名、字符数、点名缺哪一行、两处 `"does not render"`、`"declared but not rendered"`）；留下两条 `assertRaises(ShortReading)`、`assertTrue(problems)` 与"点名了缺的那个参数"（值是声明表里的名字）。
13. §3.3 第 2 条：布局前提从"两段帮助里以长名字开头的行 >= 20、第二段入口 >= 8"改成声明表自己报的入口数与参数数（今天 11 个入口、77 条参数、24 个不同的名字）。靠它的 `both_stages` 成了死代码，一起删；第一段仍由 `stage_text(None)` 取。窗口冷启不变（test_87 仍是 83 次：各入口的页本来由参数表那条用例渲染，`_HELP_RENDERS` 同一份缓存）。
14. §3.5 第 1 条（test_141）：`assertNotIn("does not render the parameter", report)` 删。

### 删了什么覆盖、什么时候能重新立

1. 格序（test_123）：同一套格换一种同样正确的顺序不再红。重新立：格序成为产品承诺（进 `--help`、ADR，或出口报一条格序读数）。
2. "恰好五个读数"（test_125）：产品合法加第六个具名读数不再红在这一条；逐名判面与"每个读数至少拥有一格"都还在。重新立：产品自报读数条数。
3. timing 命名约定的自检（test_125）：一次把 `When<Reading>IsNamed` 改成不含读数名的合法改名不再由自检直接红；后果是那一族不属于任何读数，于是"每个读数至少拥有一格"红。重新立：产品自报每一次"什么时候在"归哪个读数。
4. state 家族的同义反复（test_125）：没丢覆盖，两侧本来就是同一张表。
5. 拒绝的整句（test_83：`"refusing"` 与 `"not accepted by the interactive entry"`）：换一句同样正确的拒绝不再红；留下的读数是 rc=2、不留产物、点名 `--model`。重新立：拒绝的成因进答案的具名格（`cause` / `code`）。
6. 汇总那句"60/60 检查通过"（test_83）：措辞不判，"这一跑跑了几条检查"仍由每条检查自己的行判。重新立：那句汇总变成具名读数。
7. 判据自己的判词（test_67 的 `"not the same copy"`、test_141 的 `"does not render the parameter"`）：没丢产品面。
8. 短读数报告的形状（test_87）：报告长什么样不再判；行为仍判——被截的页与被截的清单都是 `ShortReading`，"两处同时少一行"的页仍被判成产品的措辞。重新立：那份报告变成产品自报的一格。
9. 布局前提（test_87）：判据不再从"帮助里以长名字开头的行数"确认自己看得见帮助，产品把两个参数印在同一行不再红。这一面覆盖没了："第一段帮助一条名字都没印"不再由本模块红；第二段的参数表仍由 `TheEntryParameterTableIsTwoWayTest` 两向判。重新立：第一段帮助的全局旗子变成出口的具名读数。
10. "探针有且仅有 backend"（test_88）：探针合法多问一格不再红；`ONLY_IN_ONE` 仍管 viewport_dump / viewport_render 两个入口。重新立：探针的参数表由产品自报并带理由。

### 读数

- 改前（同一棵树 56013848、同一份 exe `57282ed6…`，改动用 `git stash` 挪开、工作树干净）：`build/test-results/20261026T150935Z-pattern-j2.txt` → `cases=71 passed=71 failed=0 errored=0 skipped=0 unknown=0 => green`（dirty=no）。
- 改后三趟（同一份 exe，不再重建）：`20261026T151347Z-pattern-j2.txt` / `20261026T151553Z-pattern-j2.txt` / `20261026T151714Z-pattern-j2.txt` → 每趟 `cases=70 passed=70 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `readings compare 150935Z 151714Z`：`passed 71 -> 70`。少的那一条是删掉的交换反证（`test_123…test_swapping_two_declared_cells_turns_it_red`）；另外两处是本票改名的用例（`test_125…test_every_cell_of_the_state_document_belongs_to_exactly_one_reading` → `…test_every_reading_owns_at_least_one_cell_of_the_state_document`，`…test_the_declaration_has_exactly_five_readings_and_each_has_a_face` → `…test_each_named_reading_declares_its_own_name_as_its_face`）。别的用例一条没变。
- 模块级（最后一趟）：test_122 4、test_123 3、test_125 10、test_141 17、test_67 4、test_83 4、test_87 11、test_88 12；窗口冷启 test_67 8/15、test_87 83/107、test_88 16/17，与改前逐条相同。
- 中途一次红（诚实记）：第一版把 audit 的 "decl 行" 照抄成 `len(decl_lines) == 60`，`20261026T150457Z-pattern-j2.txt` → `passed 69 failed 1`（`test_83…test_the_unit_binary_ran_every_check`，器械只印 18 条 `decl:` 行）。改成数 `[ ok ] ` 行后绿。
- `readings compare` 的 PERF 两格（floor 58.2→69.0、work 116.5→138.0）在契约外：同一台机器上另一趟在排队，不判。

### 反证（捕获读数与副本上做，产品源码没动）

脚本 `build/test-tmp/t12-proof/proof.py`：只 import 本票八个模块的读法与判定函数，输入是器械自报（`session_state_shape_test.exe`）、`mmdm --api-json` 的 JSON、单元二进制 `motion_edit_invoke_identity_test.exe` 的输出、`window_entries_report.exe` 的入口表，都是副本。20 条检查全绿：

- P1（test_123 的改写，两个方向）：今天那份普通答案（31 格）在改后判据下绿；把它换成另一两格顺序仍绿，而删掉的那段顺序判据在同一个副本上报 `the same cells in another order`；声明多一格 / 答案多一格都仍红。
- P2（§"加第六个读数仍绿"）：今天的声明表五个读数各自有族；给副本加一行第六个 `NamedReading`（`orphan`）与它自己那一格（`orphan_value`）后，留下两条承诺仍绿（逐名判面、"owns at least one cell"），而删掉的 `len(names)==5` 在同一个副本上是 6≠5、删掉的手抄 `per_reading` 在 `orphan` 上是空 → 处死。
- P3（§"`data` 换一种渲染仍绿"）：出口 60 个算子逐个带 `answer_carries_data`（改后绿）；把这一格的值换成嵌套对象 `{"cell": "answer_carries_data", "value": true}` 后仍绿，而删掉的文本计数在同一个渲染上是 120 次对 60 个算子 → 处死；把某一格的这一格删掉仍红并点名那个算子（`abc_selftest`）。
- P4（test_88）：探针表里多一格（`adapter`）后新写法仍绿，删掉的"有且仅有 backend"在同一个表上 `['adapter','backend'] != ['backend']` → 处死。
- P5（test_83）：今天那份 unit 输出数出 60 条 `[ ok ] ` 行（绿）；少一条即红；把汇总那句改成 `checks: 60/60` 后仍是 60 条 → 新写法绿、旧写法（`"60/60 检查通过"` 针）红。
- P6（test_87 的布局前提）：入口表 11 个入口、77 条参数（24 个不同名字），前提只读这张表；把同一批名字按"两个参数印在同一行"的合法渲染排出来，以长名字开头的行数从 22 掉到 21，而前提的数不动。

### 收尾两处（验收时补，同一分支）

1. `tests/window_ledger.py` 的 `WINDOWLESS_HOST_MODULES["test_125_the_readings_are_their_own_operators"]`：开头 "the five named readings are asked through the" 改成 "the named readings the declaration table carries are asked through the"——本票不再数五个，理由只说现在还在的那一面（两个面 + 每条 bracket 的 phases 账）。剩下的照旧：ONE session / one mmdm.exe 是这张表每一行要说的契约数（一次启动、不建窗口），不是清单数。看这张表的判据是自检档的 `tests/test_run_all_cold_start_budget.py`（`run_all.host_distribution_problems()`），它对理由只要求非空、模块真在、不在冷启预算表里；改后那条判据绿（读数见下）。
2. `tests/test_122_operator_answer_carries_data.py` 的 `import copy` 删掉：AST 扫过（`build/test-tmp/t12-proof/copy_check.py`），`copy` 只在第 5 行的 `Import` 节点出现一次，没有任何 `Name` / `Attribute` 读者；全文里 "copy" 也只命中那一行。

### 收尾两处的读数与反证

- 改前（这一趟的起点，20f2a3a5，工作树只差这两处）：上面那三趟 `cases=70` 已在这里；这一趟改成票面写明的 `test_122_operator*`（不再把隔壁的 `test_122_the_beat_clock_keeps_its_schedule` 带进来），所以是 65 条。
- `mise run build`（无编译请求，exe 未变 `57282ed6…`）后两趟：`20261026T153059Z-pattern-j2.txt` / `20261026T153239Z-pattern-j2.txt` → 每趟 `cases=65 passed=65 failed=0 errored=0 skipped=0 unknown=0 => green`。
- `window_ledger` 那一边的自检读数：`mise run test --no-build --pattern 'test_run_all_cold_start_budget*' -j 2` → `20261026T153300Z-pattern-j2.txt`，`cases=5 passed=5 => green`；读到那一行的是 `HostDistributionTableTest.test_the_two_tables_cover_the_budget_table_both_ways`（`run_all.host_distribution_problems()`）与 `BudgetTableShapeTest.test_the_table_itself_has_no_problems`（它下面也调同一条）。
- 反证（`build/test-tmp/t12-proof/ledger_proof.py`，只读这张表并调同一个判定函数）：改后那一条理由 `host_distribution_problems(...) == []`，`"five" in reason` 是 False；把同一条理由换成空白，同一个判定函数点名 `test_125…: the reason is empty […]` —— 这条判据仍有牙齿，它只要求"非空 + 模块真在 + 不在冷启预算表里"，不读理由里的数字。
- `import copy`：`build/test-tmp/t12-proof/copy_check.py`（AST）在 `tests/test_122_operator_answer_carries_data.py` 里只找到第 5 行那一个 `Import` 节点，没有 `Name` / `Attribute` 读者；全文 "copy" 也只命中那一行。删后 `test_122_operator_answer_carries_data` 的 4 条用例在 65 条那一趟里绿。

### 未决

- 反证 P2 的第六个读数用了一个今天的器械不认的 `when`：`tests/instrument_self_report.py` 的 `WHEN_TOKENS` 是闭集，产品真要长第六族，那份读者也得跟着扩，它不在本票 Files 里。
- test_123 的"红臂"从此只在票面注入表里（上面 P1）；模块里留的是控制臂与"每个答案恰好是声明的那几格"。
- `test_122_the_beat_clock_keeps_its_schedule` 被 `test_122*` 带进这一趟（不是本票文件）：它的整段读数是时间读数，每趟都不同（这趟 51.5s→53.1s、槽位计数与滞后都变了），没有判据因此红。
- 收尾那两处之前，`import copy` 与 `window_ledger.py` 的那句都留在原处（前者归票 20、后者不在 Files 里），这一趟一并清掉了。
