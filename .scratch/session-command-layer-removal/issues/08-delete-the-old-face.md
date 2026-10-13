# 08: 删掉旧面（收）

**What to build:** 那一族名字（连同它的声明表、参数收集、分派、命名空间生成）与那个层在代码里留下的名字全部消失；mcp 的 `session` 动词消失。四类前端的行为与上一票之后**逐字节相同**——这一票只删掉另一套名字，不改变任何结论。

**Blocked by:** 04, 05, 06, 07, 10, 11.

**Status:** ready-for-agent

- [ ] 那一族名字在四类前端上都不再存在，且报的是"没有这个名字"，不是含糊的失败。
- [ ] 代码里不再有那个层的词（含面向用户的 `session.` 前缀判词）；帮助与机读出口里也不再出现。
- [ ] mcp 只剩算子与脚本那两条动词，SKILL 与帮助里不再有第三族措辞。
- [ ] 四类前端的行为与删之前逐字节相同。

## Comments

- tech lead 记（本票开工前）：`dump_bones` 那一行的算子面**不是空的了** —— 票 11 让它成为既有算子 `dump_bones` 的交互入口。所以本票迁移旧面那些调用点时，落点是**同一个名字的那条面**，不是新名字：清单（6 个文件 14 处）与"哪些判据靠它就是骨级证据"写在票 11 里。`mmdm.session.dump_bones(path)` 这个关键字面（`path`）随旧面一起消失，收口后是那张并集参数表上的 `output`；`--model` 在交互那条路上是钉子（省略 = 会话此刻那个模型）。
- 票 10（"这一跑是拒绝"那一格）也在本票之前：会话动作里需要读会话才知道做不做得了的那些拒绝，在算子面上今天是 rc=1，旧面删掉之后就只剩那一族面了 —— 那几处必须在旧面消失之前变成真拒绝。
- tech lead 记（票 10 与票 07 落地后补）：① 迁移清单在票 11 那 6 个文件 14 处之外**还要加上** `tests/test_127_the_answer_says_it_refused.py`
  （票 10 的判据里有 4 处旧面调用，它拿旧面当"同一件拒绝、同码同句"的对照臂），落点是收口后那条面：参数名是 `output`、`--model` 在交互路上是钉子；
  ② 判据模块的号已经动过几次（127 归票 10、128 归票 07、129 归票 11、130 归 `quit-with-save-prompt/01`）—— 你若要新建模块，号从 **131** 起（tech lead 更正：先前这里写“129”是错的）；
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
