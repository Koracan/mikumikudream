# 11: 一个名字两条路（`dump_bones` 的两条路合成一条算子）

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

**Status:** ready-for-agent

- [ ] 命令行那条路逐字节不变：同一份输入、同一串 flag，改动前后两次运行产出**同一个 sha256 的产物**、同一段
      结论文本、rc=0、`[OK]` 那一行的样本数与字节数相同。
- [ ] 命令行那条路今天有的拒绝**一条都不许放宽**（逐条给读法）：`--substeps` 无 `--profile` 那条 flag 判据仍是
      rc=2 且 `[FAIL] dump_bones:` 那句**逐字不动**（Python 面同码同文，既有判据钉着）；缺 `--output` 仍是
      `validate_params` 的 rc=2；缺 `--model` 仍是 **rc=2** 的具名拒绝（不许变成 rc=1）；`--start`/`--end` 越界与
      次序、`--format` 不认识的取值、`--profile` 读不进来那一条（`ok=false` + 非零码）各自的结论与码与今天相同。
- [ ] 交互那条路：窗口前端里 `mmdm.invoke_operator("dump_bones", output=…)` 写出这个会话此刻那一帧的每骨世界矩阵，
      字段与数值格式与 `--format json` **逐字节同形**；数字必须出自**会话自己的求值器** —— 不许在算子层重算一遍，
      也不许物化出动作再喂回命令行那条路（实时预览下"从头重放"与"它此刻站的那一帧"不是同一份，理由就写在那一行
      注释里）。反证：把这条路改成走批量算一遍，判据要红。
- [ ] 一个动作一份实现、两条面逐字同码：判据**同时**驱动两个面（旧面 `mmdm.session.dump_bones(path)` 到票 08
      之前还在），同一个会话、同一帧、同一个拒绝情形下，rc 相同、结论那一句除各面自己的名字标签外逐字相同。
- [ ] 参数表那一格：一个名字一张表，"哪条路需要哪个参数"由**表自己**说得出来（帮助文本逐参数写清；`required` 只留给
      两条路都真的需要的 —— 今天 `--model`/`--output` 都是必填，按上面那条 `--model` 只留 `--output`）。判据钉住
      两件事：命令行缺 `--output` ⇒ 具名拒绝 rc=2；交互路**不给** `--model` ⇒ 跑得过。
- [ ] `--model` 是钉子不是装饰：交互那条路上点名一个**不是**这个会话此刻那个模型的值 ⇒ 具名拒绝、一个字节都不写；
      省略（或 `None`）⇒ 用会话此刻那个。给两条读法 + 一条反证（把钉子改成静默采用会话那份 ⇒ 红）。
- [ ] 交互那条路上不成立的开关**不许被静默忽略**：`--motion`/`--start`/`--end`/`--profile`/`--substeps`/`--vertices`
      与 `--format csv` 一律**具名拒绝**（说清"那几条是命令行那条路的选择；这条路写的是会话此刻这一帧、物理与会话一致"），
      `--format json` 收下（它写的就是那个形状）。逐条给读法，并且每条都要复述"一个字节都没写"。
- [ ] `answer_carries_data` 那一格：这条算子声明带数据（交互那条路必须，与那一族一致），而命令行那条路的答案
      **交得出**一份 JSON 对象 —— 今天它什么都不交，而"声明了却交不出"在两个出口是具名拒绝（`src/cli/embedded_python.cpp:192-202`、
      控制端口同一句）。两条路各给读法，四个前端（CLI / Python / 控制台 / 控制端口）形状一致。
- [ ] 声明表那一行：`dump_bones` 那一行**声明算子面**（不再是"没有面 + 说明撞名"），注册那一步改成**验收**
      （那个算子真的提供这一行的入口），撞名那条说明随之消失 —— 但"一行一面 = 同一句话 + 同一张参数表"这条等号
      （`tests/test_124`）要改成**按路**，不许改成"名字在就算"；反证：把表里那一行的面改回空 ⇒ 红并点名；
      票 122 那份"声明带数据的产品算子**就是**这一族"应当自动把它收进去（它从表里长出来），也要钉住这一半。
- [ ] 四类前端都不许出现"两条名单"：参数表、上下文那几位、带不带数据、'哪条路需要谁'都只能有一处出处
      （机读出口与文档从它渲染，不许手抄）。
- [ ] 名字与参数表是承诺：一个名字（`dump_bones`）、输出参数名 `output`、交互路不接 `--model` 之外的那几个开关 ——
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
