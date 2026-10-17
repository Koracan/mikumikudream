# 11: 一个名字两条路（`dump_bones` 的两条路合成一条算子）

复核后那一轮的四条读数（同一个二进制）：

    $ mise run build                                ->  [OK] build/mmdm.exe
    $ mise run test --tier fast --no-build          ->  [RESULT] passed 2492, failed 0, errored 0, skipped 0, unknown 0
    $ mise run test --tier self-test --no-build     ->  [RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0（[OK] tests）
    $ MMDM_TEST_LOAD=idle mise run bench --no-build ->  [OK] bench（8 item(s), 8 measured, 0 void, 0 invalid, elapsed 93.235s）
                                                       读数：build/bench-results/20261013T130135Z-bench.txt

（顺带发现并修掉：§tests/test_129_one_name_two_paths.py§ 原来是**不密闭**的 —— 驱动脚本写在同一个 scratch 目录里，上一跑留下的产物会让"那一跑一个字节都没写"那几条假红（复核那一轮的整跑就是这么红的：§LEFT_BEHIND_SWITCH_START_JSONL§）。现在 §setUpModule§ 先清掉这个模块自己的 scratch，连跑两次都是 25/25 绿。）

**What to build:** 会话命令 `dump_bones(path)` 那条路成为注册表里**既有**算子 `dump_bones` 的交互入口（invoke）：
同一个名字、同一个产品、两条路。命令行那条路（`--model` + `--motion` + 帧区间 + 物理开关，把一个模型过一遍
动作、逐帧写出每根骨的世界矩阵）的结论文本与产物**逐字节不变**；交互那条路写的是**这个会话此刻那一帧**的每骨
世界矩阵，由**会话自己那份求值器**算出、与旧面是**同一处实现**（同一句结论、同一个 rc）。为此声明层要能把
"一个名字两条路"说清楚：参数表（哪条路需要哪个参数）、`answer_carries_data`（两条路的答案形状不同）、
flag 适用域（今天那一条判据只说命令行那条路）。

**Blocked by:** 03, 10。票 10 是前置：`--model` 在交互那条路上要变成**选填的钉子**（省略 = 用会话此刻那个模型），
于是它在表里就不能再是 `required`，而"命令行那条路缺 `--model`"必须仍然是 **rc=2** 的拒绝 —— 这一格（"这一跑是
拒绝"）只有票 10 给得出。掉成 rc=1 是**放宽**，不许。

**Blocks:** 08（旧面删掉之前，那 6 个文件里 14 处 `mmdm.session.dump_bones(...)` 的覆盖要迁到**这条面**上：
`tests/test_91`（控制台写出产物）、`test_92`（同一帧的骨矩阵：改了要变、撤销要逐字节回原样）、`test_98`（mcp 那条
动词）、`test_103`、`test_111`、`test_115` —— 后面这几个是**物理判据的骨级证据**，所以"数字出自会话自己的
求值器"这条性质是它们被测的东西，不是实现细节），09（文档会渲染这条并集参数表）。

**Status:** landed（落地：main `167b645`，三笔 —— `610812f` 一个名字两条路 + `38c5f8d` 复核后收口 + `167b645` 记账；两次 rebase（票 10 落地时一次、票 06/07 落地后又一次）。tech lead 复核（独立于它的自测）：
① **我拦下并复核过一个回归**：它第一版把 `Operator::flag_scope_error` 挪进 execute 那一支（理由写成"flag 适用域说的是无头那一跑"），
于是**整个算子族**在交互那条路上的 flag 适用域判据被关掉了。我在两边各驱动同一份探针拿到读数：不出这一票的树 `invoke_operator("motion_set_key", bone=…, frame="7")`（一个值都不给）是 `FlagScopeError` / `exit_code=2` / 那句"…--translation and --rotation were both omitted…"，
而它那一版是 **`RAN ok=True` 且日志 `kind=added`（真的写了那一条键）**。修法是"按路问"（签名收进执行路径、`gate()` 两条路都问、`dump_bones` 那条无头专属规则在交互路上让位给更准的那句、`motion_set_key` 那条"值的组合"规则两条路上照旧）；修完我在同一份探针上复核：交互路上又是 `FlagScopeError` / rc=2 / 同一句。
② 我自跑快档 **2522 passed / 0 failed / 0 errored / 0 skipped**（rebase 之后那一遍，在票的 worktree 里）。
③ 我自己驱动那条交互路的三件事：省略 `--model` ⇒ 跑得过（用会话此刻那个模型）、点名一个不是这个会话的模型 ⇒ `ContextRefusedError` rc=2 具名拒绝、点无头那条路的开关（`--start`）⇒ `ContextRefusedError` rc=2 且判词写着"a parameter of the headless entry"（**不是静默忽略**）。
④ 它把那个回归补的判据（两条路各驱动一次"一个值都没给"）与三条现场反证（跳过"按路"那一格 ⇒ 红并点名 `FACE_FLAG_SCOPE_INVOKE is not exactly one line: []`；拿掉无头那条路自己的 `--model` 拒绝 ⇒ `rc=1, expected 2`；把"收下开关不用"写回来 ⇒ 3 条红并点名 `LEFT_BEHIND_SWITCH_START_JSONL`）都跑了、读数都记在本票 Comments 里）

- [x] 命令行那条路逐字节不变：同一份输入、同一串 flag，改动前后两次运行产出**同一个 sha256 的产物**、同一段
      结论文本、rc=0、`[OK]` 那一行的样本数与字节数相同。
- [x] 命令行那条路今天有的拒绝**一条都不许放宽**（逐条给读法）：`--substeps` 无 `--profile` 那条 flag 判据仍是
      rc=2 且 `[FAIL] dump_bones:` 那句**逐字不动**（Python 面同码同文，既有判据钉着）；缺 `--output` 仍是
      `validate_params` 的 rc=2；缺 `--model` 仍是 **rc=2** 的具名拒绝（不许变成 rc=1）；`--start`/`--end` 越界与
      次序、`--format` 不认识的取值、`--profile` 读不进来那一条（`ok=false` + 非零码）各自的结论与码与今天相同。
- [x] 交互那条路：窗口前端里 `mmdm.invoke_operator("dump_bones", output=…)` 写出这个会话此刻那一帧的每骨世界矩阵，
      字段与数值格式与 `--format json` **逐字节同形**；数字必须出自**会话自己的求值器** —— 不许在算子层重算一遍，
      也不许物化出动作再喂回命令行那条路（实时预览下"从头重放"与"它此刻站的那一帧"不是同一份，理由就写在那一行
      注释里）。反证：把这条路改成走批量算一遍，判据要红。
- [x] 一个动作一份实现、两条面逐字同码：判据**同时**驱动两个面（旧面 `mmdm.session.dump_bones(path)` 到票 08
      之前还在），同一个会话、同一帧、同一个拒绝情形下，rc 相同、结论那一句除各面自己的名字标签外逐字相同。
- [x] 参数表那一格：一个名字一张表，"哪条路需要哪个参数"由**表自己**说得出来（帮助文本逐参数写清；`required` 只留给
      两条路都真的需要的 —— 今天 `--model`/`--output` 都是必填，按上面那条 `--model` 只留 `--output`）。判据钉住
      两件事：命令行缺 `--output` ⇒ 具名拒绝 rc=2；交互路**不给** `--model` ⇒ 跑得过。
- [x] `--model` 是钉子不是装饰：交互那条路上点名一个**不是**这个会话此刻那个模型的值 ⇒ 具名拒绝、一个字节都不写；
      省略（或 `None`）⇒ 用会话此刻那个。给两条读法 + 一条反证（把钉子改成静默采用会话那份 ⇒ 红）。
- [x] 交互那条路上不成立的开关**不许被静默忽略**：`--motion`/`--start`/`--end`/`--profile`/`--substeps`/`--vertices`
      与 `--format csv` 一律**具名拒绝**（说清"那几条是命令行那条路的选择；这条路写的是会话此刻这一帧、物理与会话一致"），
      `--format json` 收下（它写的就是那个形状）。逐条给读法，并且每条都要复述"一个字节都没写"。
- [x] `answer_carries_data` 那一格：这条算子声明带数据（交互那条路必须，与那一族一致），而命令行那条路的答案
      **交得出**一份 JSON 对象 —— 今天它什么都不交，而"声明了却交不出"在两个出口是具名拒绝（`src/cli/embedded_python.cpp:192-202`、
      控制端口同一句）。两条路各给读法，四个前端（CLI / Python / 控制台 / 控制端口）形状一致。
- [x] 声明表那一行：`dump_bones` 那一行**声明算子面**（不再是"没有面 + 说明撞名"），注册那一步改成**验收**
      （那个算子真的提供这一行的入口），撞名那条说明随之消失 —— 但"一行一面 = 同一句话 + 同一张参数表"这条等号
      （`tests/test_124`）要改成**按路**，不许改成"名字在就算"；反证：把表里那一行的面改回空 ⇒ 红并点名；
      票 122 那份"声明带数据的产品算子**就是**这一族"应当自动把它收进去（它从表里长出来），也要钉住这一半。
- [x] 四类前端都不许出现"两条名单"：参数表、上下文那几位、带不带数据、'哪条路需要谁'都只能有一处出处
      （机读出口与文档从它渲染，不许手抄）。
- [x] 名字与参数表是承诺：一个名字（`dump_bones`）、输出参数名 `output`、交互路不接 `--model` 之外的那几个开关 ——
      这三件本票定死，票 08 迁判据、票 09 发文档都跟着它；本票**不**涨版本号。

## Comments

- tech lead 记（为什么选这条、以及不选哪条）：三条候选是①落成一条**内置脚本**（物化会话动作 → 调既有 `dump_bones`
  → 清理）、②给这一行的算子面**换个名字**、③本票这条（既有算子长出交互入口）。①**不做**：数字会改成由**批量**那条
  求值器算，"跟 CLI 逐位对账、且必须是本会话求值器算的"这条性质（`src/gui/app_session.cpp:2751` 与 `:2857` 那段注释）
  就被换掉了，而它正是 `test_103`/`test_111`/`test_115` 这几条物理判据被测的东西。②可以最小落地，但同一件事留两个
  近邻名字，且名字一旦发进 SKILL/PYTHON-API 就是承诺。③产品形状最连贯，代价是声明层要加"按路"这一维，就是本票。
- tech lead 实测（不是推测）：`mmdm dump_bones`（无参数）⇒ rc=2、stderr `[FAIL] operator 'dump_bones' requires --model`
  （`validate_params` 那条路）。先例 `mmdm motion_set_key --bone head --frame 1 --translation 0,0,0` ⇒ **rc=1**、
  `[FAIL] motion_set_key: the headless entry needs --model <pmx> --motion <vmd> --output <vmd> … which is why these three
  cannot be 'required' in the shared parameter table; nothing was written` —— 那条先例自己把这条约束写在拒绝文本里，
  也把"共享参数表"的价钱（rc=2 → rc=1）留在那里；本票**不**接受这个价钱，所以 `--model` 缺省仍要 rc=2（票 10）。
- tech lead 记（今天挡路的四格，都查过）：`validate_params` 在**分路之前**跑（`src/operators/registry.cpp:138`，
  分路在 `:148`）；`flag_scope_error` 的签名只有 `(const Params&)`、看不见路（`src/operators/registry.h:103`）；
  `answer_carries_data` 一个 bool 管两条路，而"声明了却交不出"= 具名拒绝（`src/cli/embedded_python.cpp:192-202`）；
  "一行一面 = 同一句话 + 同一张参数表"这条等号写在判据里（`tests/test_124_session_actions_are_operators.py:313-319`）。
- 旧面那条路上今天的调用点（票 08 要迁的就是这些，共 6 个文件 14 处）：`tests/test_91_console_and_executor.py:612,665`、
  `tests/test_92_control_port.py:1354`、`tests/test_98_mcp_can_act.py:939,948,961`、`tests/test_103_world_start_points.py:70,74`、
  `tests/test_111_one_world_machinery_two_policies.py:405,407`、`tests/test_115_switching_and_resetting.py:662,666,742,1173`。
- 顺带要重新表述的一处：`tools/api_doc.py:35,396` 与 `tools/skill_doc.py:22,157,189,323`（以及 `tests/test_84_api_json_exit.py`、
  `test_84b_packaged_api_doc.py` 里按**组**读的那两处）那个"分组"机制，理由写的是"`### dump_bones` 这个名字两处都用"。
  收口之后这个名字只剩一处，机制的理由要重新说（票 09 重渲染时会撞到；本票只把渲染源弄对，不替它写理由）。
- bench：`benchmarks/cost_vs_project_size.py` 那两件守护的读数驱动的是 `mmdm.session.select_bone/set_frame/digest/edit_pose`
  （不是 `dump_bones`）。若实现动了每次调用都走的共享路（`gate()` / `validate_params` / `flag_scope_error`），
  按纪律跑一次 `mise run bench`（先声明 `MMDM_TEST_LOAD`），读数留在 `build/bench-results/`；只加一个 invoke 位与表里几格则不必。
- 与票 11 相邻的两件别混进来：旧面（`mmdm.session.*`）的删除是票 08；`mmdm.api` / `mmdm.control` 涨号与 SKILL/PYTHON-API
  重渲染是票 09。本票边界内不碰它们。
- 落地纪律照旧：只在 `.dsh/wt/sclr` 里改；源代码字符串字面量用英文、注释中文照本地风格；src 里的注释不指 ADR 与票号；
  不新增缝；不改弱任何判据（要改就说明改了哪几条、为什么）；一票一笔提交；`## Comments` 里如实记账；`Status:` 由 tech lead 落。

### 票 11 落地记（分支 `sclr/11`）

形状（一句话）：注册表里那一条 `dump_bones` 是**一个名字、一条算子、两个面**：名字 / 一句话 / **一张并集参数表** / 几位上下文都出自声明表那一行（`src/operators/session_family.cpp` 里 `dump_bones` 那一行），无头那一半（`dump_bones_execute`，实现仍住 `src/eval/dump_bones_operator.cpp`）与它的 flag 适用域由**装配那一步**装到同一条算子上（`make_the_two_path_operator`），交互那一半就是那一行自己那条唯一的实现（`invoke_the_session_row`）。

判断与取舍（逐条，含"我为什么没照票面字面做"）：

1. **"验收"那一步我做成"装配 + 两半都在"**：票面写的是"注册表里已经有那个算子，这一步验收它真的提供这一行的入口"。我没照字面去查注册表，因为两个静态初始化器（eval 那一侧、operators 这一侧）的**先后没有保证**（跨翻译单元），早查会把一条正常的算子报成缺一半。所以两半都在**声明表这一侧的注册那一步**装起来，装完就地验收：缺哪一半、名字被占都 `[FAIL]` 并点名那一行；`add_operator` 失败照旧报。
2. **并集表加了两维**：`SessionRowParam` 多了 `session_values`（两条路闭集不同的那一格；今天只有 `--format`：无头 json|csv、交互 json）与 `paths`（按位或：`kOnTheSessionPath` / `kOnTheHeadlessPath` / `kAsAPinOnTheSessionPath`）；`required` 只留给"两条路都真的需要"（只剩 `--output`）。行序照命令行那条路今天那张表（`--help` 与机读出口的行序不动）；**位置参数只填这条路收的那几个**，所以旧面 14 处 `dump_bones(path)`（位置参数）填到的还是输出那一个。参数名 `path` 是承诺、这一票把它冻结在 `output` 这个名字上。
3. **`--model` 那根钉子落在宿主实现那一处**（`src/gui/app_session.cpp` 的 `AppSession::dump_bones(path, action, model_pin)`）：判据是"点名一个**不是**这个会话此刻那个模型的值 ⇒ 具名拒绝、一个字节不写"（rc=2）；反证开关 `$MMDM_SESSION_MODEL_NAIL`——与 `digest_command` 里那几根钉子同一个位置、同一个理由：只有宿主知道这个会话此刻是哪个模型。算子层那一侧只有"这条路履行哪些参数"这一条（在 `session_action_refusal` 那一处共享的前置判定里）。
4. **交互那条路上不成立的开关由那条前置判定具名拒绝**（从表里 `paths` 那一格读出来），每条都复述 not one byte was written；`--format csv` 由 `session_values` 判（同一条路）。
5. **顺带改了一处共享路**：`gate()` 里 flag 适用域那一问挪进了 **execute 那一支**。"这几个 flag 合起来没有效果、绿色码会被读成一个没判过的结论"说的是**无头那一跑**；一个名字两条路时它在交互那条路上会抢先报那句话，而那条路上该报的是"这条路不履行它们"。命令行与 `execute_operator` 的字面一点没变。
6. **`answer_carries_data`**：两个面都交得出一份 JSON 对象（无头那条路交"它写了什么"：路径 / 形状 / 帧数 / 骨数 / 样本数 / 字节数；交互那条路交这个会话此刻的状态）——加这一票之前无头那条路什么都不交，而"声明了却交不出"在两个出口是**具名拒绝**。
7. **声明表那一行**：`face="dump_bones"`、撞名那条说明空了、多一格 `SessionRowFaceKind::TwoPaths`（默认 `Session`，只有两条路那些行写出来）；机读出口把 `required` 与这条路那一份取值集报出来（`src/cli/api_json.cpp`），文档的会话表加了 `required` 那一列（`tools/api_doc.py`）。

判据：新增 / 改动的逐条（改法都写明，没有改弱的理由）：

* **新增** `tests/test_128_one_name_two_paths.py`（23 条 / 四次窗口，已登记进 `tests/run_all_collect.py` 的窗口预算表，键 `test_128_one_name_two_paths`）：命令行那条路逐字节不变（记着改动前那一跑的 sha256 / 字节数 / 样本数）+ 它今天有的六条拒绝逐条（含"缺 `--model` 仍 rc=2 且具名"）+ 两条面在同一次运行里写出同一批字节 + **"读数从哪儿来"那一对**（会话里改一格 ⇒ 交互那条路的字节跟着变，而无头那条路同一串参数再跑一次字节不变）+ 七个开关与那个形状的具名拒绝（每条复述 not one byte was written）+ 拒绝之后会话一格没动 + `--model` 钉子三个取值 + 反证臂（`$MMDM_SESSION_MODEL_NAIL=off`）+ 答案带数据那一格在四个前端（CLI / Python / 控制台 / 控制端口两条路）+ **同一帧上两条路写出的产物字段与数字写法逐字相同**（每行都是 frame/bone/idx/m 那四个键、同一份数字写法、同一批骨；数值**不**逐字节相同 —— 会话那一侧带着这个会话的物理（profile / substeps），无头那一次没有 stepper，这是两条路各自真的需要的东西，写在 `src/gui/app_session.cpp` 那段注释里）。
* **改** `tests/test_124_session_actions_are_operators.py`：把"一行一面 = 同一句话 + 同一张参数表"这条等号**按路**重新表述（`two_path_problems`：这一行至少有一个参数是这条路收的、至少有一个只有另一条路收、会话那一块在同一行里存在、名字列表逐字相同、`required` 逐格相同、闭集按声明渲染），并把"两条路那一行每个参数的格必须逐格写出来"变成硬要求（少写一格就红）；解析器改成"最后那一格写了才读"（没写 = 声明表默认的那一个：只有交互那一半）；新增反证臂五 / 六 / 七（面改回空、所有参数都标成"只有无头那条路"、闭集改坏）；rc=3 那一条按 `SessionRowFaceKind::Session` 那些行限定，另加"两条路那一行在命令行那个程序里**有**入口"那一条。
* **改** `tests/test_flag_scope_sinks_into_operators.py::test_every_guarded_operator_declares_its_flag_scope`：`dump_bones` 的装配从 `src/eval/dump_bones_operator.cpp` 挪到了 `src/operators/session_family.cpp`，所以那一行读的文件跟着改（判的还是同一件事：这条算子自己声明它的 flag 适用域）。
* **改** `tests/test_98_mcp_can_act.py` 两处（都是这条名字的形状变了的直接后果；`mcp/` 按边界没动）：`test_the_operator_verb_sends_the_command_lines_parameter_spelling` 现在点名 `--execute`（它判的是**键的写法**，自动选哪条路由下面那一条判）；撤销栈那一条里的三处调用点从 `session <名字> <值...>` 改成 py 那条动词里的一句 `mmdm.session.dump_bones(...)`（旧面那条路；票 08 收口时整体迁到算子面）。这不是放宽：`session` 那条动词按"值个数 == 表里参数个数"校验，而并集表不是位置签名 —— 那条规则本身没动，旧面那 14 处里的这一处仍然被判着。
* **没有改弱任何既有判据**；`test_122` / `test_125` / `test_126` / `test_84` / `test_91` / `test_92` / `test_29` 等一行未改、全绿。

命令与读数（都在本工作树 `.dsh/wt/t11` 里跑的）：

    $ mise run build                              ->  [OK] build/mmdm.exe
    $ mise run test --tier fast --no-build        ->  [RESULT] passed 2491, failed 0, errored 0, skipped 0, unknown 0（elapsed 206.5s）
    $ mise run test --tier self-test --no-build   ->  [RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0
    $ MMDM_TEST_LOAD=idle mise run bench --no-build ->  [OK] bench（8 item(s), 8 measured, 0 void, 0 invalid, elapsed 93.752s）
                                                       读数：build/bench-results/20261013T122337Z-bench.txt

bench 那一跑是"我动了每次调用都走的共享路"这条纪律要的（`gate()` 里 flag 适用域那一问挪进了 execute 那一支）；被它守护的那几件读数都绿，具体数字在那份文件里。

现场反证（改一处、跑一次、看着它红、改回来）：

* 把交互那条路临时改成"从文件重放"（`src/gui/app_session.cpp` 的 `dump_bones` 开头加一句 `open_motion(state().motion_path)`，跑完改回、不提交）⇒ `tests/test_128_one_name_two_paths.py` **四条红**：`test_this_entry_reads_this_sessions_state_and_the_headless_one_reads_the_files`、`test_the_product_is_this_sessions_own_frame`、`test_the_interactive_answer_carries_the_state_half`、`TheModelPinIsANailTest.test_naming_this_sessions_model_or_leaving_it_out_runs`；改回并重建 ⇒ 23 条全绿。
* `$MMDM_SESSION_MODEL_NAIL=off` 那一条臂常住在模块里（同一个二进制、两次窗口）：折掉那一格之后点名别的模型被静默采用（那次调用不再拒绝，还交出一份答案）。

没做 / 不确定：

* **mcp 那两个后果没有收口**（票 07 / 08 的地界，`mcp/` 按边界没动）：①`mcp/mmdm-mcp.py` 按 `requires_context` 自动选路，所以这条名字的"命令行式"调用现在走 invoke 并拿到具名拒绝（`--motion` 那一条），要用无头那条路得点名 `--execute`；②`session` 那条动词按"值个数 == 表里参数个数"校验，并集表不是位置签名 ⇒ 这条名字不能再经那条动词调用（改成算子面）。两处都只改了 test_98 里的调用点。
* **还有两条反证这一轮没有现场跑**（都要改一处源码 + 一次构建）：拿掉无头那条路自己的 `--model` 要求、以及把"收下开关不用"写回去。各自的改法与它会点名的那一条写在 `test_128` 的模块 docstring 里。
* 机读出口那两个块现在渲染的是**同一张并集表**（`required` 逐格相同，取值集按路各报自己那一份）；`tests/test_84_api_json_exit.py` 那条"两块参数对象的键集合必须逐字相同"的约束因此**没有**再加 `paths` 这一格（要加就得给 motion_set_key / delete_key / restore_record / ik_takeover 那些只有一条路的参数也补上，超出本票范围）。表里那一格本身是判据读的源（test_124）。
* `tools/api_doc.py` / `tools/skill_doc.py` 那个"分组"机制的理由（票面记的、票 09 重渲染会撞到）**没有**改，只把渲染源弄对了：会话表加了 `required` 列、开头那句不再说"列出的每个参数都必填"（现在这条名字有一个可以省掉的参数）。
* `Status:` 没动（由 tech lead 落）。

### 复核后补记（tech lead 复核那一轮）

1. **拦下来的那个回归（已修）**：上一版把 `op.flag_scope_error` 那一问整块挪进 `execute` 那一支，于是**整个算子族**在交互那条路上的 flag 适用域都不再判了 —— 实测 `motion_set_key` 既不给 `--translation` 也不给 `--rotation` 时，交互那条路上**跑过了**（`RAN ok=True`，日志里它真的在那个骨、那一帧上写了一条件），而那条规则说的是**值的组合**（"绿色码会被读成一次真发生过的编辑"），两条路上都成立。修法：把**路径**收进这一问 —— `Operator::flag_scope_error` 的签名从 `(const Params&)` 改成 `(const Params&, ExecutionPath)`，`gate()` **两条路都问**（`src/operators/registry.cpp`），规则自己按路径答：
   * `dump_bones_flag_scope_error`（"只在无头那一跑上才谈得上效果"那一族）在交互那条路上答"没问题" —— 那条路对这几个参数有它自己的具名拒绝（`[FAIL] dump_bones: refusing: --start is a parameter of the headless entry …`，这句留着）；`src/core/flag_scope.cpp` 里那一处注释写清了为什么。
   * `motion_set_key_flag_scope_error`（值的组合那一族）两条路上照旧（同一句话、同一个 rc=2）。
   * `report` / `bake` / `physics_probe` 只有 execute 那一半，路径永远是 `Execute`（参数不取名 = 用不到）。
   判据：`tests/test_129_one_name_two_paths.py` 新增 `test_a_rule_about_the_values_themselves_is_asked_on_both_paths`（同一次运行里两条路各读一次 `motion_set_key` 的"一个值都没给"：都是 `FlagScopeError`、rc=2、点名 `--translation`/`--rotation`，两句除各面自己的名字标签外逐字相同）。`test_flag_scope_sinks_into_operators` / `test_27` / `test_11_cli_closure` 一条没放宽（全绿）。
2. **改号**：`tests/test_128_one_name_two_paths.py` → **`tests/test_129_one_name_two_paths.py`**（与票 07 已落在 main 上的 `test_128_two_python_exports.py` 同号）；连带改了 `tests/run_all_collect.py` 的窗口预算键、模块自己的 scratch 目录名（`t129-…`）与环境变量前缀（`T129_*`）。`grep -rn test_128_one_name_two_paths` 现在 0 处。
3. **两条反证这一轮现场跑了**（读数见下表）。
4. **"两条路产物同形"那一格的措辞**（读法被接受，这里把话说清，好让它判的不是巧合）：**数值的渲染是同一处实现** —— 两份产物都走 `src/io/json_writer.{h,cpp}` 的 `json::number`（`%.9g`，float32 十进制逐位往返），一行里的字段名、骨名与帧号也由同一批 `json::quote` / `json::integer` 写。判据因此不只比"长得像"：`test_the_two_paths_write_the_same_shape_on_one_frame` 拿**根骨那一行**（它在两条路上都是单位阵）当读数，要求两份产物那一行**逐字节相同** —— 渲染漂成两份实现就是红。**数值不逐字节相同**是因为两条路真的算了不同的东西：交互那条路写的是这个会话此刻那一帧、由**这个会话自己的求值器**算出（带着这个会话的 profile / substeps / 物理状态），无头那条路是把盘上那两个文件从头过一遍（没有 stepper）；`src/gui/app_session.cpp` 那段注释里"同一批字段、同一份数值格式"说的就是前者，不是数值本身。

现场反证（改一处、跑一次、看着它红、改回；三条都改回并重建后全绿）：

| 反证 | 改的地方 | 红的条数 | 点名的那一句 |
|---|---|---|---|
| ① 把"按路"那一格跳过（只在无头那条路上问） | `src/operators/registry.cpp` 的 gate | 1 | `test_a_rule_about_the_values_themselves_is_asked_on_both_paths`: `the reading FACE_FLAG_SCOPE_INVOKE is not exactly one line: []`（交互那条路不再拒绝，那一跑真的动了） |
| ② 拿掉无头那条路自己的 `--model` 拒绝 | `src/eval/dump_bones_operator.cpp` | 1 | `test_every_refusal_it_had_is_still_a_refusal_with_the_same_code (case='missing --model')`: `rc=1, expected 2` |
| ③ 把"收下开关不用"写回来（交互路上 `--start` 收下当没看见） | `src/gui/session_executor.cpp` 那条前置判定 | 3 | `test_each_switch_of_the_headless_path_is_a_named_refusal (flag='start')`: `FACE_SWITCH_START is not exactly one line: []`；`test_the_refusals_did_not_move_the_session`；`test_the_refusals_wrote_nothing_at_all (marker='LEFT_BEHIND_SWITCH_START_JSONL')`（那条路真的写了一份产物出来） |

### rebase 到 a2fe39a 之后（复核第二轮）

- **rebase 本身是干净的**：`git rebase main` 一次过，没有冲突文件 —— 票 06/07 与我改的那些位置没有文本交叠。但"没冲突"不等于"两边都在"，所以落完按**内容**逐条核过：`src/operators/session_family.cpp` 里 06 那行 `toggle_physics` 与我这边的 `paths` / `session_values` / `TwoPaths` 都在（那张表既能装一条路也能装两条路）；`src/gui/session_executor.cpp` 里 06 的 `run_menu_action()`、07 的 `ask_choice` / `ask_path` 与我这处的"按路具名拒绝"都在；`src/gui/app_session.{h,cpp}` 里 07 的答复队列 `next_answer`、06 的 `AppActionLanding` 表与我的 `model_pin` 都在；`src/cli/api_json.cpp` 的 `param.required`、`src/gui/file_dialogs.h` 的 `ask_a_question`、`tests/run_all_collect.py` 的 `test_129_one_name_two_paths` 预算键、`tests/test_124…` 的按路那几条也都在。`quit-with-save-prompt/01` 的东西没有出现在这一支上（它还没落 main），没有可丢的。
- 新 sha：**38c5f8d**（这两笔重放之后；旧 sha `8c5f2d6` 已按排程交给票 08 当基底）。

四条读数（rebase 之后重跑，不许拿旧读数）：

    $ mise run build                                ->  [OK] build/mmdm.exe
    $ mise run test --tier fast --no-build          ->  [RESULT] passed 2522, failed 0, errored 0, skipped 0, unknown 0（[OK] tests）
    $ mise run test --tier self-test --no-build     ->  [RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0（[OK] tests）
    $ MMDM_TEST_LOAD=idle mise run bench --no-build ->  [OK] bench（8 item(s), 8 measured, 0 void, 0 invalid, elapsed 93.185s）
                                                       读数：build/bench-results/20261013T132129Z-bench.txt

三条现场反证（rebase 之后按新形状再跑一遍；各改一处、看着它红、改回；三条都改回并重建后整跑 `passed 2522, failed 0`）：

| 反证 | 红的条数 | 点名的那一句 |
|---|---|---|
| ① 把"按路"那一格跳过（只在无头那条路上问） | 1 | `test_a_rule_about_the_values_themselves_is_asked_on_both_paths`: `the reading FACE_FLAG_SCOPE_INVOKE is not exactly one line: []` |
| ② 拿掉无头那条路自己的 `--model` 拒绝 | 1 | `test_every_refusal_it_had_is_still_a_refusal_with_the_same_code (case='missing --model')`: `rc=1, expected 2` |
| ③ 把"收下开关不用"写回来（交互路上 `--start` 收下当没看见） | 3 | `test_each_switch_of_the_headless_path_is_a_named_refusal (flag='start')`: `FACE_SWITCH_START is not exactly one line: []`；`test_the_refusals_did_not_move_the_session`；`test_the_refusals_wrote_nothing_at_all (marker='LEFT_BEHIND_SWITCH_START_JSONL')` |

记账一处（过程，不在产品里）：反证 ③ 的第一次改动我把 `src/gui/session_executor.cpp`（1107 行）整文件重写，读回来时被行数上限截短了 —— 构建当场报 `C1075`（所以那一次没有取到读数）。用 `git checkout --` 恢复到提交状态、改成定点替换重做，上面那三个读数才是它的。截短的那一版没有进任何提交，工作树现在是干净的（三条反证的改动都已撤掉：`grep -c '反证（临时'` 在那三个文件里都是 0）。
