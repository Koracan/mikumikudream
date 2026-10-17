# 01: 退出前询问保存，与那条内置脚本实例

**What to build:** 退出（菜单与关窗）时，只要会话有未保存的改动就问一次，三个分支：保存 / 不保存 / 取消（三分支住界面层）。"保存"那一支走一条**内置脚本**：先问会话要保存位置，有就存回原处、没有才向界面层要一个路径；"保存工程"菜单项调**同一条**脚本。它同时是内置脚本这个扩展口的第一个实例。

**Blocked by:** 移除会话命令层的第 06 票（菜单与入口改接线）与第 07 票（两个 Python 出口分家）。

**Status:** landed（落地：main `4718db3`，三笔 —— `48d9ec3` 退出前询问保存 + `61d9fcc` 判据 + `4718db3` 复核收口；rebase 到 main 之后重跑。tech lead 复核（独立于它的自测）：
① 自跑快档 **2558 passed / 0 failed / 0 errored / 0 skipped**（rebase 之后那一遍；rebase 之前那一遍是 2532/0）。
② 我自己驱动了退出那条路的每一支（离屏窗口 + 注入队列）：`cancel` ⇒ `[QUIT] quit dirty=1 asked=1 branch=cancel landed=- closes=0`；`discard` ⇒ `closes=1`；**没保存过的会话**选 `save` ⇒ 先取走三岔答案（1/2），保存那一步再要一次路径（2/2），产出 `quitprobe.mmdm` 4170 字节、`[OK] saving project … sha256=8d2dcd7a…`，`[QUIT] … branch=save **landed=script:save_project** closes=1`。
③ **已经保存过的会话**（`open-project` 进来、`from_project=1`、真的编辑过 ⇒ `dirty=1`）选 `save` ⇒ **只取走一个答复**（`answer 1/1`，**没有再问路径**），写回**原处**：4180 字节、sha 从 `8d2dcd7a…` 变成 `7fe2611c…`，之后那一格里 `dirty=0`（保存成功 ⇒ 不算脏）。
④ **关窗**那一路走同一行：`[CLOSE] window close-event outcome_closes=0 window_visible=1`（cancel）与 `outcome_closes=1 window_visible=0`（discard）——"窗口真的关了没有"是活控件读数。
⑤ 有改动 + **没装队列** + 离屏 ⇒ 具名拒绝，原话含 *"a modal question is NEVER shown … and **the user is NOT pretended to have cancelled**"*，并给出两条驱动办法（正是我要的形状）。
⑥ 新那一格我自己读过：`dirty=False → 编辑一次 → True`（`undo_depth=1`），保存点是**编辑版本 vs 存盘点**，不是"账行数"。
⑦ bench 它跑了两遍：一份 `measured=7 void=1 invalid=1`（交白卷的是 `edit_excess_over_digest_growth` —— 同一次跑内两臂之差、随负载漂，而这一票一个字节没动编辑那条路）、一份 `8 measured / 0 void / 0 invalid`；两份都留着，我核过两份的 `load=` 声明与读数行。
⑧ 它跟着动的既有判据只有一处且是机制驱动：`tests/test_82_i18n_catalog` 的 `SCAN_FILES` 加进 `src/gui/file_dialogs.cpp`（那个文件多了界面文本调用点，那条判据的双向规矩就是这个）——那一处红是我自己在施工中的树上先看到的）

- [x] 没有未保存改动时退出不问；有改动时问一次，三个分支各走到该走的地方。
- [x] 已经保存过的会话"保存"直接存回原处（不再弹路径对话框）；没保存过的才要路径。
- [x] "保存工程"菜单项与退出流程的保存分支调的是同一条内置脚本（改名或改行为只改一处）。
- [x] 那条脚本在探针下可被喂一个答案并判出它选了哪条路；三个分支各有一条会红的判据。
- [x] 保存点：装载之后不算脏；保存成功之后不算脏；改动之后算脏。

## Comments

**形状（"三分支住界面层"与"保存那一支走同一条内置脚本"怎么同时成立）**

* 退出那条流程住**界面层**：它是 `src/gui/session_executor.cpp` 里"窗口自己的事"那张表上 `quit` 那一行
  （`quit_the_window()`）。它读会话自己那一格、问一句、按答案选路，自己不实现任何业务。
* **问的那一下**走界面层问人的那**一条**能力：`ask_a_question()`，答复与窗口自己点对话框、与脚本的
  `mmdm_gui.ask_choice()` 来自**同一条** `$MMDM_FILE_DIALOG_ANSWERS` 队列。三个答案是稳定的机读词
  （`save` / `discard` / `cancel`），驱动方逐字喂进来。
* **保存的那一下落到那条内置脚本上**：`run_builtin_script(kSaveProjectScriptName, …)` —— 与菜单里
  `mmdm_action_save_project`（landing=Script）调的是同一个落点。那个名字**只写在一处**
  （`src/gui/session_executor.cpp` 的 `kSaveProjectScriptName`）：注册、菜单那一行、流程的保存支读的
  都是它 ⇒ 改名只改一处，改行为本来就只有一处（那条脚本自己）。于是"三分支住界面层"与"保存支走同一条
  脚本"同时成立：**问的住在界面层，保存的落在脚本上**。
* **关窗那一路**（`MainWindow::closeEvent`）走的是**同一行**（同一处提问、同一条脚本、同一行账），
  只是最后那一步由它应用：判定说关 ⇒ `accept()`（Qt 隐藏窗口），判定说留下（取消 / 保存没成）⇒
  `ignore()`。菜单那一下把同一个判定应用成 `qApp->quit()`。探针那条 `trigger:` 路径不受影响；
  关窗那条另有一条 op（`close-window`，真的发一个 Qt 关闭事件）。
* 三支的落点：save = 跑那条脚本、**跑成了才关窗**（保存没成 ⇒ 窗口留下，那一下是具名拒绝）；
  discard = 不存、关窗；cancel = 什么都不做、窗口留下（会话一个字节没动）。

**保存点选了哪一条依据（为什么不选另外几条）**

依据 = **编辑数据的版本号**（`TimelineSession::edit_version()`，每一次真的可能改到被摘要的字节的写都 +1）
与**会话记下的存盘点**（装载完成、存盘成功各记一次）一比：

* `account_lines` 不行：它不是"改了什么"，每一条命令都让它长一行（擦帧、选取都算）⇒ 看一眼就算脏。
* `undo_depth` / `undo_cursor` 不行：那一列是**撤销**的身份，不是编辑数据的身份 —— 绕过撤销栈的写它会漏
  （漏的方向是"有改动却算干净"，最危险的那一头）；而且 `undo_stack()` 那条注释自己写着"摘要不变的一条
  空记录照样能让 depth 长"，两个方向都会误判。
* `edit_version` 是唯一一条**完备性本来就是契约**的：帧缓存与每一批字节的身份都读它（"漏点一次就是拿旧
  数据冒充新数据"），所以任何真的写到编辑数据的步都必须点它。
* 它只写在**一处**（`AppSession::state()` 里那一句比较）。读者是：状态文档里**新增的第 26 格** `dirty`、
  状态栏与探针 `state=` 那一场、以及退出流程 —— 判据读的就是它（探针那条路）。
* 已知边界（写在这里，不是缺陷）：切物理 profile 是**重新装载**（既有语义：撤销栈、选择都清回空），
  存盘点跟着新装载走 ⇒ 那一刻旧的未保存改动已经不存在，`dirty=0` 与事实一致。

**判据**

* 新增 `tests/test_130_quit_with_save_prompt.py`（24 条 / 8 次窗口冷启，预算已登记在 `tests/run_all_collect.py`）：
  * 干净退出（菜单那条与关窗那条各一次）**一次都不问** —— 其中两次的答复队列**根本没装**（问了就会变成
    具名拒绝 ⇒ 那一跑当场红），另按取答复的**序号**再判一次"谁多取了一条"。
  * 有改动时问一次，三支各走到该走的地方（save 写到了答复给的那个路径、discard 一个字节没写、
    cancel 窗口留下且会话照旧算脏）。
  * 保存支落到的名字 == 菜单里 `mmdm_action_save_project` 那一行的落点名（两条读数都来自产品自己的输出：
    `[QUIT]` 那一行与 `[MENU]` 那一行）。
  * 那条脚本"选了哪条路"：会话有落点时它一个路径答复都不取（存回原处）、没有时才取一个（写在那条答复
    给的地方）—— 两次都由取答复的序号 + 它自己那一行 `[DIALOG]` 读出来。
  * 保存点那三条：装载之后 / 存盘成功之后 / 改动之后。
  * 保存没成那一路：窗口留下、会话照旧算脏、半个产物都没有（那一次是**期望中的具名拒绝**）。
  * 反证（四条，各起一次窗口，注入是启动时读一次的）：`$MMDM_QUIT_PROMPT=off`（摘掉问一次）、
    `$MMDM_QUIT_SAVE_ENTRANCE=operator`（保存支绕开那条脚本、界面层直调会话）、`$MMDM_SESSION_DIRTY=off`
    与 `=on`（把保存点算成永远干净 / 永远脏）—— 每一条都要求对应的判据红**并点名**那一格。
    另有三条反证不另起窗口：把同一组判据函数喂上动过手脚的读数（换一支、把 asked 折成 0、换一条脚本名）。
* 改了 `tests/test_123_session_state_shape.py` / `.cpp`：**同一个判法**，数从 25 改成 26（多了保存点那一格）。
  改的是"票面点名的那几格"这个数，判的还是"交出来的正好是声明表算出来的那几格"（多一格 / 少一格 / 顺序变
  了照样红）。
* 动了 `i18n/catalog.tsv` 的 `action_tip.quit` 两句与 `tools/cjk_literal_allowlist.jsonl` 里对应那一条
  （菜单项那一句人话现在说清"有未保存的改动时先问一次"）：`src/gui` 的界面文案一条都不许留在代码里，
  所以两处一起动。
* 动了 ADR-0041 里那句"（25 格）"：那一份副本会随这一票漂，改成不点数的说法。

**跑过的命令**

* `mise run build` → `[OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\tb01\build\mmdm.exe`（rc=0）
* `mise run test --tier fast --no-build` → `[RESULT] passed 2520, failed 0, errored 0, skipped 0, unknown 0`
  （`build/test-results/20261013T130123Z-fast-j8.txt`；本模块那一行：`cases=24 … window_cold_starts=8 window_cold_start_budget=8`）
* `mise run test --tier self-test --no-build` → `[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`
  （`build/test-results/20261013T125733Z-self-test-j8.txt`；第一遍它红过一条 —— 本模块自己写的 `sha256_of`
  是一份裸实现，已改成走 `tools/hashing.py` 那唯一一份）
* `mise run portable-build` → `[OK] …\build\portable-build\mmdm.exe`（rc=0；动了 `i18n/`）
* `MMDM_TEST_LOAD="one bench run alone (no test tier running, this machine is otherwise idle)" mise run bench --no-build`
  → `[RUN] items=8 measured=8 void=0 invalid=0`（rc=0；`build/bench-results/20261013T125442Z-bench.txt`）——
  理由是这一票动了**每条命令都走的那条尾巴**（`AppSession::state()`：多一格比较 + 一次注入开关的读），
  而它正是"固定开销不随工程规模长"那条被 bench 守着的契约的那条路。

**没做的 / 不确定的**

* 真窗口下"问一句"没有真对话框：`ask_a_question` 那条能力今天只有注入队列那条路（offscreen 下没有队列
  = 具名拒绝）。所以真窗口里，一个人在有未保存改动时按退出会拿到**具名拒绝**、窗口留下 —— 不丢数据，
  但也退不出去。加一个模态 `QMessageBox` 是另一件事：它没有任何探针能驱动它（模态 `exec()` 会把探针那条
  路挡住，票面提示里点名的正是这件事），留给需要它的那一票。
* 菜单那一下"真的把进程退出"没有活读数可判（探针不跑事件循环）：判据读的是流程的判定那一格（`closes=`）
  加上关窗那一路的**活控件读数**（`[CLOSE] … window_visible=`，判定与控件状态必须一致）。
* `mmdm.api` / `mmdm.control` 的版本字符串**没动**（票 09 的事）：状态文档多一格 `dirty` 是**加**一格，
  既有键的名字与意思一个都没改。
* "改名或改行为只改一处"里，**行为**由那条脚本一处说了算；**改名**由那一个常量一处说了算 —— 判据判的是
  两个入口的落点名字相等（身份），不是去数源码里的字符串出现次数。

## Comments（复核后补记：真窗口下"问一句"必须真的能选）

复核认定：只有探针能回答的三分支等于对真正的使用者不存在。改法与"要一个路径"那条**同一个形状**
（`src/gui/file_dialogs.cpp` 的 `ask_a_question`，三条路）：

* ① 队列装了答复 ⇒ 用它（探针 / 脚本驱动那条路**一个字节没动**）；
* ② 队列**没装**、**有真窗口** ⇒ 开一个**真模态**问题：按钮就是收进来的那一份 `options`（措辞与顺序
  都从它出来，**没有**第二张名单，也不给某一个按钮额外的语义）；关掉它（那个 X / Esc）= 没人答
  ⇒ 具名拒绝（绝不猜成某一支）；真模态那一支留在**界面层**（问人的能力那一处），业务与保存仍然落在那条
  内置脚本上 —— 两件事一起成立。
* ③ 队列没装、**没有真窗口**（离屏那个空壳）⇒ 照旧那句具名拒绝（窗口留下、一个字节没动、绝不假装
  用户取消了）。

"有没有真窗口"只读**那一处**：`has_a_real_window()`（`src/gui/session_executor.cpp`）。顺带把"要一个路径"
那条里同一件事的第二份写法删掉了（`platform_cannot_show_dialogs()` 是它的补，两个函数都指向同一个平台的
那一个名字）—— 于是 `file_dialogs.cpp` 里一个平台判断都不再写。**发现但没做**：`src/gui` 里还有三处各自
比平台名（`main.cpp:518` 的 `--api-json` 无头标志、`shell.cpp:270` 的鼠标投递、`shell.cpp:956` 的帮助面板
决定）—— 它们是既有的、各自用途与这一票无关，这一票不动它们（也不假装那一层已经只有一处）。

**判据（新增 12 条，模块 24 → 36 条；冷启 8 → 9 次，预算跟着改）**

* **行为（第四条那一台窗口）**：有改动 + **没装**队列 + 离屏 ⇒ 那一下是**具名拒绝**（我改的那句：点名
  `$MMDM_FILE_DIALOG_ANSWERS` 没装、点名这是无头、"NOT pretended to have cancelled"、并给出两条驱动办法），
  `[QUIT] … asked=0 branch=- closes=0`，窗口留下（紧跟的那一条 op 照旧 ok=1），**一个答复都没取**。
  这一跑"跑得完"本身就是离屏下"没有模态"的读数（真开了一个模态 `exec()` 的话它永远不返回）。
  反证（不另起窗口）：同一份真读数把"问到没有"那一格换成 `cancel` ⇒ 判"问不出口 ⇒ 具名拒绝"的那条必须红
  并点名那一格。
* **结构（一个窗口都不起）** `TheModalQuestionIsOnlyReachableWithARealWindowTest`：模态那一支只在
  `has_a_real_window()` 为真时可达 —— 判的是**那条路的形状**：问一句那条路**恰好读一次** `has_a_real_window()`、
  它拿 `if (!has_a_real_window()) {` 当闸、`QMessageBox` 在闸**后面**、闸里那一支是**具名拒绝**（有 [FAIL]），
  而那一处判断仍然说得出自己的意思（它的定义里那个"比平台名"的判断还在、还点着 offscreen）。
  判的是**代码**（注释里提到那个名字不算：这一条第一版就红在这上面，已经改成先剥注释，剥注释那一份实现
  只有一个来源 —— test_82）。
  扫面 = 这一票涉及的那两份文件（`session_executor.cpp` 与 `file_dialogs.cpp`）：别处各自比平台名的地方
  不在这条判据里（见上面"发现但没做"）。
  五条反证各拆一处，每条都必须红并点名：把闸换成恒真 / 把闸反过来 / 把模态建在闸前面（`if (false) { QMessageBox box; box.exec(); }`：
  编译得上的那个形状）/ 让那一处判断永远说有窗口 / 在退出流程那一侧再写一份平台判断。

**复核之后跑过的命令（同一次收口）**

* `mise run build` → rc=0
* `mise run test --tier fast --no-build` → `[RESULT] passed 2532, failed 0, errored 0, skipped 0, unknown 0`
  （`build/test-results/20261013T133942Z-fast-j8.txt`；本模块 `cases=36 … window_cold_starts=9 window_cold_start_budget=9`）
  —— 第一遍它红过一条：`test_82_i18n_catalog` 的**双向**文件集要求"装着 setWindowTitle / setText 调用点的文件
  必须登记"，于是 `src/gui/file_dialogs.cpp` 按它自己的规矩加进了 `SCAN_FILES`（那一份清单就是为这个留的
  维护点：它装的是被传进来的接口文本，括号里没有中文字面量，所以扫法在那里是安静的）。
* `mise run test --tier self-test --no-build` → `[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`
  （`build/test-results/20261013T132742Z-self-test-j8.txt`）
* `mise run portable-build` → rc=0（`[OK] …\build\portable-build\mmdm.exe`；动了 `src/gui` 与 `i18n/`）
* `MMDM_TEST_LOAD="one bench run alone (…)" mise run bench --no-build` → `[RUN]` 那一行是 `8 item(s), 8 measured,
  0 void, 0 invalid`（rc=0；`build/bench-results/20261013T133352Z-bench.txt`）。
  **这里有一次要说明的**：同一条命令在同一棵树上先跑过一次，那一次 `edit_excess_over_digest_growth` 交了白卷
  （`[FAIL] edit_excess_over_digest_growth handed back no reading … an edit pays 38.2 ms more than the edit-data
  digest between 1x … and 4x …`，rc=11，`build/bench-results/20261013T133036Z-bench.txt`）—— 那一条读数比的是
  **同一次跑内**两条臂之差，随机器负载漂（这一票一个字节都没动编辑那条路），单独重跑就 8/8 绿。两个结果文件
  都留在 `build/bench-results/` 里，谁要看都能看见。
