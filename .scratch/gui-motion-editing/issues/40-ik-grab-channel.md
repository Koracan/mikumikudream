# 40: IK 抓取的**通道**（缝的形状 + `*.ikgraph` 的生命周期）

**What to build:** 让"在 GUI 里抓 **IK 骨自己的 translate 手柄** = 一次 **IK 目标编辑**"这件事有**承载它的通道**。

**Status:** design-first（本轮**只出设计**，不写实现代码）

**发现于**：票 19 的第三轮。票 19 交付了 **② 键空间修正** 与 **③ 集成环判据**；票面里的 **① 抓取手势** 被**移出**到本票 ——
理由是它不是"换个算法"，而是**要改缝的形状**：`src/gui/edit_seam.h` 的 `EditRequest` 现在只有 (kind, frame, bone, transform, has_translation, has_rotation)，
**没有**"接管哪一帧 / 目标点 / 约束图"这个通道；而"接管" = `fk_to_ik` + `ik_takeover` 两个算子 + 一份 `*.ikgraph` 的**生命周期**（谁持有、存哪、编辑后怎么重算）。

## 已经量好的（票 19 的预备轮，直接当本票的基料）

* 抓 **IK 骨本身**：契约严格成立 —— amount 0.0976817608 ⇒ 末端世界移动 **0.0977450**（腿跟着目标走）；
* 抓**链节/末端**会被模型自带 IK 覆盖：末端 achieved **6.25591148e-05** vs amount 0.0977（差三个数量级）、链节差 **4.3%**；
* **IK 关着的帧**抓 IK 骨拖：骨自己动了 7.427 而**画面一个像素都不变**（`upload_changed=false`）⇒ 必须**点名**（「这根骨只在它的 IK 使能时才驱动那条链」），**不许**静默无操作；
* 拒绝与说明由**票 37 的算子核心**给（链节骨 + 该帧 IK-on ⇒ 点名拒绝），GUI **只转达**；
* `--gizmo-window` 只接鼠标 op；数据路径 op 在它下面点名拒绝（rc=2）—— 这是既有口径。

## 本轮（设计轮）要交付的

1. **通道的形状**：`EditRequest`（或它的上位结构）怎么承载"接管哪一帧 / 目标点 / 约束图"？给**两个以上候选**，各自说清**代价**（谁要多存什么、谁是第二份真值、谁能被别的前端复用）。
   ★ 必须正面回答：**判据（谁被 IK 转到 / 该帧 IK 是否使能）不许出现第二份实现**（ADR-0010）；
2. ★ **`*.ikgraph` 的生命周期** ★：谁**持有**（会话？Scene？工程文件？）、**存在哪**（内存/磁盘/工程文件）、
   **编辑之后怎么重算**（与票 33 的 `refresh_after_edit`、票 36 的活范围是什么关系）、**保存/撤销**时它怎么办（撤销栈是票 17）；
   ★★ 并且**明确写出它与票 20（工程文件格式）的接口** ★★ —— 20 正在排队，本轮的结论要能直接喂给它；
3. **手势语义**：抓哪个手柄、动哪些骨、用户看见什么；"看见什么就得到什么"在 IK 上**分两段**（会话内成立 / 跨软件只在整段折叠那条路上成立）；
4. **判据**（每条都要有**会失败的路径**）：怎么用**独立生产者**（不是实现自己印的数）证明"目标点真的被接管了"；
5. **它会动谁的地盘**：文件清单 + 是否要改 ADR（**若是，先报我，不要自己写 ADR**）；
6. **你不确定/没证到的**。

## 边界（本轮）
**不许改**任何受版本控制的文件（`src/**`、`tests/**`、`docs/**`、`assets/**`、`cmake/**`、别人的票面）；
**不许碰** `src/gui/**`（票 38 正在改它）、`src/eval/**`、`src/operators/**`、`assets/**`、`docs/adr/**`、`AGENTS.md`、`tests/run_all.py`。
**不许** merge / push / 提交（本轮没有可提交的产物）。可以读任何东西、在 `build/` 下写实验脚本。

## 为什么先要设计
`EditRequest` 加一格 = **改接口**；`*.ikgraph` = **第二份状态**（本仓库所有"两份必然漂"的教训都在那里）。
这两件事都要先看结论与代价，再决定实现落在哪一轮、要不要动 ADR。
---

# 实现轮（t40i，分支 `impl/t40-ik-channel-eval`）

**范围**：tech lead 划的「与 gui 无关的那一半」—— `src/eval/**`、`src/operators/**`、
`tests/test_40_*.py`、`docs/`（追加）、本票面。**没碰** `src/gui/**`、`assets/**`、`docs/adr/**`、
`AGENTS.md`、`tests/run_all.py`、`tests/test_run_all_stale_guard.py`、`tests/ground_truth.py`、
`tests/oracle_common.py`。

## 落了什么

1. **派生只有一份**：`src/eval/ik_derive.{h,cpp}` —— PMX 的 `BoneIk` → 内部 `IkConstraint`：
   链序**反转**、`end`=ik.target、`goal_bone`=IK 骨自己、`iterations`=`ik.iteration_count` 原样、
   限位盒原样（弧度）。★ **一次把所有 enabled 的 IK 都派生成约束** ⇒「带齐所有相交约束」是
   构造性质（票 31 的边界守卫仍是那一份判定，没有复制）。
2. **N 条约束的图有了入口**：新算子 `ik_graph_from_model --model <pmx> --bindings <file>`
   （参数表里没有 `--motion`/`--output`）；写出前拿**静置姿态**给每条约束干解一次，跑不起来就
   rc=1 且一条不写。实测 miku：**10 条链 / 47 链节 / 10668 字节**（上一轮原型 10698：差的 30 字节
   是写侧把限位盒格式成 **float32 度**，见 `docs/build/fk-ik-edit-pipeline.md` 的追加段）。
3. **`ik_takeover` 加 invoke**：核心抽到 `src/eval/ik_takeover.{h,cpp}`（`ik_takeover_mark_frames`
   是**唯一**的标记写点），两条入口共用；`InteractionContext` 加一格**借用视图**
   `IkConstraintGraph* ik_graph`（前向声明，算子层不依赖 eval 层）；请求那一格是「**哪条链 / 哪一帧**」
   （`--chain` + `--frame`），★ **目标点不进这一格** ★（它已经在 IK 骨自己的键里 ⇒ invoke
   **点名拒绝 `--goal`**）；这一帧这条 IK **关着** ⇒ 点名拒绝（判定 = `motion_sampler.h` 的
   `ik_switch_on` —— 票 37 的那一份实现**导出**了，`motion_edit.cpp` 匿名 namespace 里那份删掉）。
4. **判据**：`tests/test_40_ik_graph_from_model.py`（7 条）、`tests/test_40_ik_derive_fold.py`（8 条）、
   `tests/test_40_ik_takeover_invoke.py`（2 条，驱动自检算子 `ik_takeover_probe`：**45 条检查**）。
   ★ 载体为什么是**自检算子**而不是像票 32 那样加一个 `*_test.exe` ★：CLI 只走 execute、Python 的
   invoke_operator 是 NotImplementedError、GUI 的会话是票 17 的地盘；而 `tests/run_all.py` 的
   `SOURCE_DIR_OWNERS`（票 22 的目录 census）要求 `build/*.exe` **每一个**都在那张表里登记 ——
   那张表**不在本票的边界里**（实测：加了 exe 目标之后 `test_directory_census_forces_a_decision` 红：
   `ik_takeover_invoke_test.exe … 构建图=['core','eval','io','operators','physics'] 登记=[]`）。
   自检算子（与 `eval_probe` / `physics_selftest` 同一个形状）自己搭起会话（栈上的 Scene + 派生出来的
   图）再走**真的** `run_operator_invoke("ik_takeover", ...)` —— 不新增二进制、不动别人的表，
   判据仍然打在**真入口**上。驱动那条 Python 用例自己用 CLI 把同一件事再做一遍
   （`ik_graph_from_model` + `ik_takeover`），三份图（派生 / invoke / execute）按**字节 + sha256** 对账。

## 判据的实测（原始输出在 `build/tmp40/`、`build/t40_derive/`、`build/t40_fold/`、`build/t40_invoke/`）

* **派生 == PMX 事实**：期望值全部来自 `mmdm inspect --format json`（独立生产者）；链序反转还用
  **父子关系**独立验证（links[k] 必须是 links[k+1] 的祖先）；两条反证：没有 enabled IK 的模型 ⇒
  点名拒绝（`append-chain.pmx`）、把图套到另一个模型 ⇒ 点名拒绝且**图一个字节没改**（sha256 比过）。
* **折叠产物 == 会话姿势**：地板**按链现场量**（= 该链自己的模型 IK 在这份动作里 IK 开着的那几帧上的
  最差 `|末端 − IK 骨|` = **1.360255668e-04** @f25）；产物偏差 **7.652771463e-05**（≤ 地板）@f20、
  产物目标到达 **7.601680012e-06**、会话 **7.103517132e-05**；设计轮的 7.652771e-05 / 7.601680e-06 /
  7.103517e-05 **逐位复现**。另一条独立断言：控制组（图在、没有接管）产物与源文件**逐字节相同**。
* **限位盒**（票面要求补测）：派生的图原样带盒子（结构断言 + 与 `inspect` 的弧度值对账）；
  把盒子关掉再折一遍 ⇒ **姿势逐值相同**，`左ひざ` 的旋转里 15 个矩阵元素差 **6e-08**
  （字节差 = `-0.0` 与 `+0.0` 的符号位）⇒ 这一帧不改姿势，但**必须**派生进去。
* **带齐相交约束（A/B，票 31 的守卫）**：只带 `左足ＩＫ` 的图 ⇒ `collapse.fold_boundary` 点名
  `左つま先ＩＫ` + `左足首`；完整派生图（10 条）⇒ **不被边界拦**。
* **两条入口同一份**：C++ 单测 46/46（含「图真的变了（前后文本 + sha）」「会话动作一字节没动」
  「这一帧 IK 关着 ⇒ 点名拒绝」「`--goal` 被拒」「文件类 flag / `--frames` 被拒」「幂等」
  「没有图 / 没有会话 ⇒ 点名拒绝」「`--chain` 三种写法」），且 invoke 的图与 CLI 的图**逐字节相同**。

## 登记（**没有**做、也不掩盖）

* **miku 上的折叠缺陷是票 41 的领地**：只带腿链的图 + `那份第三方动作见证` ⇒ rc=1（控制组未编辑也红，设计轮
  实测）；本轮实测：完整派生图 + 本仓库动作 + **帧 20** 接管 ⇒ 自检 1.17e-04 红在 `左足D`/`左ひざD`
  （**同一条链在帧 0 上是绿的 3.58e-06**）；尾链「产物 vs 会话 = 0.182」（设计轮）。
  ⇒ 本票判据跑在**能出产物**的链（`single-leg-ik`）上；**没有**为了变绿去动 `collapse_operator.cpp`
  的解算或放宽它的自检容差。
* **图的撤销载荷**：ADR-0011 的补记要求「一次抓取 = 一个事务（Motion 一条键 + 图一条标记）」，
  而 `EditJournal` 的载荷类型 `BoneKeyEditRecord` 只有键编辑，**装不下**一条图的标记 ⇒ 事务怎么记
  是**票 17** 的输入（本票只保证：图的写点只有算子核心一处）。
* **`scene_edit_digest` 纳入图**：那一份在 `src/gui/timeline.cpp`（票 17 的地盘），**本轮没碰**；
  图的字节的唯一生产者是既有的 `ik_constraint_graph_to_text()`（GUI 直接哈希它即可，含「票 15 记录的
  摘要数值要显式更新」那一条）。
* **没证到**：一条 enabled 的 IK **迭代数为 0** 的模型（派生会点名拒绝，但没有资产能证明这条路径）；
  `.ikgraph` 的名字字段含 `=`/换行时的行为（`valid_single_line` 是**死代码**、写侧并不校验 ——
  既有缺口，与本票无关，登记在此）；miku 帧 20 那条红**没有**用 `<output>.partial` 里的产物继续查
  （`collapse` 拒绝时把 `.partial` 删了，源码级反证要另开一条路）。

## 反证（先红 → 修好 → 转绿；每个判据都点出**它自己在哪一条上红**）

三处**源码级**注入（每处都先回答「这个改动真的会让被判定的那个数变吗」），一次重建一起跑，
原始输出在 `build/tmp40/logs/injection-red.log`：

| 注入 | 红在哪条（点名） | 原始行 |
|---|---|---|
| `ik_derive.cpp`：`goal_bone = end_bone`（目标骨错） | `test_40_ik_graph_from_model`：`goal_bone` 对不上 PMX 的 IK 骨（`AssertionError: '148' != '6'` / `'3' != '5'`） | `injection-red.log:59/75` |
| 同上（连带） | 自检算子：`chain token '左足ＩＫ' resolves to a constraint`、`★ the graph text really changed`、`★ the invoke graph == the execute graph, byte for byte` | `injection-red.log` 的 `check: FAIL` 行 |
| `motion_sampler.cpp`：`ik_switch_on` 恒 true | 自检算子：`the refusal names the IK bone, the frame, the switch state and that nothing was written` | `injection-red.log:124/194` |
| `ik_takeover_operator.cpp`：`--goal` 的拒绝短路 | 自检算子：`the interactive entry REFUSES --goal` + `the refusal says where the goal point actually lives`；`build/tmp40/logs/injection3-red.log`（2 个用例红） | `injection3-red.log` |

每一处注入之后都**还原 + `touch` + 重建**（`build/tmp40/logs/restore-build.log`），再跑同一条用例 ⇒
`Ran 17 tests ... OK`（`build/tmp40/logs/restored-green.log`）；最终全量（带 Qt）：
`Ran 1078 tests ... OK` / `[SKIP-CENSUS] 跳过 0 条`（`build/tmp40/fulltest-3.log`）。

> 口径提醒：`injection-red.log` 里 `chain token ...` 与 `★ the graph text really changed` 这两条是
> **同一处注入（目标骨错）**的连带红 —— 它让链解析先失败、于是接管标记根本没发生。
> 它们不是两条独立的牙。


## ★ tech lead 记账：设计轮的判据清单 **J1..J6**（原先只活在一条消息里 ⇒ 落到票面）★

（2026-09-29；执行者的实现轮问起"J1/J2/J5 的字面定义在哪" —— 它问得对：**清单只出现在设计轮发给我的一条消息里**，仓库里没有。现在落盘。）

| # | 判什么 | 独立生产者（**不是实现自述**） | 会失败的路 |
|---|---|---|---|
| **J1** | 抓 IK 骨的 **translate** 手柄 ⇒ 该帧真的被接管（目标点跟着走） | 会话自报的 `amount` vs 那根骨**世界矩阵**的变化（两个量都进 dump） | `$MMDM_GIZMO_FLIP_AXIS`（票 16 既有） |
| **J2** | **IK 关着的帧必须点名** | **上传字节的 sha256**（viewport 装配，不是会话自述）：`upload_changed==false` **且** `edit.wrote_edit==true` 同时成立 | 把那行点名删掉 ⇒ 红 |
| **J3** | 链节骨 + IK-on ⇒ **算子拒绝、GUI 只转达** | 算子核心的文本 + `edit_before==edit_after` | ★ **票 37 已交付**（三条用例）⇒ GUI 侧**不用重新实现**，只在文档里点名 |
| **J4a** | **目标点真的被接管**：产物字节里该 IK **整段 off** + 链节轨**稠密** | **独立解析器**读产物 IK 段 + `collapse.pmx_ik.whole_motion` 的点名 | `--pmx_ik_fold off` |
| **J4b** | **两个生产者比同一个点**：会话（求值器 + 模型自带 IK）在编辑帧的末端世界位置 vs 产物（纯 FK 重放）的同一根骨 | 两个出口（`dump_bones` 产物 + 会话 dump） | `--initial cleared`；★ **只在"目标真的被移动过"的那一帧上有牙**（票 41 实测：帧 20 红 / 帧 0 绿） |
| **J4c** | 目标到达（产物里 `|末端 − IK 骨|`） | 目标点取**产物里那根骨的位置** | ★ **两边比**（票 41 的更正：单向 `≤` 两个方向都反了） |
| **J5** | **图的写入也走算子** | 注入 `$MMDM_TAKEOVER_BYPASS=direct-write`（照 `$MMDM_EDIT_BYPASS` 的形状） | ★ **注入必须先证明"注入真的改了图"**（图文本 sha 变了），否则是**空反证**；票 17 已把图纳入 `edit_digest()` ⇒ 这一格现在有牙 |
| **J6** | **只标了我点的那一帧** | 产物 == 源文件（除那一帧外逐字节；`collapse.baseline` + diff 全在链节轨） | 标记改成整段（`--frames all`）⇒ 红（那是另一条语义） |

★ **两条"会被误当判据"的路**（设计轮发现，必须记住）：
1. `collapse.selfcheck` 比的是「产物 vs **求解器的答案**」，**看不见**「求解器 vs 会话给你看的姿势」—— 那 7.65e-05 正好落在它 1e-4 容差**之内**（票 41 已把这条链修好，但**判据不许建在它上面**）；
2. `kind=changed` 是**记录级**的（同值不同值都印它）⇒ **按字节判，不按 `kind`**（票 32 的常备清单：`same=`、`operator_found` 同理不许读）。


## tech lead 裁决（2026-09-29，gui 实现轮提问）：**图的「恢复」必须也走算子（②）**

执行者查明的互斥：现有 invoke 算子只有 4 个（`motion_set_key`/`motion_delete_key`/`motion_restore_record`/`ik_takeover`），而 `ik_takeover` 的 invoke **只会标记**（单调：有则更新、无则插入），**没有 unmark / 恢复整幅图**；
⇒「一次抓取 = 一个事务（键 + 图）⇒ 撤销两处都回退」这条，图的回退在现有算子面里**无路可走**（去掉标记 = 写 `graph.takeover` = 绕过算子）。

**裁决 ②**：放开 `src/eval/ik_takeover_operator.cpp` + `src/operators/interaction_context.h`（**只许新增一格借用视图**）—— `ik_takeover` 的 invoke 增加"按记录恢复"的分支，**unmark/恢复与标记共用同一个核心**（规则仍只有一份）；J5 从此**覆盖两个方向**（且两个方向都要先证明"注入真的改了图"）。

**理由（一条）**：对键那一半，票 17 的裁决是"恢复 = 新算子动词、不许放宽唯一写回点"，因为「**变了 ⇒ 算子真的跑过**」**承重**（票 33 靠它抓出直接写；票 40 发现它看不见图；票 17 **把图纳入 digest 就是为了让它看得到图**）。
若图的恢复绕过算子，这条不变量就会**恰好在它刚被扩展好的地方留一个洞** —— 同一个状态、两个写者。

**③（GUI-only 算子）否**：破 ADR-0007「GUI 与 Python 是同一批算子的两个前端」。
**边界**：仍不许碰其它 `src/eval/**`（尤其 `collapse_operator.cpp`）、`assets/**`、`docs/adr/**`、`tests/run_all.py`；**> ~50 行或要碰求值器 ⇒ 停下报我**。

---

# GUI 实现轮（t40g，分支 `impl/t40-ik-channel-gui»）

**范围**：`src/gui/**»、`src/operators/interaction_context.h»（加一个 graph delta 的 variant + 一格恢复载荷）、
`src/eval/ik_takeover_operator.cpp»（tech lead 的裁决 ②：图的恢复也必须走算子）、`tests/test_40_ik_grab_gui.py»（新）、
`docs/build/qt-gui.md»（§23 追加）、本票面。**没碰**：其它 `src/eval/**»（尤其 `collapse_operator.cpp»）、
`assets/**»、`docs/adr/**»、`AGENTS.md»、`tests/run_all.py»、`tests/test_run_all_stale_guard.py»、
`tests/ground_truth.py»、`tests/oracle_common.py»、**已有的用例**。

## 落了什么

1. **图由会话持有**（ADR-0011 的补记）：`gui/timeline.h» 的 `TimelineSession::ik_graph_»（与 Scene 同级、
   不进 Scene、不进编辑请求）。入口 `--ik-graph <file.ikgraph>»（`--gizmo-dump» 与 `--timeline-dump» 都认；
   装载时走**唯一解析器** + 与模型对账，对不上就开不了会话）；**产物出口** `--ik-graph-out <file>»
   （宿主保存，与"算子的 invoke 不写文件"同一条口径）。
2. **摘要里图那一格被真的填上**（票 17 留下的空位）：没有图 ⇒ 点名的 `graph=absent»；有图 ⇒
   `graph=<sha256>»（唯一序列化器写出来那份文本的 sha256）。那个 `set_edit_graph_sha256()» **删掉了**
   —— 图是会话持有的对象，那一格**现读**它（塞进来的 hex 是第二份真值）。
   ★ **票 15 那一行字面值重记一次**（我报给你记账；原始输出 `build/tmp40g/logs/digest-values.log»）：
   * 没有图：`b3bc7377070c74919db1ca6ffff8eb0b04842af09e4692a7a80b1b23b13190e6»（`graph=absent»，**没变**）；
   * 有图（派生图 `dc2fedfd...»）：`ebf66548989d6d226374f501e2e6bb4b23f7357d42900553c46e4b164d6e2509»。
3. **一次手势两处状态变化 + 一个事务**：抓 IK 骨的**平移**手柄（或 `setkey» 那根骨）⇒ 键（算子
   `motion_set_key»）+ 图里一条标记（算子 `ik_takeover» 的交互入口）进**同一条**撤销条目。
   哪些算"接管"只有一份判定：**BoneIk**（`Bone::ik.enabled»）+ **`motion_sampler.h» 的 `ik_switch_on»**
   （票 37/40 导出的唯一实现）+ 算子的 `ik_takeover_resolve_subject»（哪条链）。目标点**不进通道**。
4. **点名拒绝**（不许静默）：① 这一帧这条 IK **关着** ⇒ 点名（有图时直接用算子那句
   `ik_takeover_ik_off_message»，**GUI 只转达**；没有图时一句同形的点名）+ **什么都没写**；
   ② 抓 IK 骨的**旋转**手柄 ⇒ 点名 + 什么都没写（MMD 的 IK 由目标点位置驱动 ⇒ 转了链不动）；
   ③ 链节骨 + IK-on 仍由票 37 的算子拒绝、GUI 只转达（**没有重新实现**）。
5. **撤销两处都回退、都经算子**：键走 `motion_restore_record»，图走 `ik_takeover» 的**按记录恢复**分支
   （裁决 ②）。恢复的载荷是**整幅图的文本**（记录字节；算子逐字节重建，重建不出就拒绝、一个字节都不写）；
   恢复**不记** delta（栈动的是游标 —— 票 17 的裁决）。`refresh_after_edit()» 按票 17 的形状**一次**
   （每条事务一行"编辑之后重算动作范围"）。
6. **`EditDelta» 加了一个 variant**（`IkTakeover»：模型/帧/链/标记前后 + **两份整图文本**），
   `EditJournal::record()» 的签名一个字没改；`undo.cpp» 的 `edit_delta_text» 覆盖它的**每一格**
   （两份文本按长度 + sha256 印，与两个原字节向量同一个口径）。
7. **J5 的两个方向都覆盖**：`$MMDM_TAKEOVER_BYPASS» = `direct-write»（两个方向）/ `-mark» / `-restore»。
   分方向那个取值是**必须**的：图的 delta 是**算子**记的（绕过算子 ⇒ 那条 delta 不存在 ⇒ 撤销不知道图变过）。

## 判据（`tests/test_40_ik_grab_gui.py»，**12 条**，全绿）

J1（amount vs 骨世界矩阵：`0.500129879» vs `0.500129823»，差 **5.6e-08**；会话那份图与 CLI 在同一张图上做的
**逐字节相同**，687 字节）、J2（帧 12 上点名 + 什么都没写；鼠标那条路同样点名）、旋转手柄点名、
J5 两个方向（各自**先证明注入真的改了图**）、J6（会话标 `[20]»；控制组 `--frames all» 标 31 帧）、
J7/J8（一条条目**两条** delta；撤销后摘要/产品/图都回去，产品 == **源文件** 569 字节
sha256 `b8232d8c...»；"编辑之后重算动作范围"**恰好 2 行**）、真资产 miku（10 条约束；会话的图 == CLI 的图
逐字节；撤销回到派生图逐字节）。

## 反证（先红 → 还原 + touch + 重建 → 绿；原始输出在 `build/tmp40g/logs/»）

| 注入 | 红在哪条（点名） | 备注 |
|---|---|---|
| 运行时 `$MMDM_TAKEOVER_BYPASS=direct-write»（标记方向） | `test_J5_mark_direction...» | rc=1；图 `dc2fedfd... → 7ca2814d...»（**真的改了**）；`status=bypassed» |
| 运行时 `...=direct-write-restore»（恢复方向） | `test_J5_restore_direction...» | rc=1；图 `7ca2814d... → dc2fedfd...»；撤销被拒（`bypassed»）；控制组绿 |
| 源码级 ① `release()» 把交出去的平移放大 1.5 倍 | `test_J1_grab_translate...»（**只有它一条**红） | 位移 `0.781748893» vs amount `0.500129879» |
| 源码级 ② 删掉 setkey 那条路的"IK 关着"点名 | `test_J2_ik_off_frame...»（**只有它一条**红） | 静默形状原样复现：`upload_changed=false»（指纹 `43571fc2...»，与设计轮 `grab12.json» 逐位相同）+ `edit.status=ok/wrote_edit=true» |

还原之后 `Ran 12 tests ... OK»（`gui-test-green-after-injections.log»）；受影响的既有 GUI 用例
（15/16/17/18/19/33/34/36/40 那几套 + 13/14/28）**全部重跑绿**（`build/tmp40g/logs/targeted-*.log»）。

## 登记（**没做**、不掩盖）

* **折叠那条链本轮没有重测**：miku 上的折叠缺陷是票 41 的领地（J4a/J4b/J4c 在 eval 那一半的
  `tests/test_40_ik_derive_fold.py» 里已有）；本轮交付的是**通道**。
* **「没有图」时的语义是有意的**：没有 `--ik-graph» 的会话里没有"接管"这件事（只写键 + 一行 INFO 说清），
  而"IK 关着的帧"那条点名**与图无关**（模型的事实）。
* **「keypose」不触发接管**（它的本义是"把这一帧看见的姿态写成键"，按定义不改姿势）；"键入手势"指
  **写 IK 骨自己的平移键**那条路（`setkey» / 抓平移手柄）。
* **载荷大小**：一条图 delta 扛两份 10 KB 级的整图文本（miku 的图 10,668 字节）—— 与键 delta 的 64 字节
  不在一个档次上，如实登记（恢复要**逐字节**回到记录里那份图像，差分化恢复会在槽位/顺序上悄悄漂）。
* **没证到**：真窗口（`--gizmo-window»）上的这条手势（RHI 只有真窗口能建；判据全在 `--gizmo-dump» 那条
  数据路径上，与票 18 同一条口径）；工程文件（票 20）里那个不透明 blob 的往返。
* **一处口径差异（如实登记）**：产品字节那一半，图那一半的"产物"= 会话那份图的**文本**（宿主保存，
  与键那一半"会话自己编的 VMD 字节"同一条口径：产物是宿主的）；两条入口的「GUI == CLI」对账因此分两条：
  键比 VMD 字节（票 33）、图比 .ikgraph 字节（本轮的 J1 行）。
