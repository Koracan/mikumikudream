# 04: 四条点名读数成为算子

**What to build:** 状态、证据、外观、摘要各成一条算子，"点名"就是点那条算子的名字。只有被点名的那条答案带它那几格；没点名时那几格**缺席**（不是空串、不是旧值）。贵的那种（编码、视口装配、摘要）只在那一条请求里被真算。

**Blocked by:** 03.

**Status:** landed（落地：main `fa399b0`；本票一笔。tech lead 复核：自跑一遍快档 2434/0；自己另驱动了一遍四条读数——`state` 那一份**恰好 25 格**，`evidence` 只多 `product_bytes` / `product_sha256`，`appearance` 只多那五格 upload_*，`digest(edit_data)` 只多 `digest_scope` / `digest_value`（与帧无关 ⇒ 无 `digest_frame`）、`digest(frame|viewport_batch)` 那两格加 `digest_frame`；一条动作（`set_frame`）的数据就是那 25 格、一族读数都不多；四条读数各自的数据都含那 25 格。`--api-json`：算子 39 → 43，`log` 仍不是算子，`session` 块与 main 相同。`test_97` 那一处改严了（逐族对账），不是放宽。验收帐见 Comments）

- [x] 四条读数各是一条算子，名字就是点名；不给算子结果加"可选块"这一维。
- [x] 没点名时那几格**缺席**；点名一条不会顺手把另一条也带出来。
- [x] 相位账与"没点名不增长"两条语义不变（计数与判定同形）。
- [x] 按请求算摘要的那条仍是唯一一处，且一次请求只算一次。

## Comments

票 04（分支 `sclr/impl`）—— 四条点名读数各成一条算子：一行一个名字，点名就是点那条算子的名字。

### 落地形状

* **声明表里那四行填上了算子面**（`src/operators/session_family.cpp`）：名字就是稳定名
  （`state` / `evidence` / `appearance` / `digest`），`face_note` 那一格清空 —— 那一格的话
  说的是"这一行还没有算子面、为什么没有"。表里还剩两条面留空的：`log`（那一格计数，永不成为算子）
  与 `dump_bones`（撞名，票 06 收）。**没有第二份声明**：注册照表循环做，四条读数与 17 条动作走的
  是同一段注册代码。
* **答案的数据那一半 = 这次运行自己产出的那份文档**（`invoke_the_session_row`）：把算子层那条
  "宿主现读的那一份"换成运行交回来的那份文档（`SessionActionAnswer::state_json`）。于是点名证据
  ⇒ 产物那两格；点名外观 ⇒ 装配那五格；点名摘要 ⇒ 作用域那两格（与帧有关时再加"是哪一帧"）；
  点别的名字 ⇒ 那三族**一格都没有**（不是空串、不是旧值）。对**动作**那 17 条，这一改是逐字节
  不变（动作自己产出的就是那份会话状态）；只有 `window` / `screenshot` 两条的答案文档换了
  （它们自己那条命令产出的是一份窗口读数 —— 旧面那条路交的也是它，两个面因此第一次对齐）。如实
  记在下面。
* **`state` 进了"命令名 -> 会话上那一条"那段映射**（`src/gui/session_executor.cpp`）：它答的
  就是那份会话状态文档本身，所以这一段没有第二件要算的事 —— 不碰会话、也不在会话那本账上留一行
  （旧面 `mmdm.session.state()` 走的就是这条路：直接把这份文档交出去）。那一句人话**读声明表里
  那一句**（算子面的 summary 与它是同一句），不写第二遍。
* **"要不要一份现成会话"那一问改成读声明**（`needs_an_existing_session`，一处实现）：要的是那一列
  写着 `Session` 的行。于是读状态那一条在**什么都没装载**的会话上也答得出来（"还没有会话"正是
  那份文档里的一格 `has_session`），与旧面 `state()` 的答案逐格相同；造会话那四条与答窗口那两条
  照旧不要。旧面那一条路一个字节都没动（`state` / `log` 在 Python 出口里就短路了，根本不进这
  一段）。
* **点名要外观那几条在算子面上也先把像素那一对交给会话**（`WindowSessionActions::run`，用的是同
  一处判定 `names_the_appearance`）：不交的话同一份请求在两个面上算出来的不是同一批字节（装配的
  相机矩阵是按那一对算的）。**不置**"这一次执行点了名"那一位 —— 一条 `run_operator` 不是一次脚本
  执行，那一位会被**下一条**脚本当成自己点的名读走。
* **算子层那个借用接口少了一格**（`SessionActions::state_json` 删掉）：数据那一半不再从那里读；
  它现在只有旧面那条绑定与端口信封在读（那是 `SessionBinding` 那一格，形状没动）。
* **四条读数在算子面上一律 invoke-only**（与那 17 条同形）：命令行那个程序里是 rc=3"这个前端没有
  这条入口"；参数一律必填（与旧面那一条路"收齐了才跑"同一个事实）。

### 判据

新增器械 `tests/test_125_the_readings_are_their_own_operators.py`（14 条，**一个**窗口：一台离屏
控制端口跑完整串请求；已登记进 `tests/run_all_collect.py` 的 `WINDOW_COLD_START_BUDGETS`）：

* **格子归属由两份声明互相判**（都不抄名录）：那一族声明表里 `kind = NamedReading` 的四行 × 那份
  有类型的来源的**时机**那一列（`Always` / `WithTheSession` 属于状态那一条）。两向：时机里出现
  的读数必须有一条读数行、读数行必须有时机认领它。顺手判了**那四行的 `face_note` 必须是空的**。
* **测出来的是同一个集合**：四条读数各经 `run_operator` 的 invoke 路答一次，每条答案（`data`）
  里**恰好**有它自己那一族 + 所有人都有的那 25 格；两条动作（`select_bone` / `set_frame`）与端口
  信封的 `state` 那一格各判一次"别的族一格都没有"。
* **相位账**：四个括号各读一次相位累计（读一次 → 发这条请求 → 再读一次）。点证据 `motion_encode`
  ≥ 1 而另两相 0；点外观 `viewport_assembly` ≥ 1 而另两相 0；点摘要（edit_data）`edit_digest`
  **恰好 1** 而另两相 0；点状态与两条动作三相全是 0。值也真的产出了（字节数 > 0、两枚 sha256 是
  64 位 hex、装配报的帧号就是会话此刻那一帧）。
* **两条面同值**：同一条读数经旧面与算子面各答一次，点名的那些格逐位相同（`state` 那一对紧挨着
  读 —— 那份文档是现读的，`world_frame` 那种格会跟着别的读数走）。
* **状态那一条在空会话上也答**（与旧面答出来的格子集合相同）。
* 反证常驻（都只喂同一组判据函数，不去改产品）：每条答案都带上全部三族 / 点名的读数那一相是 0 /
  顺手算了别的族那一笔 / 一次请求算了两遍摘要 ⇒ 必须红并点名。
* 摘要那一条判了**两条臂**：`edit_data`（与帧无关 ⇒ `digest_frame` **缺席**）与 `frame`
  （它在，且就是会话此刻那一帧）。

既有判据**改了两处**（都是"跟着形状走"，没有一处是放宽）：

1. `tests/test_27_invalid_params_exit_code.py`：`OPERATOR_NAMES` 39 → 43（新增 `appearance` /
   `digest` / `evidence` / `state`），判词里的数也跟着改。它判的是"注册表里有哪些名字、每个
   名字可被调用"。
2. `tests/test_97_mcp_skeleton.py`：`help state` 原来判"答案里第一条的 kind 是 session"。`state`
   今天**两族里都有**（它既是那一条会话命令，也成了一条算子），而 mcp 的 help 是"哪一族里有就报
   哪一族" ⇒ 改成逐族对账：出口里有的那几族各报一条、一条不缺，而且每一族的 summary 与参数表都与
   出口那一份逐格相同。判的还是"help 从出口渲染"，比原来严（原来只判了那一族的 kind 那一格）。
3. `tests/run_all_collect.py`：新模块的窗口冷启预算 1 条（理由写在表里）。

**没改**：其余既有判据全绿（快档 2420 → 2434 条、失败 0），尤其是老面那一族
（test_102 / 104 / 105 / 106 / 107 / 119 / 121）一个字节没动。`--api-json` 的 `session` 块与
`control_port` 块仍与 tip 逐字节相同（`session` 块是那 23 行的名字 / 参数 / 人话渲染出来的，
对着源码逐行比过：那三格一格没变），schema 仍是 `mmdm.api/2`，算子 39 → 43。

### 如实记下的三处

* **`window` / `screenshot` 两条算子的答案文档换了**（见上）：它们现在交的是自己那条命令产出的
  那份窗口读数（旧面那条路交的就是它）。没有判据钉这两条的成功答案（离屏下它们具名拒绝），所以
  没有一处判据跟着动 —— 但这是行为改变。
* **读一次状态不在会话账上留行**（与旧面 `state()` 同一件事）。端口那条收尾读的"本次新增的会话
  账行"因此对它不涨；记账那一票（05）若要它涨，改的是这一处。
* **点名要外观的算子请求不推窗口**（端口那条收尾只认脚本执行那一条路）：这是票 03 的决定，本票
  没动 —— 它"答的是一批字节"，不是"窗口跟着会话走"。要它跟着走是另一件事。

### 没做 / 驱动不了的

* `log` 那一行照旧没有算子面（它永不成为算子），`dump_bones` 照旧撞名留空（票 06 收）；两行都
  还在表里、都还声明着为什么。
* 命令行上那四条读数逐条都是 rc=3（"这个前端没有这条入口"），参数错仍是 rc=2 —— 由
  `tests/test_124` 与 `tests/test_27` 覆盖。
* **全量档没跑**（本票验收不要求，票 03 也是这个做法）。风险如实说：全量档里与算子表相关的几处都
  是对着机读出口动态读的（grep 过 `len(operators)` 这类硬数，除了 test_27 那一份已改的清单以外
  没有第二份名单），包里那三份文档是打包时从同一个出口渲染的。
* `mise run bench` 没跑：这一票不动记账那一相（那是票 05 的重锚），也不动任何一次请求的固定开销。

### 验收

```
mise run build                            -> [OK] D:\Koracan\source\cpp\mikumikudream\.dsh\wt\sclr\build\mmdm.exe
mise run test --tier fast                 -> [RESULT] passed 2434, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file); not run full tier 397 cases (run them with: mise run test --tier full); self-test tier 260 cases (run them with: mise run test --tier self-test); foreign build 0 cases; prestage not run (this run has no module that needs packaged artifacts)
mise run test --tier self-test --no-build -> [RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0
```
（快档收集集 2420 → 2434，多出来的 14 条正是新模块那 14 条；自检档因为动了测试机器那张预算表，
按纪律 --no-build 另跑一次。）
