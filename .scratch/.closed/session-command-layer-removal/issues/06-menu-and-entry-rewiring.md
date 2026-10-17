# 06: 菜单与入口改接线

**What to build:** 菜单是界面层的一张表，行分三类：指向算子、指向一条内置脚本入口、窗口自己的事。**能指向算子就指向算子**。"导入"拆成 PMX 与 VMD 两项、取消按扩展名分流。点任意一项都真的落到会话上。

**Blocked by:** 03, 04, 05.

**Status:** landed（落地：main `d31ba47`，两笔 —— `cbc15fd` 票 06 本体（已 rebase 到 `f5a427b`）+ `d31ba47` 收账；tech lead 复核（独立于它的自测）：① 自跑快档 **2496 passed / 0 failed / 0 errored / 0 skipped**（`--no-build`，在票的 worktree 里）；② 我**自己**从产品自己的输出读了一遍那张菜单表（`window_probe --op open-model:… --op open-motion:… --op frame:7` 打出的 `[MENU]` 行）：**20 行 = 算子 12 / 脚本 1 / 窗口自己的事 7**，逐行带 `landing` + `target` + `args` + `checkable/checked/enabled` —— 导入两项分别是 `open_model` / `open_motion`（`args=path`，没有按扩展名分流）、保存那一行是 `landing=script target=save_project`、`mmdm_action_view_physics` 是 `landing=operator target=toggle_physics`（票 05 记的那个开口）、两条预览行都是 `landing=operator target=set_preview args=name` 且**导出一项 checked=1**（勾选态读的是会话自己那一格：这个会话开局就在导出预览）；③ `git diff main...sclr/06 -- tests/test_59_window_wiring.py | grep -c check_window_op` = **0** ⇒ 那条"一次点击恰好一行账"的头号判词一字未改；④ `git diff main...sclr/06 -- src/cli/api_json.cpp src/gui/control_port.cpp mcp/` **空** ⇒ 版本字符串与 mcp 一个字节没动（票 09 / 08 的边界守住）；⑤ 它自己报的那次事故我核了：被写坏的夹具 `assets/fixtures/single-joint-pendulum.pmx` 与 main **逐字节相同**（sha256 `04ee089194523b64`，2276 字节）；⑥ rebase 只撞一处注释冲突（两边都留），它自己修掉了一处"自动合并留下的语义残迹"（`all_file_dialog_kinds()` 还列着已被删掉的 `FileDialogKind::ImportPmxVmd`））

- [x] 表里读得出每一行是谁的事；界面层不再直调会话实现。
- [x] 导入两项各对应一种文件，各点一次都能装上；每一项的结论不再取决于对话框返回了什么。
- [x] 探针那条"点一项 ⇒ 会话账恰好长一行（窗口自己的事 0 行、控制台 ≥1 行）"的判据换锚点后仍会红（摘掉接线就红）。
- [x] 勾选态与可用性从下层**读**，不靠菜单项自己刷新。

## Comments

- tech lead 记（票 03 验收时发现，票 03 落地时漏记、此处补上）：会话命令 `dump_bones(path)` 那一行的**算子面是空的**，
  理由声明在算子层那张表里（`SessionRowDecl::face_note`）：注册表里已经有一条**同名**的可见算子
  （`src/eval/dump_bones_operator.cpp`：`--model` 必填、把一个模型过一遍动作、**逐帧**写出每骨世界矩阵），
  而这一行写的是"**这个会话此刻站在那一帧**"的骨——两者不是同一个产品，而一张声明表装不下一个名字的两条参数表。
  ⇒ **票 08 删旧面之前必须有人收它**：要么本票把它落成一条**内置脚本**（物化会话动作 → 调既有 `dump_bones` 算子
  → 清理；这正是"一条动作要串几步"那个扩展口的用途），要么等参数表能按路分表时给既有算子长一条交互入口
  （那是紧跟的 `typed-operator-params` 那件事）。今天走旧面那条路的判据与器械（`tests/test_91`、`tests/test_92`、
  `tests/test_115` 里的 `mmdm.session.dump_bones(...)`）在票 08 里要迁到收口后的那一条上面——**在票 08 之前收**，
  别让那些覆盖跟着旧面一起消失。
- tech lead 决议（本票开工前）：走"既有算子长出交互入口"那条路 ⇒ 落成**票 11**
  （`11-one-name-two-paths.md`，`Blocked by: 03, 10`、`Blocks: 08, 09`）。**不**走内置脚本那条（它会把骨级数字改成
  由批量那条求值器算，而 `test_103` / `test_111` / `test_115` 这几条物理判据被测的正是"出自本会话求值器"这条性质），
  也不给这一行另起一个近邻名字（名字一旦发进 SKILL/PYTHON-API 就是承诺）。⇒ 那一行在本票里照旧**留空**，收口由票 11 承担
  （它 `Blocks: 08`，所以"旧面删掉之前收"这条仍然成立），本票不必为它花预算。

### 票 06（分支 `sclr/06`）—— 菜单与入口改接线

**形状**

* **菜单是界面层一张表**（`src/gui/app_session.h` 的 `AppActionLanding`）：每一行三样 —— 它出现在哪个菜单、
  它是**谁的事**、以及落点叫什么名字。三类：
  * `Operator`：名字就是 `command`，界面层只把名字与参数递过去（"能指向算子就指向算子"）；
  * `Script`：一条**内置脚本**入口（名字就是 `command`）；
  * `Window`：窗口自己的事（面板开关 / 帮助 / 退出 / 视角），不碰会话。
  行递给落点的实参也写在表里（`AppActionArg`：字面值 / "用户给的路径" / "会话此刻那一帧"）。
* **界面层不再直调会话实现**：`MainWindow::run_named_action` 现在把一行交给
  `mmdm::gui::run_menu_action()`（`src/gui/session_executor.cpp`）—— 算子行借上下文（那条唯一借条）后
  `call_operator(..., ExecutionPath::Invoke, ...)`；脚本行跑那条脚本；窗口行走一张 `WindowOwnCommand` 表
  （"有哪些命令"与"怎么执行"同一张表）。`AppSession::trigger_action` 那条 if 链整条删掉。
* **导入拆成两项**：`mmdm_action_import_pmx`（落点 `open_model`）与 `mmdm_action_import_vmd`
  （落点 `open_motion`）。按扩展名分流整条删掉（`AppSession::import_file` 与 `FileDialogKind::ImportPmxVmd`
  一起消失，连它那份合并过滤器与标题）。对话框那一步仍只有一处
  （`AppSession::ask_the_user_for_a_path(kind)` → 注入队列 / 真对话框），但它只给**路径**：跑哪条算子
  由点的是哪一项决定。
* **内置脚本那一族**（界面层，`builtin_scripts()`）：按名字注册、可见性与算子同一套语义（`OperatorVisibility`）、
  答案就是执行器那一份报告；跑在自己那一个命名空间里（不是控制台的 REPL）。第一条实例是
  `save_project`：**串几步**（先问会话自己有没有落点 → 有就存回原处、没有才要一个路径）→ 调那条算子
  保存 → 把算子自己的结论印出来当这一行的结论。路径与答案的喂入口就是既有的那一个
  （`MMDM_FILE_DIALOG_ANSWERS` / `FileDialogAnswers`），所以驱动它与驱动任何一条探针 op 同形；
  票 07 的"问一句 / 要一个路径"那条界面层能力接在**同一个**喂入口上（本票不建那个模块）。
* **勾选态与可用性从下层读**：只有一处写（`MainWindow::sync_menu_states()`）。勾的是**会话自己那一格**
  （`preview_cell()` / `physics().stepper`），控制台面板那一行勾的是那个面板此刻亮不亮（面板自己的
  `visibilityChanged` 也走同一处，不是"这一下被点过"）；可用性 = **落点在不在**（算子在注册表里 /
  脚本注册过 / 窗口认得那条命令）—— 指向不存在的东西的菜单项是**灭的**，点下去什么都不发生就是死项。
* **一次点击恰好留一行账**：落到会话上的那一行由那条动作自己的实现记（`finish()` 里那一处判定），
  什么都没落上去的那一下由菜单这一层记进**前端记录**。三类落点因此都还是"恰好一行"，
  `check_window_op()`（探针那条头号判词）**一个字没改**：面板开关 0/0、控制台 record ≥ 1、
  其余两列合计恰好 1 —— 所以"摘掉接线就红"照旧成立。
* **`toggle_physics` 收进来了**：它原来在 `the_session_is_the_one_it_acts_on()` 那张**手写**名单里
  （票 05 记成票 06 的开口），现在它是会话声明表里的一行（算子面就是这个名字本身），那张手写名单
  里那一项随之删掉 —— "它真的动了会话"这件事从此只有一处说法。代价：算子的名字多了 `toggle_physics`
  一个（`--api-json` 的算子清单 43 → 44），旧面那族也跟着多一个 `mmdm.session.toggle_physics()`
  （旧面由同一张表渲染；票 08 会把整族删掉）。

**判据：新增**

* `tests/test_59_window_wiring.py` 新增两条读数（`MENU_ROW` / `MENU_SUMMARY`：建好之后一次、
  跑完那一串 op 之后再一次）与两个类（6 条）：`TheMenuIsOneReadableTableTest`（5 条）与
  `TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest`（1 条）。判的是：账本的每一行都在读数里
  （两向）、三类都真的有用例（算子在注册表里 / 脚本恰好一项 / 窗口自己的事若干）、每一行的**落点真的在**
  （可用性 = 1，且 `landing=operator` 的那个名字在 `--api-json` 的算子清单里）、每一行收的参数名读得出、
  **一次触发报出来的 `command` 就是那一行写的落点**（表与接线漂开就点名）、勾选态跟着**会话那一格**走
  （同一跑里从导出预览切到实时预览：两项的勾与 `preview=` 那一格一致、勾中的恰好是会话说的那几格）、
  没有会话时预览那一项按**那条算子的**缺会话拒绝（什么都没做）。
* `tests/test_60_file_actions.py` 的导入那一族按新形状重述：`ImportPmxVmdTest`（一个对话框收两种扩展名、
  按扩展名分支）→ `ImportTest` 的 7 条。新增的两半是"两项各只要**一种**扩展名"与"**把 .vmd 喂给 PMX
  那一项、把 .pmx 喂给 VMD 那一项都不改变跑的是哪条算子**"（`.vmd` 喂给 PMX 那一项由模型那条装载实现
  具名拒绝、会话一个字节不动 —— 按扩展名分流回来就红）。

**判据：改动（逐条说明改了哪一条、为什么、判的还是不是同一件事）**

1. `test_60`：`test_the_one_dialog_accepts_both_extensions_and_branches_by_extension` 与
   `test_an_unknown_extension_is_refused_by_name_and_leaves_the_session_alone` 与
   `test_a_vmd_without_a_model_is_refused_by_name` 与 `test_a_pmx_answer_opens_a_new_session_with_the_model`
   与 `test_the_menu_item_and_the_probe_op_go_through_the_same_wrapper`：**同一条不变量按新形状重述**
   （判的还是"点一项真的装上东西 / 被拒时什么都没做 / 菜单那一项与旁路 op 是同一条路"），
   换的是它们钉的那一项的名字与扩展名那条形状 —— "按扩展名分流"不是判据被删了，是**产品那一件事
   被删了**（票面要求的就是这句）。
2. `test_60`：`test_the_same_answer_queue_drives_the_menu_item_and_the_op` →
   `test_the_same_answer_queue_drives_the_built_in_script_and_the_op`：判的两样都读 ——
   ① 那一行 `[DIALOG]` 读数（哪一个对话框、路径从哪来、`source=queue`）＋
   ② 产物（菜单那一项写的与旁路 op 写的**逐字节相同** + 脚本自己报的 sha256 与盘上的一致）。
   （中间一个版本上这一条只读产物：那时"要一个路径"开在**算子实现内部**，而算子的答案里没有
   "我开过哪个对话框"这一格。rebase 到票 07 之后**要路径那一步回到了脚本里**
   —— `mmdm_gui.ask_path('save-project')`，界面层那条能力 —— 界面层把那一行报在脚本自己的输出里，
   所以那一半读数回来了：这一条现在比原来**更强**，不是放宽。）
3. `test_60`：`test_a_headless_menu_click_without_an_injection_refuses_all_three_by_name` 的保存那一格：
   判词从 `"no session yet"` 换成那条算子自己的缺会话句（`save_project: refusing: ... so there is no
   session to act on and nothing was done`）—— 同一件拒绝**全仓只有一句话**（`missing_context_reason()`），
   而保存现在落在算子上。**并且加了一条**：那句话里不许出现 `"file dialog"`（没有会话时它不去问路径）。
4. 跟着形状走的数（都是"清单跟着产品走"，判的还是同一件事）：
   `test_60`/`test_64` 的动作账本 19 → 20（导入拆两项）、`test_82` 的动作数 19 → 20、
   `test_27` 的算子清单 43 → 44（+`toggle_physics`）、`test_91` 的"绑会话的入口"四处 → 五处
   （新增 `src/gui/session_executor.cpp`：一条**内置脚本**也走那**同一条**入口）、
   `test_94` 的 `gui-widget-copy` 计数 49 → 48（合并那一份界面文案换成两项各自那一份）、
   `tools/cjk_literal_allowlist.jsonl` 跟着删 6 条 / 加 5 条。
5. `i18n/catalog.tsv`：`action.import_pmx_vmd` / `action_tip.import_pmx_vmd` /
   `readme.walkthrough.note.import_pmx_vmd` 各拆成两项（菜单上真的多一项；目录与 README 那一节的
   两向对账会点名少一项）。
6. `tests/run_all_collect.py` 的窗口冷启预算：`test_59_window_wiring` 25 → 26（新增的那一条
   "没有会话时这一项落到算子上"要一次**没有会话**的窗口调用）。
7. `tools/check_portable.py` 的窗口路径 op 脚本与 `tests/test_06_portable_package.py` 的探针名单：
   两条 trigger 换成 `trigger:mmdm_action_import_pmx` / `trigger:mmdm_action_import_vmd`
   （原来那一项点两次、喂两个答案）。判的还是"菜单那一项真的做事"。

**反证臂（手工做过，三条各红过一次）**

1. **勾选态不读下层**：`the_row_is_checked()` 里 `set_preview` 那一支改成 `return true` ⇒
   `test_the_checked_state_is_read_from_the_session` 红并点名那一行：
   `AssertionError: Lists differ: ['1','1'] != ['1','0'] ... : the session starts in the export preview:
   [MENU] window menu row mmdm_action_view_preview_export ... checked=1`。
2. **落点指向一个不存在的算子**：`mmdm_action_view_reset_physics` 的 target 改成 `reset_physics_typo` ⇒
   `TheMenuIsOneReadableTableTest` 两条红（2 failures）并点名那个名字，其中一条：
   `AssertionError: 'set_preview' != 'reset_physics_typo' ... the verdict of
   mmdm_action_view_reset_physics speaks for the command set_preview and its row names the landing
   reset_physics_typo -- the row and the wiring have drifted apart`。
3. **改回"菜单直调会话实现"**（本票那条接线之前那个形状）：预览那两行的 `landing` 改成 `Window`、
   加一个直接调 `session.set_preview()` 的窗口处理 ⇒
   `TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest` 红：
   `AssertionError: Tuples differ: ('1','ok') != ('0','refused') ... ok=1 status=ok ...
   account_delta=1 ... preview=real-time` —— 正是那一条要抓的"没有会话时它静默落下去、账上还多一行"。
   摘掉接线那一条（"点一项 ⇒ 会话账恰好长一行"）在探针那一侧仍是同一条判词（`check_window_op()` 未改），
   票面已有的反证 A/B（注掉一处 connect / 接成空 lambda）照旧打在那上面。

**rebase 到 `f5a427b`（票 10 + 票 07 落地之后）的重述与重跑读数**

冲突一处（`src/gui/session_executor.cpp` 顶部那句 include：票 07 的注释与我的注释各说了一件事，
两边都留 = 一句），其余是自动合并。**自动合并的一处语义残迹我自己修了**：
`src/gui/file_dialogs.cpp` 的 `all_file_dialog_kinds()` 还列着 `FileDialogKind::ImportPmxVmd`
（票 07 新加的那个闭集按老形状写的，而我把那个枚举项拿掉了 —— 编译期就会断，不只是漂）。
合出来的形状是"对话框类别是**声明式**的（那一个闭集 + `find_file_dialog_kind` + `declared_file_dialog_kinds`）、
导入**不再按扩展名分流**"——哪一边都没退回旧形状。

按 tech lead 的要求①改了内置脚本：**"要一个路径"那一步现在走界面层那条能力**
（`mmdm_gui.ask_path('save-project')` —— 就是票 07 那条共用答复队列 `next_answer()`），
脚本自己那把路只有一句 `if _cell['has_session'] and not _path:`：有会话且没有落点才问，
**没有会话时一次都不问**（那一句拒绝仍是那条算子自己的"缺会话"那句 —— 判词只有一处，
`test_60` 里那条"没有会话时它不去问路径"的判据因此**一个字没改**还成立）。
②号从 129 起：本票**没有**新建判据模块（菜单那几条加在既有的 `test_59_window_wiring.py` 里），
`tests/run_all_collect.py` 里只动了我自己那个键（`test_59_window_wiring` 的冷启预算 25 → 26）。

**跑过的命令与结果**（rebase 之后那一轮）

```
mise run build                -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t06\build\mmdm.exe
mise run test --tier fast
[RESULT] passed 2496, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 399 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
mise run test --tier self-test --no-build
[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
mise run portable-build       -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t06\build\portable-build\mmdm.exe
```

（rebase 之前那一轮是 `passed 2457 / 260`：条数差是票 10 与票 07 自己的用例进来了。）

**三条反证臂（rebase 之后逐条重做，读数如下）**

* A **勾选态不读下层**：`the_row_is_checked()` 里 `set_preview` 那一支 `return true` ⇒
  `test_the_checked_state_is_read_from_the_session` 红：
  `AssertionError: Lists differ: ['1','1'] != ['1','0'] ... : the session starts in the export preview:
  [MENU] window menu row mmdm_action_view_preview_export ... checked=1`。
* B **落点指向不存在的算子**：`mmdm_action_view_reset_physics` 的 target 改 `reset_physics_typo` ⇒
  `TheMenuIsOneReadableTableTest` **2 failures**（`AssertionError: '0' != '1'` 与
  `AssertionError: 'set_preview' != 'reset_physics_typo' ... the row and the wiring have drifted apart`）。
* C **改回"菜单直调会话实现"**：预览两行的 landing 改 `Window` + 一个直接调 `session.set_preview()`
  的窗口处理 ⇒ `TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest` 红：
  `AssertionError: Tuples differ: ('1','ok') != ('0','refused')`（没有会话时它静默落下去、账上多一行）。

三条都改回原形状之后：`mise run build` 绿、`test_59_window_wiring` 52 条全绿。

**没做 / 不确定**

* **没跑全量档**（票面说 tech lead 收尾统一跑）；**没跑打包验收**（`mise run pack`）：本票改了
  `tools/check_portable.py` 那一份 op 脚本，全量档的包验收会读它 —— 我按纪律跑了
  `mise run portable-build`，打包验收那一步留给全量档。
* **没跑 bench**：本票没动每次调用都走的共享路（`gate()` / `validate_params` / `flag_scope_error`
  一个字没改），票 11 那条注释就是这条纪律的写法。
* **内置脚本随包形态没做**（一份 .py 随包 + 关字节码写出 + 逐名双向白名单 + 包内清单）。**今天这一版
  脚本是怎么被带进二进制的**：源码是一个 C++ **字符串字面量**，写在
  `src/gui/session_executor.cpp` 的 `script_table()` 里（连同名字、可见性与那一句 doc），编译期就
  进了 `mmdm_gui.exe`；跑的时候把这个字符串交给那**唯一**一份执行器（`mmdm::ScriptInterpreter`，
  `src/cli/embedded_python.cpp`），用的是它自己那一个命名空间。**spec 里那条形状还差**：
  ① 脚本本体作为**一份文件随包**（打包时复制进包，而不是编进二进制）；② 写出时**关字节码**（不让
  `__pycache__` 这种落产物进包）；③ "哪几条脚本这一版有"的**逐名双向白名单**（包里清单 ↔ 注册表
  逐名对账，多一条少一条都点名）；④ 包内清单本身。这条形状不在这张票面的勾选项里，我按 tech lead
  的指示把差的那几步记在这里，**由票 09 收**。
* **保存那次对话框的 `[DIALOG]` 读数**：中间一个版本上它没了（理由见判据第 2 条），
  **rebase 到票 07 之后回来了**（要路径那一步在脚本里、走界面层那条能力，界面层自己把那一行报在
  脚本的输出里）—— 这一条不再算"没做"。
* **`toggle_physics` 进了旧面的机读块与 mcp 那条动词的视野**（tech lead 自己会核）：rebase 之后的
  快档 **2496 条全绿、一条都没跟着动** —— 也就是说今天没有任何判据要求旧面那族"只有哪几条"，
  只有票 08 删整族的时候要处理它。
* **`set_preview` 没有会话时现在拒绝**（具名、什么都没做）：以前菜单那一项会把那一格先落下去
  （实现允许那样）。这是"菜单落到算子上"的直接后果 —— 那一行的声明写着它要一个现成会话。
  要不要让它"没有会话时也落下去"，是**那一行的声明**要不要改的事，不是接线的事；本票如实钉在
  反证臂 3 那一侧。
* **不确定**：`toggle_physics` 这一行的 `doc` 是我写的一句人话（它会成为算子的 summary 与旧面那一条
  的说明），措辞要的话 tech lead 改；它进 `--api-json` 之后 SKILL / PYTHON-API 的重渲染是票 09 的事。
* **不确定**：菜单那一张表的 `args` 那一格只报**参数名**（值与来源由行那一列说）。参数名与算子声明
  一致今天靠**行为**判（多一个少一个都当场具名拒绝），没有按注册表逐字对账 —— 要不要再加一条
  结构判据（读 `--api-json` 的参数表对账），留给复核。


### 全量档收尾（分支 `green/full-tier`）：本票漏掉的两笔

收尾那一票在 main 的内容上量全量档，红里有两处是本票（06）的账：动作账那一格数字，与"菜单那一行
搬到算子面之后掉了一格写回缝记录"。判据一字未放宽：第 1 条是"跟着产品读数走"，第 2 条是**修产品**。

1. **那三条的动作账本 19 → 20**（`test_61` / `test_62` / `test_63` 各一条 `19 != 20`；判的还是"名单还是那一份"）。
   20 条今天读得出来，两截来历都读过 commit：19 那一截里**已经**含着物理预览那一行（gui-wiring 09 的
   `48b721b7`，14 → 15）与重置物理那一行（real-time-preview 05 的 `64cb775a`，18 → 19）；**+1 是本票**把
   "导入 PMX · VMD"拆成两项（`open_model` / `open_motion`）。本票改齐了 `test_59` / `test_60` / `test_64` / `test_82`
   （上面第 4 条就是那张 19 → 20 的账），**漏了** `test_61` / `test_62` / `test_63`（`test_66` 由票 08 的
   `66cabea9` 补齐）。那三条判的就是"名单还是那一份"，所以本票落地那一刻它们就该红；今天把三处的数改到 20，
   并把这两截来历写进那三处注释（`test_62` 那一条是本票这一截的完整口径）。
2. **写回缝那一笔（"谁写了编辑数据"）在算子面上掉了 —— 真产品退化，已修**（`test_61` 的 `KeyposeTest` 第 2 条：
   `test_the_menu_item_writes_the_visible_pose_at_frame_zero`，红在 `edit_operator` 那一格）。
   本票把菜单那一行的落点从"界面层直调会话实现"改成"递给算子"（验收清单第 1 条要的那件事）之后，
   `mmdm_action_keypose` 那一下的结论不再由 `AppSession::keypose` 交回来的那份 `AppOutcome` 当结论，而是
   `run_the_operator_row()` 从答案的文本 + 数据里**重新拼**一份 —— 那一份里 `edit_attempted` / `edit_wrote` /
   `edit_operator` / `edit_has_translation` / `edit_has_rotation` 那几格是**默认值**，而跑过的实现记下来的东西
   只落在会话自己那份 outcome 上。于是"打关键帧"这一下明明穿过了写回缝（`motion_set_key` 真的写了键、编辑数据
   摘要真的变了、`[STEP]` 那一行也写着 `through the operator .motion_set_key.`），窗口那条逐 op 证据行
   （`[GIZMO]`）却报"什么都没写" —— 缺格被读成了"没写"。读数（同一个窗口、同一串 op，第 4 条 op =
   `trigger:mmdm_action_keypose`）：
   * 改前：`[GIZMO] window op 4 ... edit_attempted=0 edit_wrote=0 edit_bypassed=0 edit_operator=- edit_translation=0 edit_rotation=0`
     （判据就在这一格上红：`+ motion_set_key`）；
   * 改后：`[GIZMO] window op 4 ... edit_attempted=1 edit_wrote=1 edit_bypassed=0 edit_operator=motion_set_key edit_translation=1 edit_rotation=1`
     （`test_61` 整模块 40 条全绿；`edit_translation=1 edit_rotation=1` 也正是"打键写的是**整个**姿态"那一格）；
   * 控制组：把这三笔改动 `git stash` 掉、重建、同一条 op 的读数回到上面那份"改前"，`git stash pop` + 重建
     之后又是"改后" ⇒ 绿是这三笔带来的。
   修法（三处，各一处职责）：`AppWriteBack` 那一笔记录落在**会话**上（`src/gui/app_session.h` 的 `AppWriteBack`
   + `last_write_back()`）；唯一的写者仍是那个从 `GizmoOpResult` 里读缝那几格的地方（`AppSession::fill_edit`，
   只有真的走到写回那一步才推进世代号）；而唯一把"这一次点击"拼成结论的地方（`src/gui/session_executor.cpp` 的
   `run_the_operator_row`）**按世代号**把那一笔取回来填进那几格 —— 世代号没动 = 这一下没写编辑数据，所以
   "没写"与"写了但读数掉了"分得开（`undo` / `redo` 那几行照旧是 0 / `-`）。判据一字未改：这一条判的还是
   "菜单那一项写的确实是可见姿态、写它的是那条写回缝算子"。


- tech lead 复核（`green/full-tier` 落地 `2bed6ca4`）：本条：动作账/动作表 19 → 20 的来历，以及那处**产品退化**（菜单「打关键帧」那一下的 `edit_operator` 读数）与修法。
  我自己在**落地内容**上整跑了全量档 —— **除票 09 那 4 条散文红之外 0 红 / 0 error / 0 unknown**
  （读数 `build/test-results/20261013T174555Z-full-j8.txt`：非 pass 只有 `test_108`×2 与 `test_118`×2）；
  快档整跑前后都是 `passed 2552, failed 4`（同上那 4 条）、自检档 `passed 260`。
  另：`test_66` 里「同一个数（20）」的来历注释已与 `test_61/62/63` 对齐（同一份按 commit 量的口径），断言一字未动。
### 全量档收尾（分支 `green/full-tier`）：本票漏掉的两笔

收尾那一票在 main 的内容上量全量档，红里有两处是本票（06）的账：动作账那一格数字，与"菜单那一行
搬到算子面之后掉了一格写回缝记录"。判据一字未放宽：第 1 条是"跟着产品读数走"，第 2 条是**修产品**。

1. **那三条的动作账本 19 → 20**（`test_61` / `test_62` / `test_63` 各一条 `19 != 20`；判的还是"名单还是那一份"）。
   20 条今天读得出来，两截来历都读过 commit：19 那一截里**已经**含着物理预览那一行（gui-wiring 09 的
   `48b721b7`，14 → 15）与重置物理那一行（real-time-preview 05 的 `64cb775a`，18 → 19）；**+1 是本票**把
   "导入 PMX · VMD"拆成两项（`open_model` / `open_motion`）。本票改齐了 `test_59` / `test_60` / `test_64` / `test_82`
   （上面第 4 条就是那张 19 → 20 的账），**漏了** `test_61` / `test_62` / `test_63`（`test_66` 由票 08 的
   `66cabea9` 补齐）。那三条判的就是"名单还是那一份"，所以本票落地那一刻它们就该红；今天把三处的数改到 20，
   并把这两截来历写进那三处注释（`test_62` 那一条是本票这一截的完整口径）。
2. **写回缝那一笔（"谁写了编辑数据"）在算子面上掉了 —— 真产品退化，已修**（`test_61` 的 `KeyposeTest` 第 2 条：
   `test_the_menu_item_writes_the_visible_pose_at_frame_zero`，红在 `edit_operator` 那一格）。
   本票把菜单那一行的落点从"界面层直调会话实现"改成"递给算子"（验收清单第 1 条要的那件事）之后，
   `mmdm_action_keypose` 那一下的结论不再由 `AppSession::keypose` 交回来的那份 `AppOutcome` 当结论，而是
   `run_the_operator_row()` 从答案的文本 + 数据里**重新拼**一份 —— 那一份里 `edit_attempted` / `edit_wrote` /
   `edit_operator` / `edit_has_translation` / `edit_has_rotation` 那几格是**默认值**，而跑过的实现记下来的东西
   只落在会话自己那份 outcome 上。于是"打关键帧"这一下明明穿过了写回缝（`motion_set_key` 真的写了键、编辑数据
   摘要真的变了、`[STEP]` 那一行也写着 `through the operator .motion_set_key.`），窗口那条逐 op 证据行
   （`[GIZMO]`）却报"什么都没写" —— 缺格被读成了"没写"。读数（同一个窗口、同一串 op，第 4 条 op =
   `trigger:mmdm_action_keypose`）：
   * 改前：`[GIZMO] window op 4 ... edit_attempted=0 edit_wrote=0 edit_bypassed=0 edit_operator=- edit_translation=0 edit_rotation=0`
     （判据就在这一格上红：`+ motion_set_key`）；
   * 改后：`[GIZMO] window op 4 ... edit_attempted=1 edit_wrote=1 edit_bypassed=0 edit_operator=motion_set_key edit_translation=1 edit_rotation=1`
     （`test_61` 整模块 40 条全绿；`edit_translation=1 edit_rotation=1` 也正是"打键写的是**整个**姿态"那一格）；
   * 控制组：把这三笔改动 `git stash` 掉、重建、同一条 op 的读数回到上面那份"改前"，`git stash pop` + 重建
     之后又是"改后" ⇒ 绿是这三笔带来的。
   修法（三处，各一处职责）：`AppWriteBack` 那一笔记录落在**会话**上（`src/gui/app_session.h` 的 `AppWriteBack`
   + `last_write_back()`）；唯一的写者仍是那个从 `GizmoOpResult` 里读缝那几格的地方（`AppSession::fill_edit`，
   只有真的走到写回那一步才推进世代号）；而唯一把"这一次点击"拼成结论的地方（`src/gui/session_executor.cpp` 的
   `run_the_operator_row`）**按世代号**把那一笔取回来填进那几格 —— 世代号没动 = 这一下没写编辑数据，所以
   "没写"与"写了但读数掉了"分得开（`undo` / `redo` 那几行照旧是 0 / `-`）。判据一字未改：这一条判的还是
   "菜单那一项写的确实是可见姿态、写它的是那条写回缝算子"。


补记（同一个数的来历，四处现在是**同一份口径**）：`test_61` / `test_62` / `test_63` / `test_66` 那四处的注释
各带**自己那条链**的短 sha —— 14（`test_61` 的 `4ce30282` / `test_62` 的 `af136cf9` / `test_63` 的 `78e8df7b`）、
`test_66` 是 16（`51b73c2e`，它建起来时物理预览那一行就在里面了）-> 15（`48b721b7`）-> 16（`51b73c2e`）-> 18
（`cff1a9be`）-> 19（`64cb775a`，`test_63` 是 16 -> 19 在`64cb775a`那一步一起补的）-> 20（本票那一截）。
`test_66` 那处原来把 +1 说成"票 06 加的物理预览"：**那一行早在 19 里**，tech lead 的 `2bed6ca4` 与这一笔
把四处改对；四处的**判法一个字没动**（只改来历的说法），四支各自的 `--pattern` 读数：`test_61` 40 / `test_62` 23 /
`test_63` 34 / `test_66` 35，全 0 failed。
