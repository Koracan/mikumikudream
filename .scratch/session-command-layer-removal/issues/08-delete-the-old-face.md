# 08: 删掉旧面（收）

**What to build:** 那一族名字（连同它的声明表、参数收集、分派、命名空间生成）与那个层在代码里留下的名字全部消失；mcp 的 `session` 动词消失。四类前端的行为与上一票之后**逐字节相同**——这一票只删掉另一套名字，不改变任何结论。

**Blocked by:** 04, 05, 06, 07, 10, 11.

**Status:** landed（落地：main `19a3ee3f`）。分支上的账：`db2b753b` 删掉旧面 → `7bc29df6`/`f3484937` 记账 → 两次重放（`61d62aeb`、票 06/07/B 落地后一次）→
判据重述三块（`a7e21f9f` t08c 主张级 + mcp 两处产品硬伤、`66cabea9` t08d 调用点、`1a2f2308` t08e 合成后做绿）→ `e3e0e553`/`d111f3f8` 调用者那一半与预置阶段 → `19a3ee3f` 票面恢复（重放时被吃掉的一整块记账补回）。

**tech lead 复核（独立于实现者的自测）**：
① 我自己在四个节点各跑过一遍快档；落地前那一遍是 **`passed 2552, failed 4, errored 0, skipped 0, unknown 0`**，4 条红**就是有意留给票 09 的那四条**（`test_108`×2 + `test_118`×2，同一句散文原来住在被删的那一节里）；**自检档 260 / 0**；`mise run portable-build` 跑到 `[OK] …\build\portable-build\mmdm.exe`，预置阶段 `name=package ran=1 rc=0` 且三条包内文档判据全绿。
② 我自己从产品输出读的最终读数：`--api-json` 顶层键 **6 个**（`session` 整个不见）、`operators` **44** 条；`--help` 里 `mmdm.session` **0 次**；脚本里 `getattr(mmdm,"session",…)` ⇒ `NO-SUCH-ATTR`；mcp `session`/`shot` 都 `no such entry …（it declares: help, kill, list, op, py, request, status）`；**四类前端逐字节相同** —— CLI `dump_bones` 产物 sha256 `18faf1c0bbc6eb5d`、窗口那条交互路产物 sha256 `2030ebd011e926b1`，两条都与删之前的 main 逐字节相同。
③ bench 在合成后的树上单独跑过一次（先声明 `load=one bench run alone (…)`）：`8 item(s), 8 measured, 0 void, 0 invalid`（`build/bench-results/20261013T162413Z-bench.txt`）—— 这一票把 `benchmarks/*.py` 五个文件与 `tools/per_command_baseline.py` 的**被测命令声明文本**全换了，属于'被它守护的契约改了'，所以必须跑。
④ **我拦下/查出并修掉的产品缺陷**（都不是判据问题）：`mcp/mmdm-mcp.py` 被删动词那一次编辑**吃掉了 `api_table()` 的 def 行**（`op`/`request` 一调就 NameError，而 `--help`/`list` 照样绿 ⇒ 只看用法文本的判据发现不了）与 **`COMMANDS` 少了 `kill` 那一行**；`tools/check_portable.py` 还在调已删的 `api_doc.session_commands` ⇒ **预置阶段 AttributeError、全量档一个模块都跑不起来**；`benchmarks/` 两处机械迁移把带双引号的表达式塞进 JSON 字符串**没转义** ⇒ 那几条请求常量根本不是合法 JSON、一跑就 `JSONDecodeError`。
⑤ **我自己的两个教训（写在这里免得下一个人重犯）**：(a) 我先前把 mcp 那句动词表原样打印出来当证据，却没拿它跟'应该有哪几个动词'对账，于是漏掉了 `kill` —— **读一份清单不等于拿它对账**；(b) 这一票我按'文件清单'分配任务，**漏了四类调用者**（`set_session_binding(` 改名、文档那一节、裸字符串 `"session"`/`"shot"`、`tools/check_portable.py`），后两轮因此改成**按'被删的名字'找调用者**与**按'这一档必须绿'当契约**。
⑥ rebase 的一处坑（记下来）：`git rebase` 冲突里 `--theirs` 是'正在重放的那一笔的原始版本'，**不等于分支的最终内容** —— 我第一遍解冲突时因此吃掉了 t08c 那一整块记账与我在 main 上写的号更正，核对（段落标题 + 行数 552→472）时发现并从重放前的分支头 `00f5eaed` 整份取回 + 手工补回更正。

**有意留下一段时间的红（不属于本票）**
- **交给票 09 的四条**：`tests/test_108_…` 与 `tests/test_118_…` 各 2 条（那句 'the same edit writes the same bytes in both previews…' 原来住在被删掉的那一节里；判据一字未改，09 重渲染时补回存活的节）。
- **全量档既有红（我在 main 的内容上跑干净基线量出来的，与本票无关）**：`test_60_file_actions` **整模块 void**（`started 34 windows (budget 31)`）、`test_61`×2、`test_62`/`test_63`（动作表/账 `20 != 19`，票 06 的 `mmdm_action_view_physics`）、`test_65`（票 10/11 集中拒绝句之后的旧判词）。这四条/五个模块由 tech lead 在本票落地后单独收。

- [ ] 那一族名字在四类前端上都不再存在，且报的是"没有这个名字"，不是含糊的失败。
- [ ] 代码里不再有那个层的词（含面向用户的 `session.` 前缀判词）；帮助与机读出口里也不再出现。
- [ ] mcp 只剩算子与脚本那两条动词，SKILL 与帮助里不再有第三族措辞。
- [ ] 四类前端的行为与删之前逐字节相同。

## Comments

- tech lead 记（本票开工前）：`dump_bones` 那一行的算子面**不是空的了** —— 票 11 让它成为既有算子 `dump_bones` 的交互入口。所以本票迁移旧面那些调用点时，落点是**同一个名字的那条面**，不是新名字：清单（6 个文件 14 处）与"哪些判据靠它就是骨级证据"写在票 11 里。`mmdm.session.dump_bones(path)` 这个关键字面（`path`）随旧面一起消失，收口后是那张并集参数表上的 `output`；`--model` 在交互那条路上是钉子（省略 = 会话此刻那个模型）。
- 票 10（"这一跑是拒绝"那一格）也在本票之前：会话动作里需要读会话才知道做不做得了的那些拒绝，在算子面上今天是 rc=1，旧面删掉之后就只剩那一族面了 —— 那几处必须在旧面消失之前变成真拒绝。
- tech lead 记（票 10 与票 07 落地后补）：① 迁移清单在票 11 那 6 个文件 14 处之外**还要加上** `tests/test_127_the_answer_says_it_refused.py`
  （票 10 的判据里有 4 处旧面调用，它拿旧面当"同一件拒绝、同码同句"的对照臂），落点是收口后那条面：参数名是 `output`、`--model` 在交互路上是钉子；
  ② 判据模块的号已经动过几次（127 归票 10、128 归票 07、129 归票 11、130 归 `quit-with-save-prompt/01`）—— 你若要新建模块，号从 **131** 起（tech lead 更正：先前这里写「129」是错的）；
  ③ 旧面消失之后，`tests/run_all_collect.py` 里那张窗口冷启预算表**按删完之后的实际启动数**改（它自己的机制：多起一次就多一次，别手抄常量）。
- tech lead 决议（本票开工前，**按这条做**）："那一族名字连同它的声明表全部消失"要按**今天**的产品读，不许按写这张票时的形状读。
  票 03/04/11 落地之后，算子层那张表（`src/operators/session_family.{h,cpp}`）已经不是"旧面的渲染源"：它是**算子面自己的声明**
  （名字 / 一句人话 / 参数表 / 上下文那几位 / 带不带数据）与宿主那一条分派的**唯一**出处 —— 票 11 之后连 `dump_bones` 那一行也在里面。
  把它删掉等于把算子面的声明一起删掉，那是删产品，不是删旧面。
  ⇒ 本票的边界：**旧面消失 = 四类前端上再也没有那套名字**（`mmdm.session.*` 命名空间、面向用户的 `session.` 前缀判词、
  `--api-json` 的 `session` 那一块、mcp 的 `session` 动词、SKILL / 帮助里那一族措辞、以及"按旧面命令名分派或渲染"的那几段代码），
  而它留给算子面的东西**一件不少**地活下去。
  同时把"那个层的词"从**代码里的名字**上收掉（勾选项判的就是这个）：那张表与它的类型不该再叫"某个 session 层"的名字 ——
  它的东西是"会话上的动作与四条点名读数"，按这个叫法重命名（文件 / 类型 / 函数 / 字段）；`SessionActions` 这种"会话"本身的名字**留着**
  —— 会话是这一层真实存在的东西，被删掉的是**另一套名字**。
  判据不许因此放宽：`--api-json` 的 `session` 键**整个不见**、四类前端上 `mmdm.session.x()` 报"没有这个名字"、mcp 只剩算子与脚本两条动词、
  行为与删之前逐字节相同（删前删后各跑同一串命令比 sha256，别读代码）。
- tech lead 给的"删之前"现场读数（你自己再取一次，别只信这一份；都在 main `9c222f9` 的构建上取，摘要与正文我留在
  `%TEMP%\payload-before-08-{cli,gui}.json`）：`mmdm.exe --api-json` 的顶层键 7 个（`control_port, exit_codes, operators,
  python_module, schema, session, version`），`session` 是**一份 23 行的数组**（正文里占约 7184 字符），`operators` 43 条；
  `mmdm_gui.exe --api-json` 只多一个 `python_module_gui`。删完之后：`session` 这个**键整个不见**、`operators` 少掉"这一行原来靠旧面存在"的那些（数量与理由要写在你的记账里）、
  其余逐字节不变；四类前端（命令行 / 窗口 / 控制端口 / 脚本）的结论与产物逐字节相同 —— 这一条要用"删前删后各跑一遍同一串命令并比 sha256"来判，不是靠读代码。

## Comments（实现者记账，票 08 第一轮）

**先记一条** —— 本票在**旧基座**上做完的（见给 tech lead 的说明）：我这一支切自旧票 11（`8c5f2d6`），
而它**没有**票 06 / 07 / 09 落进 main 的产品改动。`git diff 8c5f2d6 main --stat` = **37 文件 / +2631 −291**：
`src/gui/python_ui_module.cpp`(+233)、`session_executor.cpp`(+384)、`shell.cpp`(+102)、`shell.h`(+9)、
`app_session.h`(52)、`file_dialogs.{h,cpp}`(+129)、`main.cpp`(+24)、`tests/test_128_two_python_exports.py`(+615)、
`tests/test_59_window_wiring.py`(+253)、`tools/check_portable.py`、`tools/cjk_literal_allowlist.jsonl`…
⇒ 本票的工作已提交在旧基座上（一笔 `e76ea6ef`，随后一笔记账），**重放到 main 的那一步（`git rebase --onto main 8c5f2d6`）
按 tech lead 的指令暂缓**（等 `quit-with-save-prompt/01` 落 main 之后一次合并 06/07/B 三票，只解一轮冲突）。
下面所有读数都是在**旧基座**上取的，重放之后必须**重取一次**（这一点不满足之前，勾选项一律不动）。

### 删了什么 / 活了什么

**删掉（四类前端上都不再存在）**
- 那个 Python 命名空间：`mmdm.session.*` —— `dir(mmdm)` 里没有 `session`（真读数：`HAS-OLD-NAMESPACE False`、
  `MODULE-ATTRS …invoke_operator`（少了 `session`））；同一个模块在**脚本入口 / 控制台 / 控制端口**三条路上同一结论。
- `--api-json` 的 `session` 那一块：顶层键集合从 7 个变 **6 个**（少了 `session`），
  整份文本里 `"session":` 那一行**整个不见**（版本号没动，那是票 09 的）。
- mcp 的 `session` 与 `shot` 两条动词（`shot` 只是 `session screenshot` 的捷径）：两条都 rc=3 "no such entry"，
  用法文本末行报的动词表只剩 `kill, list, op, py, request, status, help`。
- 面向用户的 `session.` 前缀判词：`SessionCaller.label` 现在就是那条算子的名字（`session_executor.cpp`）；
  帮助里那一句 `the script sees it as mmdm.session` 改成 `the script drives it through the operators`；
  `entries.cpp` 的 `python` 入口说法同改。
- 按旧面名字分派/渲染的那几段代码：`attach_session_namespace` / `py_session_command` / `kSessionMethod` /
  `WindowSessionBinding::run` / `WindowSessionActions::run_as_session_commands` / `kSessionStateInjection`(验收注入) /
  `append_session`(`--api-json`) / `SessionCommandResult` / `SessionBinding::{run,state_json,has_session,has_window,surface}` /
  `ScriptReport::state_json` / `api_doc.{session_commands,session_section_problems,api_doc_session_*}` /
  `skill_doc` 里按组分辨"会话命令那一节"的那一支 / mcp `cmd_session`+`cmd_shot`+`session_call`。
- 包内那份 PYTHON-API 的渲染器**不再渲染** `## Session commands` 那一组（渲染源那一件事留给票 09）：
  现在 `## The module` / `### Exit codes` / `### Refusals` / `## Operators` 四组，
  `api_doc_problems(...) == []` 且 `skill_doc_problems(...) == []`（真跑过，701 行 / 121 行）。
- `mmdm.session.log()` 落到**没有新面**：那一格计数没有面向脚本的读者（这一版的定论）。

**活下来（一件不少）**
- 那一张声明表与照它注册的那些算子：文件 `src/operators/session_decls.{h,cpp}`、
  类型 `SessionDecl / SessionDeclParam / SessionDeclKind / SessionDeclContext / SessionDeclFaceKind / SessionDeclParamPath`、
  函数 `session_decls() / find_session_decl()`；23 行一行不少（含 `dump_bones` 那条"一个名字两条路"与
  `log` 那条"没有算子面，为什么"写在 `face_note` 里）。
- `--api-json` 的 `operators` 一条不少（删前删后都是 43 条：那一族本来就已经注册在同一个注册表里）。
- 会话本身的名字留着：`AppSession / TimelineSession / SessionActions / SessionBorrow / SessionAccess`（见下条）。
- 控制台与控制端口那条"窗口跟着会话走"的路：原本靠旧面脚本里点名（`run_as_session_commands` 置位），现在
  `SessionAccess::the_script_named(operator_name)`（**只有脚本那条路**问它，判定仍是唯一那一处 `names_the_appearance`），
  端口收尾照旧读走那个位。这是本票唯一一处**行为等价性的重建**（不重建就等于那一条静默失效）。

### 判据逐条（改了哪一条 / 为什么 / 判的是不是同一件事）

1. `tests/test_91_console_and_executor.py` 的 `DECLARATION`：路径 `session_family.cpp` → `session_decls.cpp`，
   起止标记 `const std::vector<SessionDecl>& session_decls()`，行形状从 9 格改成 7~8 格
   （`{name, params, doc, kind, context, creates_the_session, face_note[, face_kind]}`；旧面的那一格名字与
   `operator_face` 那一格合成了一格 `name`）。判的还是同一件事（"声明表是唯一那一份"）。
2. `tests/test_124_session_actions_are_operators.py` 的小解析器：同上（路径 + 切分标记 + 格数）。
3. `tests/test_32_invoke_identity.cpp`：读表那一处从 `row.operator_face` 改成"没有算子面 = `face_note` 非空"，
   名字取 `row.name`。同一件事。
4. 机械迁移（脚本做的、可复核）：`mmdm.session.NAME(位置参数)` → `mmdm.invoke_operator("NAME", 关键字…)`，
   参数名按声明表（`dump_bones` 的位置参数落 `output`，`--model` 是钉子）；35 个文件（tests 30 / benchmarks 5 /
   `tools/per_command_baseline.py`）已过一遍并**逐个 `ast.parse` 过**。
5. **还没重述的（红）**：`test_91`（`mmdm.session` 模块面那几族判据 + `log()` 那些读数）、`test_92`（信封里的旧面调用）、
   `test_98`/`test_97`（mcp 的 `session` 动词那一支要改成"没有这条动词"）、`test_105/106/107/110/112/114/115/117/118/119/121/125/126/127`
   （拼名字 `"mmdm.session.%s()"`、`session = mmdm.session` 别名、`log()[-1]` 那几处）、
   `test_84` 的 `session` 块那一支、`test_108/118/15` 里围着那份文档"会话命令那一节"的那几条。
   这些**没有删**，只是还没改成新面 —— 重放之后接着做。
6. 新建 `tests/test_131_the_old_face_is_deleted.py`（12 条，12/12 绿）：那一族在**四类前端**上都不在（脚本入口 /
   控制台 / 控制端口 / 机读出口 + mcp + 帮助），且**反证四条**（喂一份顶层键带 `session` 的假取数、喂一个还带着
   那个命名空间的假模块结论、喂一句还叫 `session.<名字>` 的假拒绝、喂一份少一条读数的取数 ⇒ 各自必须红并点名）；
   正控是 `state` 那份 25 格文档与 `appearance` 点名多出来的那几格。名字表读的是声明表源码（不抄名录）。
   预算键已加进 `tests/run_all_collect.py`（3 次冷启：脚本入口 / 探针控制台 / 离屏控制端口）。

### 命令与结果

- `mise run build` ⇒ `[OK] …\build\mmdm.exe`（旧基座）。
- 删前删后各跑同一串命令（四类前端 × 同一串 23 条动作 + 产物 sha256 + `--api-json` 键集合 + 逐行差分），
  脚本与读数在 `%TEMP%\t08-readings\{faces.py,before,after}`：
  - 四类前端的**产物 sha256 逐字节相同**（`baked.vmd / bones.jsonl / project.json / shot.png(MISSING)`，四个前端各自比过）；
  - 逐行差分只剩三类：① 本票**故意删掉**的那几行（`session` 键、`MODULE-ATTRS` 里的 `session`、
    脚本入口那句 INFO 的措辞）；② **计时读数**（`[OK] dump_bones (read 0.5 ms …)` vs `0.7 ms`）；
    ③ `export_baked_vmd` 那句日志里临时目录的随机段/pid。**没有第四类**；
  - `--api-json`：键集合 7 → 6（少 `session`），`"session":` 行数 1 → 0，其余逐字节不变。
- `mise run test --tier fast --no-build`（旧基座，机械迁移之后）⇒ **红**：上面第 5 条那批模块还没重述，
  外加 `test_flag_scope_sinks_into_operators` 还在读旧路径的表源码。
- `MMDM_TEST_LOAD=… mise run bench --no-build` ⇒ **还没跑**（记账时如实记：`benchmarks/*.py` 五个文件已迁到算子面，
  但读数要等重放之后跑）。

### 没做的 / 不确定的

- 重放到 main（等 B 票落 main，一次合并三票）+ 重放之后的**全部重跑**（build / fast / self-test / portable-build / bench）。
- 第 5 条那批模块的重述（含它们里面围着旧面的那几条判据的处置 —— 一律"按新形状重述、不删弱"，逐条记账）。
- 上面四条勾选项**一条都没勾**：读数与重跑都没满足 `四类前端逐字节相同` 这条纪律的最后一步。
- 不确定：`SessionAccess`/`WindowSessionAccess` 这两个重命名（`SessionBinding`/`WindowSessionBinding`）算不算
  "那个层的词" —— 我按"binding 不是那一层的词、被删的是那一套名字"判的，理由是它今天只剩"借上下文 + 报账"两件事；
  若你认为该保留原名，回退成本很小（纯改名）。

### 判据重述（t08c：会话上那些动作搬到算子面）

本轮改动一律是"按新形状重述、不删弱"：每一条都说清改前判什么、改后判什么。读数都是单模块
`mise run test --pattern "<模块>" --no-build`（构建新鲜；只有 test_15 那两条要与便携包，见下）。

- `tests/test_91_console_and_executor.py`（**56/56 绿**，窗口冷启 31 ≤ 预算 34）：控制台那一句改成
  `console:mmdm.invoke_operator('dump_bones' …)`；`mmdm.session.log()` 那条读数没了 ⇒ **正控**改读
  `state()['data']["account_lines"]`（与 `[STEP] account_lines` 那一行对账），脚本入口那一格改读 `ACCOUNT int <n>`；
  参数写错 ⇒ `InvalidParamsError`（不是 `ContextRefusedError`）；声明表那一族改成 `TheDeclaredParameterTableIsTheOnlyOneTest`；
  `set_session_binding(` → `set_session_access(`（5 处）；`$MMDM_SESSION_STATE_JSON` 那条注入的类**删掉**、换一行重锚注记
  （那条主张活在 test_122 的进程内仪器里）。
- `tests/test_92_control_port.py`（**154/154 绿**）：命名那一行改成 `mmdm.invoke_operator('%s')['data']`；
  `EXECUTOR_BINDING` 改成 `set_session_access(`。
- `tests/test_84_api_json_exit.py`（**89/89 绿**）：删掉那个声明表读者，新增 `DELETED_EXIT_KEY` / `DELETED_DOC_GROUP` /
  `DELETED_DOC_ROW` 与两条**缺席**判词（顶层键集合没有 `session`；那份文档里没有那一节与那一行）；
  反证臂：喂一份带 `session` 的取数、一份还带 `### log` 的文档 ⇒ 各自必须红并点名；skill 指针那条改成"不许指向被删的那一节"。
- `tests/test_112_the_mode_is_a_session_cell.py`（**23/23 绿**）：三面（端口 / 脚本 / 会话账那一行）读数改成
  `answer["log"][0]` 与 `state()['data']['preview']`；取数改读 `payload["operators"]`。
- `tests/test_124_session_actions_are_operators.py` 与 `tests/test_126_the_account_and_the_front_end_record.py`
  （与 122 一起 **45/45 绿**）：声明表搬到 `src/operators/session_decls.cpp`，`parse_rows` 的键改成 t08d 接口要的
  `name`（面子上的名字）+ `face_note`（非空 ⇒ 这一行不在算子面上）；那一格读数的红证改成 `.replace("false, kCountFaceNote", 'false, ""')`。
- `tests/test_flag_scope_sinks_into_operators.py`（**绿**）：那一行源码路径改成 `src/operators/session_decls.cpp`。
- `tests/test_97_mcp_skeleton.py`（**29/29 绿**，冷启 1/1）：`help state` 那条动词的判词换成"它不存在（rc=3，点名 no such entry）"，
  并把"`help` 那一份读数里不许再有 `session` 这个 kind"摆成同一个名字的正控（那个名字从前两族里都有）。
- `tests/test_98_mcp_can_act.py`（**35/35 绿**，冷启 **4/4**）：驱动会话一律改走 `py`（`act(name, **params)` 拼出来的那一段 ==
  **从前那条动词生成的同一串字节**，判别处逐字节比）；截图改走 `py`；两条被删的动词判**缺席**：`session` / `shot` ⇒
  rc=3「no such entry」+ 用法末行动词表里没有它们；"会话动词生成的那段 == 手写的那段"改成"`py` 拼出来的那串 ==
  `request` 原样递进去的那串"（反证臂仍在：换一个写法就是另一串）；不认识的名字改成"照发给算子面（那份实现自己具名拒绝，rc=2）"；
  缺窗口/缺会话那两句的**读数**改成按内容取行（`[FAIL] …`），缺会话那句改从**窗口自己的脚本入口**读 ——
  非 Qt 那条路（`mmdm.exe -b --python`）不持有会话，它说的是**另一句**（`ctx == nullptr`），这一句也判：
  判它与"缺会话"那句**不是同一句**（两条不同的判词不许被当成一句）。预算 **3 → 4**（两次脚本入口跑），
  理由已写进 `tests/run_all_collect.py` 那一行。
- `tests/test_61_outliner_and_properties.py`（**38/40**）：`declared_pose_component_values` 改读 `payload["operators"]`
  （那一行的读数 **6/6 全绿**，含两条反证臂）。另两条红是**既有红**（主分支干净基线同样红）：
  `test_the_action_ledger_moved_exactly_the_one_cell`（动作表 20 != 19）与
  `test_the_menu_item_writes_the_visible_pose_at_frame_zero`（`edit_operator '-' != 'motion_set_key'`）—— 不在本票范围，判据未动。
- `tests/test_15_packaged_acceptance_extended.py`（**2 绿 / 0 红 / 35 skip**）：索引读者改成按 SKILL 指针读**算子**那一节
  （`operators_from_the_skill`：43 行读回来，参数名逐行对；前门另判"指针不许指向被删的那一节"）；驱动一条动作改成经 `py` 送那一段
  （参数名从索引读，不手抄）；截图那一条改成 `op … --path` 与 `py` 两条动词写出**逐字节相同**的两张 PNG；
  `help` 那一条改成 kind=operator 且**不许**有 session；指针挪一行的反证臂改指向算子那一节。
  35 条 skip 的原因写得很清楚：`the portable build products are not there … fetch back with: mise run portable-build` ——
  本票纪律里不许我跑 `portable-build`，那 35 条交给全量档那一趟。
- 产品侧两处硬伤（**t08c 修**）：`mcp/mmdm-mcp.py` 的 `api_table()` 被删动词那一次编辑吃掉了 def 行与 `found = {}`，
  于是 `cmd_request` 尾巴上落了一个孤儿循环、那个函数**根本不存在**（`op` / `request` 一调就 NameError；`--help` / `list` 照样绿，
  只看用法文本的判据发现不了）；同一个文件的 `COMMANDS` 丢了 `kill` 那一条 ⇒ `kill` 报 rc=3。两处已按原样恢复
  （`api_table` 的 docstring 改成只说 operators 那一张，`kill` 回表），并收掉两个只有被删动词用过的死函数
  （`declared_params` / `python_literal`）与那段被叠成两遍的注释块、修好 `api_entries` 被挤走位置的 docstring。
  读数：动词表 `help, kill, list, op, py, request, status`；`op version` / `request` / `kill` 都走到"端口文件那条路"（不再 NameError）；`list` 绿。
- `src/cli/embedded_python.cpp`（删掉 `attach_session_namespace` 的死声明）、`src/cli/api_json.h`（形状注释里 `session` 那一块与那句 key 顺序的话改成今天那六个顶层键）。

### 交给票 09（判据未改，文档散文那一行）

`test_108` 与 `test_118` 各余两条红，都是同一句话：
「the same edit writes the same bytes in both previews, so the real-time preview never reaches the product delivery reads」。
`tools/control_port_prose.md:136` 与 `tools/skill_prose.md:57` 有它，而 `tools/api_doc_prose.md` 渲染出来的文档里没有
（它原来住在被删掉的那一节里）。四条红分别是
`test_108…TheThreeTextsSayWhatAnOrdinaryAnswerCarriesTest.test_every_claim_is_said_in_every_one_of_the_three_texts` + 它的反证臂
`test_taking_the_sentence_out_turns_that_criterion_red_and_names_the_claim`（控制臂先红），以及
`test_118…TheThreeTextsSayWhichCopyTest` 的同名两条。往还能渲染的那一节补回这一句即绿。

### 两处反证：各拿掉一次（`SessionAccess::the_script_named`）

两次都只改一处、跑同一份模块：**147 passed / 7 failed**，7 条全在 `TheWindowFollowsThePortTest`。最尖的一条读数：

    test_only_a_request_that_named_the_appearance_moved_the_widgets
    edit: a request string with 1 naming request(s) moved the handover count by 0 (expected 1):
    the window did not follow the session although someone asked for the appearance

同族另六条：`test_the_handover_count_is_the_number_of_requests_that_named_the_appearance`
（`1 != 5 : the widgets were handed over 0 time(s) while 4 request(s) named the appearance`）、
`test_the_window_shows_the_session_as_it_is_now`、`test_a_read_only_request_does_not_move_them_back`、
`test_the_session_really_stands_on_the_edited_frame`、`test_the_timeline_panel_reports_the_sessions_own_numbers`、
`test_a_widget_that_still_holds_the_bytes_from_before_the_edit_is_red`。

- 第一处：`src/cli/embedded_python.cpp:359`（`SessionAccess::the_script_named` 那一半）；
- 第二处：`src/gui/session_executor.cpp:1143`（`WindowSessionAccess::the_script_named`）。

两处都**已回退**（`git status` 里 `src/` 干净），读数取自各跑一次的那两份模块。

## Comments（实现者记账，票 08 第三轮：判据重述，t08d 那一半）

工作树 `t08d`（分支 `sclr/08d`）。这一轮只做一件事：把**判据里还在用旧面的调用点**按新形状重述，判的
还是同一件事，一条都没删弱。下面每行是"模块 → 改了什么 → 读数"。

**四种硬形状各自怎么落**

1. 拼名字那条（`"mmdm.session.%s(…)" % NAME`）⇒ `"mmdm.invoke_operator('%s', <那条的参数名>=…)
['data']" % NAME`；`digest` 那条按声明补四格 `scope / frame / start_frame / preview`。
   * `tests/test_121_the_digest_operator.py`（5 处：`digest_scope_code`、两个上下文钉子、控制台那段 op、
     头注释）—— 主张那一半"三面同值"重述成"**脚本面与控制台面**同值"（第三面=端口的 `run_operator`）
     仍由同模块的 `test_the_operator_entry_computes_the_same_value` 判。
   * `tests/test_105_evidence_leaves_the_ordinary_answer.py`（4 处：evidence 两条、digest 一条、括号那一条）。
   * `tests/test_107_nothing_replays_unless_someone_names_it.py`（3 处：`named_cells` 拼名字那条 + 两个括号）。
   * `tests/test_129_one_name_two_paths.py`（驱动脚本里那几条的拼写；对照臂那条见下）。
2. `mmdm.session.log()[-1]`（最后一行是谁）⇒ 那一跑**新增的会话账切片**里的最后一行（控制端口 run_script
   答案里的 `log`：跑前跑后各读一次会话账、取那一段）；命令行脚本入口那条臂改读那条算子自己的
   `['log'][-1]`。
   * `tests/test_115_switching_and_resetting.py`（2 处）：`run_port_script` 不再往脚本尾巴上追加
     `print(LOG + …)`（那一跑自己那几行由答案交回来，`extra_prints` 那个参数随之收起），`log_line` 读
     答案的 `log[-1]`；脚本入口那条臂用新助手 `printed_log_line` 读脚本印出来的那一行；
     `RESET_AT_THE_CURSOR_LINES` 里那一行改成 `reset = mmdm.invoke_operator('reset_physics')` +
     `print('LOG ' + reset['log'][-1])`。
3. `measured("select_bone", mmdm.session.select_bone, @BONE@)`（方法当值传）⇒
   `lambda value: mmdm.invoke_operator('select_bone', index=value)['data']`（量的仍是那一条命令）。
   * `tests/test_106_the_appearance_leaves_the_ordinary_answer.py`（3 处：`NAMED_COMMAND` 拼名字 + 进程内
     计时那两条）。个位数毫秒那条闸没有动（算子面多一层分派，读数仍是微秒级）。
4. `session = mmdm.session` 别名 ⇒ 脚本头上 `def session_call(name, **params): return
   mmdm.invoke_operator(name, **params)["data"]`，`session.X(…)` 换成 `session_call("X", …)`。
   * `tests/test_116_edits_read_the_pose_before_physics.py`（属性面板那条臂的脚本）。
   * `tests/test_103_world_start_points.py`（那条编辑脚本；`dump_bones` 的位置参数落 `output`）。
   * `tests/test_111_one_world_machinery_two_policies.py`（同一串会话命令那 6 行）。

**主张那一半（逐条重锚，没有一条被删）**

* `tests/test_127_the_answer_says_it_refused.py`：那一支"**与旧面逐字同码**"是**对照臂** —— 重述成
  "同一条命令的**两个已发布面**同码同句"：脚本面（`mmdm.invoke_operator`）与端口面（`run_operator`，
  同一个 context）各跑一次同一件拒绝，比 `exit_code`（都是 2）与那一句具名理由（脚本面那一句 =
  端口那一句加上那一行的 `[FAIL]` 标记）。旧面那一支的"连异常类名都相同"这半句**没有第二处**可对
  （端口那一格不是 Python 面）—— 异常类仍按机读出口声明的那几个判，这一条在下面点明，不是删弱。
  同一模块里 `mmdm.session.log()` 那一支（整本账）改成两格读数：① 状态文档里 `account_lines` 那一格
  计数一格不差；② **那一跑自己**在账上一行都没添（那一串拒绝那一次执行的答案里那段会话账切片是空的）
  —— 第 ② 格比前后两个计数更强，它是"这一次"。
* `tests/test_129_one_name_two_paths.py`：旧面当**对照臂**的那四处（`OLDFACE` / `OLDFACE_EDITED` /
  `OLDFACE_SWITCH` / `OLDFACE_PIN`）落到**同一台端口上的同一条会话**：脚本面（`run_script`）与端口面
  （`run_operator`）各写一次、各拒绝一次 ⇒ 原来的三条判据一条不少地重述成"**同一个名字在两个已发布的
  前端上**：同样的字节（改一格前后各比一次）、同一句拒绝（除各面自己的名字标签）、同样的码"；
  旧面那两条"同一个拒绝"的读数写同一个输出路径这件事照旧（拒绝本来一个字节都不写）。机读出口那一支
  `test_the_session_half_reports_the_same_table` 的**主体没了**（两块渲染同一张表不再存在）⇒ 重锚成
  "出口顶层键集合里**没有** `session` 这个键，而且这一行在 `operators` 里**恰好出现一次**"（"一个名字
  一张表"的负向那一半）。"命名空间不存在"与"声明表每一行都在注册表里"两件事另有主：`tests/test_131` /
  `tests/test_124`。
* `tests/test_122_operator_answer_carries_data.py`：`session_rows` 是
  `from test_124_session_actions_are_operators import parse_rows` 的别名（它**就是**那张声明表的解析器，
  不是本模块的探针读数助手）⇒ 更名 `declaration_rows`，"这一行有算子面"从"那一格有名字"读成
  "`row["name"]` 且 `row["face_note"]` 为空"（新表里一个动作只有一个叫法，"没有算子面"写在 face_note）。
  这条读法的键名与 t08c（`test_124` / `test_126` 的表解析器）约定死：**每一行仍带 `name` 与 `face_note`**，
  否则 `test_122` 会红。
* `tests/test_123_session_state_shape.cpp`：唯一一处旧名字在注释里（`WindowSessionBinding::state_json()`）
  ⇒ 改成产品今天那条路：`gui/session_executor.cpp` 的 `session_state_json()`（每一条会话动作的答案与控制
  端口那一格问的都是它）。
* `tests/test_32_invoke_identity.cpp`：上一轮已跟到新表（`operators/session_decls.h`、`SessionDecl`、"没有
  算子面 = `face_note` 非空"）；本轮复查没有旧名字，未改。
* `tests/test_28_gui_screenshot.py`：调用点已由机械迁移落到 `invoke_operator('screenshot', path=…)['data']`；
  唯一剩下的一句旧面拼写是 `[ARMS] session.screenshot …` 那行 label ⇒ 改成 the screenshot session command。
  `session_shot_op / session_rows / session_responses` 是本模块自己的**探针读数助手**（在探针输出里按 `console:`
  与 `screenshot` 挑那几行），不是声明表解析器 ⇒ 按纪律不动。
* `tests/test_66_viewport_navigation.py`：旧面那一处已由机械迁移落到 `console:…mmdm.invoke_operator("set_preview",
  name="export")["data"]`（那一行的注释也跟着说清它现在是算子面的 op）。另外撞到一条**既有红**（不在票 08 的
  范围里、`main` 上同样是红的）：`ContractTest.test_the_action_list_grew_by_exactly_one` 期望 19 条动作而产品
  今天 20 条 —— 票 06 加了 `mmdm_action_view_physics`（command=`toggle_physics`）那一行。我按产品把那个数改成
  20 并把那一行的来历写进注释（判据仍然是"恰好这个数"，没有放宽）。

**命令与读数**

* `mise run test --pattern "test_121…|test_105…|test_106…|test_107…" --no-build` ⇒ passed 41, failed 0。
* `mise run test --pattern "test_129…|test_115…|test_127…" --no-build` ⇒ passed 67, errored 1（那时 `test_129`
  少一个常量 `REFUSAL`；补上后单跑 ⇒ passed 26 / 0）。
* `mise run test --pattern "test_116…|test_103…|test_111…|test_28…|test_66…" --no-build` ⇒ passed 117, failed 1
  （就是上面那条 19 → 20 的既有红）。
* `mise run test --pattern "test_123_session_state_shape.py|test_32_invoke_identity.py" --no-build` ⇒ passed 14 / 0。
* 收口那一次（**带构建**，我这几份 + `test_122` / `test_124` 一起）⇒ 269 个用例里 4 个 error，全部来自
  `test_124` 的表解析器还指着已删掉的 `src/operators/session_family.cpp`（`test_122` 有 2 条、`test_124` 的
  `setUpClass` 一条）—— 那是另一半（t08c）手上的事，接口键名已经与它对死；我这 15 份全绿。
* 没有跑全量档 / `bench` / `portable-build`（按纪律由 tech lead 在两边合起来之后统一跑）。

**两条要报给 tech lead 的**

* 这一轮开头 `edit` 工具对本工作树里**已存在**的文件一直报 `ReplaceFileW EIO (Win32 1175)`（新建的文件与
  `.scratch` 下那份票面却能编辑；删掉重建、改名覆盖都不管用）。我因此改用"在进程里算出新全文 + `write`
  整份替换"（每次逐条断言 old 片段恰好出现一次，并逐文件 `git diff` 复核）。这是执行环境的坑，不是判据
  形状的问题，记在这里免得下一个人以为是什么约定。
* `src/cli/embedded_python.cpp:48` 还留着一句 `void attach_session_namespace(PyObject* module);`（全仓无定义、
  无调用）—— 那是旧面的名字，按勾选项 2 该收掉；已在会话里报给 tech lead（派给正在动那个文件的 t08c）。

## Comments（实现者记账，票 08 第四轮：把合成后的快档做绿，t08e）

工作树 `t08e`（分支 `sclr/08e`，切自 `sclr/08`）。合成之后的快档读数是
`passed 2524, failed 6, errored 26`：其中 **4 条红是故意留给票 09** 的那句散文（test_108 / test_118 各两条，
判据一字不动、这一轮一个字节都没碰）；剩下的 **26 条 error + 2 条 fail 全是"调用点那一半还没重述"**——
旧面那一族的名字还留在判据自己的驱动文本 / 行键 / 读法里，于是那些模块在 `setUpClass` 里就炸，
或者驱动文本跑不起来。这一轮只做这 28 条：没有一条判据被改弱、删掉或放宽。

下面每一条 = 「改前判什么 / 改后判什么 / 读数」。单模块读数是
`mise run test --pattern "<模块>.py" --no-build`（构建新鲜）；五份一起跑那一次 = 76 个用例 0 红。

1. `tests/test_110_first_press_shows_the_session.py`（**8 条 error → 8 绿**）
   * **改前**：`PRESS_SCRIPT` 拼的驱动文本是旧面的 `mmdm.session.screenshot(<path>)`（机械迁移漏下的那一处）；
     脚本入口当场 `AttributeError` ⇒ 八条判据全都读不到 `SHOT` 那一行
     （`the script printed no SHOT line: … "ok": false, … "exit_code": 1`）。
   * **改后**：`mmdm.invoke_operator('screenshot', path=…)['data']`。判的还是同一件事：**每一次按下写出来的
     字节**（答案里那几格 sha256 / 字节数 / 宽高 vs 盘上那份 PNG 自己算一遍）与**来路是真窗口**。
     这一次重述在读数上是**恒等**的：旧面那条调用返回的就是答案里那份数据
     （`py_session_command` 交的是 `session_state_object(name, result.state_json)`），换成算子面取的是同一份文档。
   * **读数**：8/8 绿（窗口冷启 1 ≤ 预算 1）。

2. `tests/test_114_the_world_keeps_running.py`（**1 条 fail → 绿**）
   * **改前**：`TheFramePushCarriesItsPhysicsTest` 那条"这六条 op 真的按这个顺序跑过"读 `[STEP]` 那一行时
     op 那一格用的是 `(?P<op>\S+)`。机械迁移把那条 op 从 `console:import mmdm`（第一个词恰好就是判据记下的
     那个缩写）换成 `console:mmdm.invoke_operator('set_preview', name='real-time')['data']`——**这串带空格**，
     `\S+` 只读到第一个空格 ⇒ 判据手里成了 `console:mmdm.invoke_operator('set_preview',`，
     与它自己那份 `printed_ops` 对不上（`"…" not found in {…}`）。
   * **判的是什么**：那条判据判的是**顺序**（这六条 op 按这个顺序各跑过、而且跑在同一台窗口上），
     不是"op 文本不许带空格"；产品那一侧印的本来是 `op.text` **原样**，`\S+` 是读法上的一个缩水。
   * **改后**：op 那一格读到 ` ok=` 之前为止（`(?P<op>.*?) ok=[01] status=\S+`），`printed_ops` 逐条
     照抄交进去的那一串（含空格）。**比从前更强**：从前只比"第一个词"，现在比交付的整串 op 文本落在它自己的序号上。
   * **同一类的全仓扫描**：`tests/` 里按空白切 op 那一格的只有本模块（`test_91` 用的是 `(?P<rest>.*?) ok=`，
     其余模块按前缀 / 子串挑行）⇒ 没有第二处要收。
   * **读数**：27/27 绿（窗口冷启 2 = 预算 2）。

3. `tests/test_117_the_real_time_criteria_and_their_anchors.py`（**4 条 error → 绿**）
   * **改前**：`ARM_SCRIPT` 那一条臂的头上是 `session = mmdm.session` + `session.<名字>(…)`——与第 1 条同一种病
     （机械迁移漏下的调用点）。那条臂进程跑不起来 ⇒ `setUpClass` 里那句断言把这一类全记成 error
     （`the arm opened-real-time did not run:` 后面跟的是 app-session 的开启读数）。
   * **改后**：脚本头上是一个 `named(name, **params) -> mmdm.invoke_operator(name, **params)['data']`，
     每一条会话动作按**算子面**点名字与**参数名**（`select_bone(index=)` / `set_frame(frame=)` /
     `edit_pose(component=, value=)` / `digest(scope=, frame=, start_frame=, preview=)`）。
     切预览那一次留着**答案本身**（不取 `['data']`），因为那一行印的 `ok` 那一格问的是"这条请求跑起来了没有"——
     从前它是旧面那份数据里**没有**的一格（恒为 null），现在是答案上的一格（真的读数）。
     判的还是同一件事：两条臂在同一串命令之后、**导出态**点名到的证据与外观**逐位相同**，而两条臂自己
     那一份世界**不同**（控制组）。
   * **读数**：15/15 绿（窗口冷启 3 = 预算 3；两条臂都真的跑完了）。

4. `tests/test_125_the_readings_are_their_own_operators.py`（**14 条 error → 绿**）
   * **改前**：① 它自己那几处读表用的是**旧形状的行键**（`row["command"]` / `row["note"]`，那是
     `SessionRowDecl` 那一版的格子）⇒ 两条类都在 `setUpClass` 里就 `KeyError: 'command'`；
     ② 那个"两条面同值"的对照臂是旧面 `mmdm.session.*`。
   * **改后**：① 行键跟到今天的 `SessionDecl`：名字读 `row["name"]`，"有没有算子面"读 `row["face_note"]`
     （空 = 有，此时 `row["face"]` 就是那个名字）——这一族读法与 `test_122` / `test_124` 那个解析器的
     接口键名**对死**（`test_122` 用的是同一族读法，这一轮没有让它红）；② 对照臂落到**另一端那条已发布面**
     （脚本入口的 `mmdm.invoke_operator(…)['data']`，窗口那条 `console:` op 与它共用同一个执行器），
     参数名与值**从声明表推导**（`params_of`，摘要那一条的四格照声明补齐），不手抄名录。
     判的还是同一件事：四条读数各有一条读数行、各有一个算子面；格子的归属由两处声明互相判（多一格少一格都红）；
     同一条读数在**两条面**上答出来的那几格**逐位相同**。测试名与印出来的那几行改成说"script face"
     ——"旧面"这个名字在判据里已经无从指认了。
   * **读数**：14/14 绿（窗口冷启 1 = 预算 1）。

5. `tests/test_131_the_old_face_is_deleted.py`（**1 条 fail → 绿**，本票自己的模块）
   * **改前**：正控那条钉的是那份会话状态文档有 **25** 格（写它时在旧基座上数出来的：信封 3 格 + 会话自己 22 格）。
   * **改后**：**26**。多出来那一格既不是本票带来的，也不是判据放宽：`git log -S 'SessionCell::Dirty'` 说是
     **退出前询问保存**那一支（`48d9ec39 qsp: 票 01`，票面写的就是"会话那一格保存点"）落进来的
     **会话保存点** `dirty`，它落在"会话自己那几格"里（信封 3 + 会话 23 = 26）。
     判法一字未动：**恰好**是今天那份文档的格数（脚本入口与控制台两条正控读的还是同一个数）。
   * **一处与票面不同的记账**：tech lead 记的"多出来的那条来自票 06"我这里读到的不是这样——票 06 长大的是
     **动作那一行**（`test_66` 的 19 → 20，`mmdm_action_view_physics`），不是这份状态文档。
     `src/operators/session_state.cpp` 的表与旧基座（`8c5f2d6`）逐行比，**只多** `dirty` 那一行。
   * **读数**：12/12 绿（窗口冷启 3 = 预算 3）。

### 这一轮改了哪些文件

* `tests/test_110_first_press_shows_the_session.py`、`tests/test_114_the_world_keeps_running.py`、
  `tests/test_117_the_real_time_criteria_and_their_anchors.py`、
  `tests/test_125_the_readings_are_their_own_operators.py`、`tests/test_131_the_old_face_is_deleted.py`。
* `src/` **一个字节都没动**：这 28 条全是判据自己的驱动文本 / 行键 / 读法，外加一个跟着产品走的数。
* 四条故意留红的（test_108 / test_118 各两条，同一句散文）没碰；`Status:` 没动；
  `mmdm.api` / `mmdm.control` 的版本字符串没动。
* 做法：`edit` 工具在这个工作树里**能用**（上一轮记的那个 `ReplaceFileW EIO (Win32 1175)` 没在这里复现）；
  这一轮仍按票面那条纪律做——进程内算出新全文 + 整份写回 + `git diff` 逐文件复核。

### 整跑读数

* **单模块**（五份一起）：`mise run test --pattern "test_110_*.py|test_114_*.py|test_117_*.py|test_125_*.py|test_131_*.py" --no-build`
  ⇒ `[RESULT] passed 76, failed 0, errored 0, skipped 0, unknown 0`（`[RUN] cases=76 pass=76 fail=0 error=0`）。
  五个模块的窗口冷启与预算一格不差：110 → 1/1、114 → 2/2、117 → 3/3、125 → 1/1、131 → 3/3。
* **整档**：`mise run test --tier fast --no-build`（`[INFO] tier=fast jobs=8 pattern=test_*.py elapsed=213.1s`）⇒

      [RESULT] passed 2552, failed 4, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 399 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)

  （结果文件那一行：`[RUN] tier=fast jobs=8 elapsed=216.5s cases=2556 pass=2552 fail=4 error=0 skip=0 unknown=0`。）
* 那 4 条红**就是**留给票 09 的那四条（同一句散文：主张那条 + 它的控制臂各两条）：
  `test_108_the_packaged_texts_say_what_an_ordinary_answer_carries.TheThreeTextsSayWhatAnOrdinaryAnswerCarriesTest.test_every_claim_is_said_in_every_one_of_the_three_texts`、
  `…test_taking_the_sentence_out_turns_that_criterion_red_and_names_the_claim`、
  `test_118_the_packaged_texts_say_which_copy.TheThreeTextsSayWhichCopyTest` 的同名两条。
  ⇒ **除这四条之外 0 红**（`errored 0`、`skipped 0`、`unknown 0`）。
* 没跑全量档 / 自检档 / `bench` / `portable-build`（按纪律：全量档那几条既有红与 test_108/118 一样，
  不在本票这一轮的范围里）。


## Comments（实现者记账，票 08 第五轮：t08f —— 调用者那一半与那个共享预置阶段）

工作树 `t08f`（分支 `sclr/08f`，切自 `sclr/08`）。这一轮做两件事：① 按"票 08 删掉的那些名字"在全仓找**调用者**，
逐个处置（产物没了的地方判**消极**主张，原来有反证臂的留住）；② 让 `mise run portable-build` 与全量档那个共享
预置阶段重新跑得通。**`src/` 一个字节没动**（改动全在 `tools/` / `tests/` / `benchmarks/` 与本票面）。

### 一、硬拦路的那一处（预置阶段崩在 check_api_doc）

`tools/check_portable.py` 的 `check_api_doc` 尾巴上那条 `[OK]` 读数还在问被删掉的那一块：
`len(common.api_doc.session_commands(payload))` ⇒ `AttributeError`，整跑在 `[STAGE]` 那一步短路，一个模块都没跑。

* **改前判什么**：那句 `[OK]` 报三个读数（可见算子数 / 参数数 / **会话命令条数**）；"出口那一块 == 文档那一节"
  这件事由 `api_doc.api_doc_problems` 里的 `session_section_problems` 判（名字与参数双向）。
* **改后判什么**：同一件事 —— 逐字节 + 集合双向 —— 只是那块产物已经没有了，所以它那一半改成**消极**判词：
  出口顶层**没有**那把 `session` 键、整份文本里**没有** `"session":` 那一行、那份文档里**没有**
  `## Session commands` 那一组。判词落在 `tools/api_doc.py` 新加的 `_deleted_group_problems`（`api_doc_problems`
  的第四条），`[OK]` 那一行改读 `api_doc.DELETED_EXIT_KEY`。为什么必须住在 `api_doc_problems` 里而不是只放
  打包器里：那把键**不参与渲染** ⇒ "出口又带上它、而渲染出来的字节一字节不差"这件事，逐字节比对看不见。
* **读数**（`build/mmdm.exe`）：
  * 真出口的顶层键 = `['control_port', 'exit_codes', 'operators', 'python_module', 'schema', 'version']`（6 个，无 `session`）；
    `api_doc_problems(payload, api_doc_text(payload)) == []`；那份文档里没有那一组（711 行；票 08 那轮记的是 701 行，多出来的
    是那之后别的票让算子那一节长的）。
  * **反证①**：把 `session` 键塞回出口、文档一个字节不动 ⇒
    `["session-block: the exit reports a top-level 'session' block, and this document has no section for it"]`。
  * **反证②**：把 `## Session commands` 那一组塞回**它原来那个位置**（`## Operators` 之前）⇒
    `["session-section: the document carries the '## Session commands' group"]`。
* **包那一头**（`mise run pack` 之后的 `build/dist/stage/…`，三条判据逐条读出来）：
  ```
  [OK] docs/PYTHON-API.md == that exit (byte for byte + both-way set check: 43 visible operators, 189 parameters, and not the deleted 'session' block)
  [OK] docs/SKILL.md == that exit (byte for byte + the pointers both ways: 47 lines, one per section of docs/PYTHON-API.md, every range starting on that section's own heading)
  [OK] docs/CONTROL-PORT.md == that exit (byte for byte + both-way set check: 6 requests, 2 of them control-class, 8 field tables, protocol mmdm.control/4)
  ```
* **新判词的**两条反证臂（这条主张不空转）：
  * `tests/test_84_api_json_exit.py`：既有的"把那一块塞回出口"那条臂上，把**同一份**出口再喂给
    `api_doc.api_doc_problems` ⇒ 必须点名 `session-block`（判据一字没改弱，只多判这一样）。
  * `tests/test_84b_packaged_api_doc.py` 新增 `test_proof_f_the_deleted_section_coming_back_turns_the_judgement_red`：
    在包的一份副本里把那一组塞回那份文档（同步清单）⇒ `check_api_doc` 必须红并点名 `## Session commands`；
    复原之后必须绿（`assert_red_then_green` 那条既有形状）。

### 二、逐个调用者（改了哪一处 / 判的是什么）

1. `tools/check_portable.py`：上面那一条 + docstring 补一句那条消极判词住哪儿。**一条判据都没删**。
2. `tools/api_doc.py`：
   * `_fold_line` 与 `_param_detail` 是票 08 删掉那一族读者之后**没人调用**的尾巴
     （`_param_detail` 的 docstring 写的就是"出口里一条会话命令的参数"）：删掉。判什么：不判什么 ——
     全仓零调用点，改前改后 `api_doc_problems` 的输出一字不差（下面第 3 段那 6 个模块的绿读数就是这条恒等式的读数）。
   * `API_DOC_GROUP_PREFIX` 那段注释与 `api_doc_problems` 的 docstring：按今天那两组重述（不再说"命令那一节"）。
   * 新增 `DELETED_EXIT_KEY` / `DELETED_DOC_GROUP` / `_deleted_group_problems`（见上）。
3. `tools/skill_doc.py`：模块 docstring、`doc_sections` / `doc_section_groups` / `section_summary` /
   `_pointer_problems` 的 docstring 与两处行内注释按新形状重述（"按组分辨"的理由从"`### dump_bones` 两处都有"
   改成"一节的身份是（组，标题，区间）"）；**固定那五节 → 四节**（票 08 删掉了一节，这个数跟着产品走）；
   `_table_problems` 那句英文判词里 "what each operator and each session command takes" 改成
   "what each operator takes"。判据形状一个字没动，读数：三条 SKILL 判据全绿（见上）。
4. `benchmarks/session_command_cost.py` —— **票 08 的机械迁移在这里留了两处硬伤，两处都是"一跑就崩"**：
   * `SEGMENT_COMMAND` / `MAGNITUDE_COMMAND` 与 `BENCH_ITEMS` 里那两条声明：迁移把
     `mmdm.session.appearance()` 换成 `mmdm.invoke_operator("appearance")["data"]` 时**没转义**嵌在 JSON
     字符串里的双引号 ⇒ 那两行**根本不是合法 JSON**（`json.loads` 当场 `JSONDecodeError`，控制端口收请求时也
     解析不了）。**改前**：那两条待测项一跑就炸；**改后**：脚本那一格用单引号
     （`mmdm.invoke_operator('appearance')['data']`，与 `benchmarks/nothing_replays_unless_named_in_real_time.py`
     同一形状）。读数：四条请求常量 `json.loads` 全过，`declaration == constant` 四条全 True。
   * 那条漂移闸（"声明里那一行 == 判据真跑的那条命令"）还按旧面拼 `"import mmdm\nmmdm.session.%s()"` ⇒
     它 `json.loads` 之后与声明**对不上**。**改前**：这条待测项一跑就 `AssertionError`（它判的是"漂了没有"，
     而它自己就在漂）；**改后**：按今天那条面拼 `mmdm.invoke_operator('%s')['data']`，判的还是同一件事。
     读数：`drift gate holds: True`。
5. `benchmarks/read_only_session_commands.py`：同一处 JSON 转义硬伤（两条只读命令 + 它们那两条声明）。
6. `tests/test_123_session_state_shape.py`：注释里点的那个读者名（`read_declared_session_commands`）今天
   不存在了 ⇒ 改指真正读那张表的模块（`tests/test_124` 读 `src/operators/session_decls.cpp`）。
7. `tests/test_125_the_readings_are_their_own_operators.py`：`from test_124 import parse_rows as session_rows`
   那个别名就是被删掉的那张表的名字（t08d 已把 `test_122` 的同名别名改成 `declaration_rows`）⇒ 同名改过来。
   判据一个字没动。
8. 那个验收注入（`$MMDM_SESSION_STATE_JSON` / 它那个 C++ 常量）票 08 连它一起删了，而清环境那两张名单与一句
   注记里还留着它的名字 ⇒ 收掉：`tests/test_131_the_old_face_is_deleted.py`（两处）、
   `tools/per_command_baseline.py`（`INJECTIONS`）、`tests/test_91_console_and_executor.py`（那句重锚注记）。
   判什么：不判什么（那几行是"清掉可能从本机继承的注入"，产品今天不读那个变量；同一张名单里
   `MMDM_OPERATOR_ANSWER_REFUSAL` 是活的，不许动）。读数：test_131 12/12、test_91 56/56（见下）。
9. `tests/run_all_collect.py`：
   * `test_91_console_and_executor` 的窗口冷启预算：票面那条"旧面消失之后按删完之后的实际启动数改"还没做 ——
     实际 **31**、表里 34，而这张表**别的每一条都是实际数**（`[MODULE]` 行逐条可查）。**改前**：那张表说这个
     模块最多起 34 次窗（多出来的 3 次余量是静的，多起一次它也不会红）；**改后**：说它起 31 次、多一次就作废。
     判的是同一件（worker 在 `Popen` 那条缝上数出来的数），只是把已经不需要的余量收掉；理由里那句分解
     （34 = 29 + 3 + 2，含两条注入跑）按今天重述。读数：`[MODULE] …case=56 window_cold_starts=31 window_cold_start_budget=31`。
   * 同表 `test_121` 那条理由里 `run_session_command` 这个已删的名字改成"同一次算子执行"（那个数与判据都没动）。
10. `tests/test_15_packaged_acceptance_extended.py`：**全量档跑出来的既有红之一 —— 这一条是票 08 的重锚留下的**：
   * **改前判什么**：那一族按 SKILL 的指针把会话上那几条动作驱动那个真窗口，判的是**会话状态**与**字节的
     sha256**；而那句驱动代码是**从命令行那一格**递进 shim 的（`py <代码>`）。
   * **为什么红**：那一段代码里带着一个 Windows 路径，而它的 Python 源码写法里 `%r` 转义出来的**成对反斜杠**
     过不了 msys 那一层 —— bash 把参数交给一个原生 exe 时会把成对的反斜杠并成一个（实测：送进去
     `path='C:\\\\…'`、收到 `path='C:\\…'`），于是窗口那边收到的是**源码级坏掉**的一段
     （`SyntaxError: truncated \UXXXXXXXX escape`）：请求照发、答案是 `exit_code 1`，四条判据全红
     （`[FAIL] … ['py', "import mmdm\nmmdm.invoke_operator('open_model', path='C:\\Users\\…'`）。
     从前那条 `session` 动词把路径当**单独一个参数**递，所以没撞上这件事；票 08 换成"一段代码"之后撞上了。
   * **改后判什么**：同一件事、同一段代码，只换那一格通道：`py --` 从 **stdin** 递（shim 自己的用法文本
     里就有这条路，同一个类里"按两条动词写同一张 PNG"那一条**本来**就走 stdin）—— 两条路发出去的是**同一条请求**
     （`run_script` 的 `script` 那一格），命令行那一格不经过 msys 那条转换。
   * **读数**：`mise run test --tier full --pattern 'test_15_packaged_acceptance_extended.py' --no-build` ⇒
     `passed 37, failed 0, errored 0, skipped 0, unknown 0`（同一模块在改前那一趟全量档里是 33 绿 / 4 红，
     四条红全在 `TheAgentDrivesThatWindowThroughTheShimTest`）。

**没动的（有意留着）**：

* `tests/test_108` / `tests/test_118` 那四条红（同一句散文，票 09 的；这一轮判据一个字没碰）。
* 三份散文源里那几句还写着 `mmdm.session.*` 的话（`tools/skill_prose.md` 32-33 行、
  `tools/control_port_prose.md` 107-108 行）：那是票 09"按新面重渲染"的事，动了就等于替 09 收红。
* `docs/adr/*`（0041/0033 与 summary）里对那一族的**历史**叙述：ADR 是记录，票 09 收口时统一重写。
* `tests/test_28_gui_screenshot.py` 的 `session_rows(proc)` 与 `tests/test_84_api_json_exit.py` 自己的
  `session_section_problems(text)`：它们是那两个模块**自己的探针 / 判词读法**（不是被删掉的那个实现），
  t08d 已经逐条判过并留了理由；这一轮我没有第二份证据说它们该改名，所以不动，报在这里。

### 三、整跑读数

* `mise run portable-build` ⇒ 跑到底，`[OK] …\build\portable-build\mmdm.exe`。
* `mise run pack`（判据 + zip）⇒ rc=0，`[OK] the zip is built: …\build\dist\MikuMikuDream-0.1.0-win64-portable.zip`
  （71 entries, 29204619 bytes）。全量档那个共享预置阶段（`tests/portable_support.pack_argv()`）走的就是这个脚本，
  它的 `[STAGE]` 那一段在下面那两趟里都是 `rc=0`。
* `mise run test --tier fast --no-build` ⇒
  `[RESULT] passed 2552, failed 4, errored 0, skipped 0, unknown 0 …`，那 4 条正是票 09 的那四条
  （`test_108` 两条 + `test_118` 两条，同一句散文）。
* `mise run test --tier full --no-build`（最终树，收口那一趟）⇒

      [RESULT] passed 2918, failed 9, errored 0, skipped 0, unknown 29 (per-item reasons are in the result file); not run self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases

  预置阶段那一行：`[STAGE] name=package ran=1 rc=0 elapsed=47.2s command=… tools/pack_portable.py …`（**跑到底了**），
  里面三条包内文档判据都是 `[OK]`（其中第一条就是本票那处崩溃修好之后的样子：
  `[OK] docs/PYTHON-API.md == that exit (byte for byte + both-way set check: 43 visible operators, 189 parameters,
  and not the deleted 'session' block)`）。
  9 条红逐条归属：
  * **既有红 5 条**（main 上同样红，判据未动）：`test_61` 两条
    （`test_the_action_ledger_moved_exactly_the_one_cell` 20 != 19、
    `test_the_menu_item_writes_the_visible_pose_at_frame_zero`）、`test_62` 一条
    （`test_the_action_list_is_untouched` 20 != 19）、`test_63` 一条
    （`test_the_action_ledger_only_changed_the_one_ticket_number` 20 != 19）、`test_65` 一条
    （`test_switching_physics_without_a_session_is_refused_by_name`：'no session yet' 不在那句里）——
    前四条是同一件事（票 06 加了 `mmdm_action_view_physics`，动作表 20 条）。
  * **票 09 的 4 条**（有意留着，判据一字没碰）：`test_108` 两条 + `test_118` 两条。
  * **`unknown 29`**：`test_60_file_actions` 整模块作废 —— `[MODULE] module=test_60_file_actions … window_cold_starts=34
    window_cold_start_budget=31`（既有红，main 上也是 34 vs 31）。
  * **本票这一轮收掉的红**：`test_15_packaged_acceptance_extended` 的四条（见上），收完之后 `test_15`
    整模块 37/37 绿（上面那趟全量档里它不在红名单里）。
* 那一趟里另外两条读数：`[MODULE] module=test_91_console_and_executor cases=56 … window_cold_starts=31
  window_cold_start_budget=31`（收紧之后的预算一格不差）、
  `[MODULE] module=test_84b_packaged_api_doc cases=54`（含本轮新加的那条反证臂）。
* 快档那一趟是**同一份树**上跑的（上面那条 `passed 2552, failed 4` 是最终树的读数）。
* 自检档那一趟（这一轮动了**测试机器**：`tests/run_all_collect.py` 那张冷启预算表与一条理由文本）
  ⇒ `[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`。

