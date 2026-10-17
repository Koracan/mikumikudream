# 10: 算子的答案能说"这是拒绝（什么都没做）"

**What to build:** `OperatorResult` 多一格"这一跑是**拒绝**（什么都没做）"，四个前端据此把它报成拒绝（rc=2、
Python 抛出带 `exit_code == 2` 的拒绝类、控制端口 `refused=true`），而不是折进"跑了但判定否"（rc=1）。
会话动作那一族里**要读会话才知道做不做得了**的那些拒绝——`set_frame` 的帧越界、`set_preview` 的名字不在
那两个里、导出预览下的 `reset_physics`——在算子面上今天报 rc=1（`RuntimeError`，连 `exit_code` 那一格
都没有），而**同一件事**在旧面是 rc=2。旧面（`mmdm.session.*`）删掉之前必须收掉：否则票 08 之后
"拒绝必须能被判成'什么都没做'"这条不变量在这些动作上就没了。

**Blocked by:** 04, 05（它是算子答案的形状，落在那族动作与四条读数都注册完之后）。

**Blocks:** 08（旧面删掉之前它必须在）。

**Status:** landed（落地：main `4bf27c3`；本票一笔。tech lead 复核（独立于它的自测）：① 自跑快档 **2466 passed / 0 failed / 0 errored / 0 skipped**（`build/test-results/20261013T112051Z-fast-j8.txt` 在票的 worktree 里，elapsed 200.7 s）；② `--api-json` 与上一版逐行差分**只有一行** —— 码 2 那行的 `outcomes` 多出 `Ran (refused)`，其余 917 行逐字节相同（refusals 表与 `python_module` 一个字没动）；③ 我自己驱动一遍离屏窗口（`python --script`）：`set_frame(99999)` / `set_preview('no-such-preview')` / 空栈 `undo` 三处，新旧两面**同一个类**（`ContextRefusedError`）、**同一个码**（`exit_code=2`）、同一句具名理由，而**什么都没做**（25 格状态文档逐字节相同、会话账 1 → 1、帧不动的 0）；④ 判定否那一档仍是 1（`mmdm motion_set_key --bone head --frame 1 --translation 0,0,0` ⇒ rc=1，「判定否」与「拒绝」在同一个二进制上分得开））

- [x] 内容级的那三处拒绝在算子面上是**拒绝**：rc=2、什么都没做（会话状态与账都不变），并且与旧面逐字同码；旧面那几行一字不改。
- [x] Python 侧：这样一次拒绝抛出的异常带 `exit_code == 2`（落在既有的那四个拒绝类之一，还是新起一个名字——这是本票要定的决定，定完要落到 ADR 与 `--api-json` 的 refusals 表那一处）。
- [x] 控制端口：run 答案里 `refused=true`、`exit_code=2`、`text` 是那一句具名拒绝。
- [x] "判定否"（rc=1）与"拒绝"（rc=2）在四个前端上仍然分得开：既有判据里判这两档的那几条不许被放宽，并且要有反证（把该报拒绝的那一条改成报判定否必须红）。
- [x] 判决否那一条**不许**被顺手改成拒绝：`out.ok=false` 而**没有**拒绝理由的那一次运行仍然是 rc=1。
- [x] 版本号不在这里涨（票 09 的事）；但如果 Python 面多出一个异常类名，它就是承诺的一部分，写进那张 refusals 表。

## Comments

- 票 03 验收时发现（tech lead 实测，不是推测）：`mmdm_gui python --script` 里
  `mmdm.invoke_operator('set_frame', frame='99999')` 抛 `RuntimeError` 且 `exit_code` 一格都没有（= rc=1，
  "跑了但判定否"）；同一件事在旧面 `mmdm.session.set_frame(99999)` 是 rc=2 的**拒绝**（什么都没做）。
  票 04 验收时我又撞到同一条形状两次：`digest` 点名一个会话没站着的帧、`undo` 在栈空时，两处都是
  `RuntimeError`、没有 `exit_code`。
  所以这一格不是"以后可能要用"，是**今天同一个动作在两族面上给出两个结论**，而票 08 之后只剩算子那一族。
- 为什么票 03 不收（当时的判断，记在这里备查）：票 03 的验收只点名"缺会话、缺窗口"那两类拒绝，而"这一跑是拒绝"
  是**算子答案的新形状**（既有 invoke 算子也没有它），加一格要同时动四个前端的读法、Python 的异常面与
  `--api-json` 的 refusals 表 —— 那是它自己的一张票，不是顺手能收的。

- 票 10 落地（形状与我定的那几个决定）：`OperatorResult` 多两格 —— `bool refused`（这一跑是拒绝：什么都没做）+
  `std::string refusal`（那一句具名理由，**逐字**就是实现交回来的那一句）。唯一写法是 `OperatorResult::refuse(why)`
  （`ok=false` / `refused=true` / `refusal=why` / `log` 恰好一行 `log_line(Fail, why)`），gate 拦下的那几种也走它 ——
  于是"一次拒绝的答案长什么样"只有一处。实现那一侧只有一处改：`src/operators/session_family.cpp` 的
  `invoke_the_session_row()` 把 `SessionActionAnswer::refused` 原样搬进答案（不再是 `out.ok = !answer.refused`）。
  那五处（帧越界 / 预览名不在那两个里 / 导出预览下重置物理 / 点名会话没站着的帧 / 栈空时撤销）在算子面上因此都是
  rc=2，而拒绝那一次照样带那一份会话状态文档（既有的一条：拒绝也交数据）。`mmdm.session.*` 那条路一行没动。
- 退出码那一份映射按新形状重述：`exit_code_for(CallStatus, bool)` -> `exit_code_for(CallStatus, const OperatorResult&)` ——
  跑过了那一格看答案两样（判定否 = 1、拒绝 = 2；两者都让 `ok=false`）。四个前端各问它一次，没有第二处写码：CLI
  （`src/cli/main.cpp`；拒绝那一档的日志走 **stderr** —— rc=2 的行不在 stdout 上）、控制端口（`src/gui/control_port.cpp`：
  `refused` 仍从那个码读出来，`refusal` 在"跑过了那一档"取答案里那一句）、Python 面两个入口、窗口那一面（它本来就把
  这一次报成 `refused`，既有判据 test_115 的菜单面 / test_126 的探针账在守）。`--api-json` 的退出码表那一列现在**全推导**：
  码 2 多出 `Ran (refused)`，码 0 / 1 / 3 那三格逐字不变。
- **Python 面：不新起类名**（本票要定的那个决定）。这样一次拒绝抛的是既有的 `ContextRefusedError` —— 它本来就是
  "这一跑什么都没做"那一个类（`parse_one_json_object` 那条路早就在用它），而**旧面同一件事抛的也是它**：同一个拒绝在
  两族面上连类名都相同，票 08 迁判据时那一格不用动。它自己的 docstring 与模块 doc 里"哪几种拒绝"那两处各补了一句
  （跑过了但什么都没做也归它），既有类名与既有判词一字未改；`mmdm.session.*` 的实现与它那几行拒绝一字未动。
  因此 `--api-json` 的 `python_module.refusals` 表**一个字都没改**：那一行早就以 `exit_code 2` 承诺了它，这一票在机读
  出口上只多出退出码表那一处（`Ran (refused)`）。版本号没动（票 09）。
- 判据新增：`tests/test_127_the_answer_says_it_refused.py`（15 条，**4 次**窗口启动：一台离屏控制端口读完整串、两台各带一个
  反证取值（开关是进程启动时读的，不可能共用）、加一次脚本入口读**进程码**；结果文件里那一行
  `window_cold_starts=4 window_cold_start_budget=4`），登记进 `tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS`（4 + 逐条理由）。
  它判行为与集合：① 那五处在算子面上四样齐（`refused=true` / `exit_code=2` / `ok=false` / 那一句具名理由非空、一行、
  点名它判的东西、`text` 与它逐字相同、`log` 恰好那一行）；② 什么都没做（状态文档一格不差、会话账整本一行不多、撤销栈没动、
  **编辑数据的内容摘要**一个字节没变）；③ 两族面同码同句同类名；④ Python 面 `exit_code==2`、落在 `--api-json` 声明的
  那些拒绝类之一、逃出来的那一次**进程码 2**；⑤ 判定否那一档在四处仍然是 1 / 不带 `exit_code` 的 `RuntimeError`
  （`motion_set_key` 的无头入口缺参数），两档不许互相冒充。
- 反证（两条，各自**驱动产品自己**，同一个二进制上只让那一格失效）：`$MMDM_OPERATOR_ANSWER_REFUSAL`（唯一读处
  `src/operators/registry.cpp`，只认 `drop` / `force`，别的取值等于没设）：`drop` = 把那一格折掉（= 加这一格之前的行为）⇒
  判"这是拒绝"的那几条红并点名 `refused` / `exit_code`；`force` = 只要判定否就冒充拒绝（= 前端把两档混成一档的坏法）⇒
  判"判定否还是 1"的那几条红并点名；两条臂各自在同一条读数上自证"另一档仍然绿"。另外做了**改回旧形状**的现场反证
  （把 `invoke_the_session_row` 临时改回 `out.ok = !answer.refused` 再构建）：`test_every_one_of_them_is_a_refusal` 红、
  `test_an_uncaught_refusal_ends_the_run_with_two` 红（`1 != 2`，traceback 正是
  `RuntimeError: operator 'set_frame' failed (1 log lines)` —— 票面记的那个症状），随后改回 ⇒ 全绿。
- 改动的既有判据（逐条，判的还是同一件事）：
  * `tests/test_32_invoke_identity.cpp` 退出码那条 check：按新形状重述并**扩展**一臂（多了"跑过了 + `refused=true` ⇒ 2"），
    label 与那个二进制自己的检查数（44，`tests/test_83` 钉着）都不变；poll 拒绝那条 check 多判了答案里那两格
    （`refused` 与 `refusal == 那句具名理由`）。判的还是"状态 + 答案 -> 那一个码"。
  * `src/cli/api_json.cpp` 的 refusals 表那一格：喂给映射的东西从 `false` 换成一份空答案（那几行对应的状态都不是 `Ran`，
    答案那一维在它们上不被读）—— 输出逐字节不变（实测 `--api-json` 的 `python_module` 那一块没动）。
  * `registry.h` 的 `RefusalDecl` 字段 `status` 改名 `outcome`（它现在交出来的也可能是 `Ran (refused)`）：它没有读者
    （全仓只有自己的定义与那一处推导），判据一条都没碰它。
  * `tests/run_all_collect.py`：新模块的窗口预算那一行。
  * 其余既有判据一字未改（test_27 的"四类 / 四个 rc=2"、test_83 的 44、test_84 的四码与四类、test_92 的三档、
    test_124/125/126、test_121/107 …）。
- 跑过的命令与结果：`mise run build` ⇒ `[OK] .../build/mmdm.exe`；`mise run test --tier fast` ⇒
  `[RESULT] passed 2466, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 397 cases ...`
  （`build/test-results/20261013T105910Z-fast-j8.txt`，`perf=8`；那一行 `[MODULE] module=test_127_the_answer_says_it_refused
  cases=15 blocks=1 window_cold_starts=4 window_cold_start_budget=4`）。`tests/test_127` 单独先后各跑一次（红臂与绿臂，见上）。
  另外（动了测试机器那一半 + 改了每次调用都走的共享路）：`mise run test --tier self-test --no-build` ⇒
  `[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0`（`build/test-results/20261013T110952Z-self-test-j8.txt`，`perf=5`）；
  `MMDM_TEST_LOAD=t127-refusal-cell mise run bench --no-build` ⇒ `[INFO] 8 item(s), 8 measured, 0 void, 0 invalid, elapsed 103.194s` +
  `[OK] bench`（读数 `build/bench-results/20261013T111233Z-bench.txt`）—— 跑它的理由：这一票改了**每次调用都走的**那一处
  （`call_operator()` 里一次拒绝的写法与反证开关那一跳），而 bench 守的正是"固定开销不随工程规模涨"。
- 我没做的：
  * 别的算子在执行期自己点名的失败仍然 rc=1（它们的答案不填那一格）：`motion_set_key` 的无头入口缺参数（本模块把它当
    "判定否"的对照臂）、`content_digest` 的钉子对不上、`physics_selftest` 的常量不一致（ADR-0007 那条补记记着的那笔账）。
    填它们各自是一次决定（票 11 为 `dump_bones` 的交互路做了一次），本票不动 —— ADR-0024 的补记把这条边界写明了。
  * 前端记录那一本账本模块读不到（端口面没有它的读者）："被拒的那一次在它上面恰好一行"由探针那一族守
    （test_60 / test_65 / test_126）。本模块判的"什么都没做"是状态文档 + 会话账整本 + 编辑数据摘要。
  * 窗口那一面不另判一份（理由写在模块 doc 里）。
- 我不确定的（边界上两处，你要改的话各是一处小改）：
  * **没新起异常类名**（上面那条决定）。若要一个自己的名字（例如 `OperatorRefusedError`），代价是 `kRefusalTypes` 一个类
    + `python_module_refusals()` 一行 + `tests/test_27` 那条结构判据的名单各加一处；本模块里"类名落在声明过的那些里"
    那条两行跟着改（它不写死名字）。
  * "两族面同一个拒绝类名也相同"这条把本票的决定钉住了；票 08 删旧面之后那半句自然消失（要留判据的话，留
    "落在机读出口声明的那些拒绝类之一"即可）。

### 全量档收尾（分支 `green/full-tier`）：`test_65` 那一句判词按今天的话重述

main 的内容上，`test_65_physics_in_the_window.FailurePathsTest.test_switching_physics_without_a_session_is_refused_by_name` 红：判据找 `no session yet`，而窗口今天报的是
`toggle_physics: refusing: the interactive context carries no scene (ctx.scene == nullptr), so there is no session to act on and nothing was done`。

为什么话变了（读代码，不猜）：`mmdm_action_view_physics` 那一行的落点是**算子**（`toggle_physics`），所以没有会话时先答的是算子那一侧的**前置判定** —— `call_operator()` 里那位 `needs_context()` 问"这个上下文里能跑吗"（`src/operators/registry.cpp`），答否的那一句来自 `missing_context_reason(kNeedsSession, ...)`；而 `AppSession::toggle_physics()` 自己那句（`physics preview: there is no session yet ...`）这一趟**根本没跑到**（前置判定先拒）。缺窗口 / 缺会话 / 缺约束图那三句全仓只有一处实现、写法是一整行字面量 —— 本票那一族把"这一跑是拒绝、什么都没做"这条不变量钉住的时候定下来的形状 —— 所以判据不该再抄实现里那句旧话。

判的还是同一件事（**没有会话时这条动作被具名拒绝**），改后的判词钉三个稳定读数：`toggle_physics`（是谁的拒绝）+ `carries no scene`（缺的是哪一样：没有会话可动；`test_91` 用的是同一个标记）+ `no session to act on`（它说的就是"没有会话"这件事本身）。反证臂一字未动：`ok=0` / `status=refused` / rc≠0 / `has_session=0` / "拒绝 = 会话账一行都不长（那一行账落前端记录）" 都还在。`test_65` 整模块 34 条全绿。


- tech lead 复核（`green/full-tier` 落地 `2bed6ca4`）：本条：`test_65` 那句判词按集中后的拒绝句重述（判的还是「没有会话时这条动作被具名拒绝」）。
  我自己在**落地内容**上整跑了全量档 —— **除票 09 那 4 条散文红之外 0 红 / 0 error / 0 unknown**
  （读数 `build/test-results/20261013T174555Z-full-j8.txt`：非 pass 只有 `test_108`×2 与 `test_118`×2）；
  快档整跑前后都是 `passed 2552, failed 4`（同上那 4 条）、自检档 `passed 260`。
  另：`test_66` 里「同一个数（20）」的来历注释已与 `test_61/62/63` 对齐（同一份按 commit 量的口径），断言一字未动。