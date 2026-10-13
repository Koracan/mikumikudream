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
  ② 判据模块的号已经动过一次（127 归票 10，票 07 的模块改成 `tests/test_128_two_python_exports.py`）—— 你若要新建模块，号从 129 起；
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
