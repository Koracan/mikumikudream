# 06: 菜单与入口改接线

**What to build:** 菜单是界面层的一张表，行分三类：指向算子、指向一条内置脚本入口、窗口自己的事。**能指向算子就指向算子**。"导入"拆成 PMX 与 VMD 两项、取消按扩展名分流。点任意一项都真的落到会话上。

**Blocked by:** 03, 04, 05.

**Status:** ready-for-agent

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
   `test_the_same_answer_queue_drives_the_built_in_script_and_the_op`：改成读**产物**
   （菜单那一项写的与旁路 op 写的**逐字节相同** + 脚本自己报的 sha256 与盘上的一致）。
   为什么：保存那条路"要一个路径"那一步现在开在**算子实现内部**，而算子的答案里没有"我开过哪个
   对话框"这一格（旧面那条路的 `AppOutcome` 里才有），那行 `[DIALOG]` 读数**没了**（如实记在
   "没做"里）。判的还是"同一条队列驱动两个入口"，证据从一行读数换成产物本身。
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

**跑过的命令与结果**

```
mise run build                -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t06\build\mmdm.exe
mise run test --tier fast --no-build
[RESULT] passed 2457, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 399 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
mise run test --tier self-test --no-build
[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
mise run portable-build       -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\t06\build\portable-build\mmdm.exe
```

**没做 / 不确定**

* **没跑全量档**（票面说 tech lead 收尾统一跑）；**没跑打包验收**（`mise run pack`）：本票改了
  `tools/check_portable.py` 那一份 op 脚本，全量档的包验收会读它 —— 我按纪律跑了
  `mise run portable-build`，打包验收那一步留给全量档。
* **没跑 bench**：本票没动每次调用都走的共享路（`gate()` / `validate_params` / `flag_scope_error`
  一个字没改），票 11 那条注释就是这条纪律的写法。
* **内置脚本随包形态没做**（一份 .py 随包 + 关字节码写出 + 逐名双向白名单 + 包内清单）：脚本本体
  今天写在 `builtin_scripts()` 里（编进二进制）。spec 里写着这条形状，但它不在这张票面的勾选项里，
  也**不确定**归票 07 还是票 09（两票都没写它）—— 我没有替谁决定。
* **保存那次对话框的 `[DIALOG]` 读数没了**（理由见判据第 2 条）：其余每一条对话框照样有那一行
  （菜单那一层问的那些、旁路 op 那些）。
* **`set_preview` 没有会话时现在拒绝**（具名、什么都没做）：以前菜单那一项会把那一格先落下去
  （实现允许那样）。这是"菜单落到算子上"的直接后果 —— 那一行的声明写着它要一个现成会话。
  要不要让它"没有会话时也落下去"，是**那一行的声明**要不要改的事，不是接线的事；本票如实钉在
  反证臂 3 那一侧。
* **不确定**：`toggle_physics` 这一行的 `doc` 是我写的一句人话（它会成为算子的 summary 与旧面那一条
  的说明），措辞要的话 tech lead 改；它进 `--api-json` 之后 SKILL / PYTHON-API 的重渲染是票 09 的事。
* **不确定**：菜单那一张表的 `args` 那一格只报**参数名**（值与来源由行那一列说）。参数名与算子声明
  一致今天靠**行为**判（多一个少一个都当场具名拒绝），没有按注册表逐字对账 —— 要不要再加一条
  结构判据（读 `--api-json` 的参数表对账），留给复核。

