# 04: 派生的键：帧缓存按内容键，收尾那一刀消失

**What to build:** 派生存储进场，由宿主唯一持有一份、随每次调用传进来；帧缓存与求值的键换成内容键；脚本作用域收尾那一次补刷新删除。作者在脚本里直接写一个键、紧接着取图，拿到的是写后的样子。

**Blocked by:** 03

**Status:** resolved

- [x] 脚本里直接写一个键之后立刻取图，与走写门之后取图逐字节相同
- [x] 同一个键问两次，答案逐字节相同；跨调用也相同
- [x] 作用域收尾不再改任何东西
- [x] 写门的签名里没有派生存储；查询只收 const 输入加存储
- [x] 派生存储不被两份输入持有，也不被它们可达
- [x] 存储有字节预算，超出按可重算性淘汰
- [x] 一条 `motion_delete_key` 的口端到端成本与整份动作的键数无关（今天实测：26.7 万键的动作上每次 6.15 ms，其中 5.47 ms 是每次重建整份动作的键索引——逐轨复制帧号加排序，成本随键数线性长）
- [x] 一条删键之后 `row_model` 与 `evidence` 立刻是删后的样子（今天它们跟撤销走、不跟删除走）

## Comments

实测（票 02 的 B1 期间）：同一个进程里 `mmdm.invoke_operator("motion_set_key")` 之后，`content_digest`（`frame` 与 `edit_data` 两个 scope）与 `dump_bones` 一格都不动——写确实落了（`undo_depth` 走、delta 记了、新进程看得见），只是派生读数按一个这条写点没有抬的号在命中。这条就是本票要消灭的症状本身：判据不许在同一进程里取「写完立刻读」，否则它读的是旧号；作用域收尾那一次补刷新删掉之后它才会自然消失。

落地：`da250cab`（`mig/core`，快档 `cases=1428 passed=1422 failed=0 skip=6`）。

读数（外部稠密第三方动作，约 30 MB，267,007 个骨键，105 条骨轨）：
- 两万次删一个键：改前 11.88 s / 中位 0.5382 ms，改后 11.65 s / 0.5478 ms。票面那 6.15 ms 今天量不到——它的 5.47 ms 就是作用域收尾那一次对 267k 键走两遍的走查，那一族整条删了（不是变快）。
- 键数与成本：105 轨下 1,000 键 0.4459 ms、267,007 键 0.5478 ms（键数 267 倍只多 0.09 ms，且与改前同量级）；轴是轨数（206 轨 0.65 ms）。
- 删完立刻读：改前 `frame` 摘要与 `dump_bones` 不动（旧字节），改后逐字节是新字节，且与另起进程读到的那一枚相同。

新器械 `test_416`（5 案）能红：把 `seek_world` 早退的键换成版本号 → 红；再把 `frame_state` 那一格也换掉 → 红成票面症状逐字。

欠一条：派生存储没有字节预算与淘汰（按可重算性排序）。那是独立一刀，已开票 17。ADR 0049 的措辞按落地形状改了一格（会话持 const 引用，输入够不到它、写门不收它）。

### 核（结账，`mig/audit`，快档 `cases=1468 passed=1468 failed=0 skip=0`）

八条逐条。跑得出来的贴读数，跑不出来的贴 `grep` 与行号。器械 `test_416`（5 案）、`test_417`（7 案）、`test_419`（9 案）与今天补的 `test_423`（4 案）都在这一次快档里绿，上面的欠条由票 17 还上（见第 6 条）。

1. 成立——`da250cab`。今天写入只有一条路（`Session::take_the_edit` 是编辑落地的唯一一处，`src/operators/interaction_context.h:94-97`；门见 `src/core/edit_data_write.h:12-17`），所以"脚本里直接写"与"走写门"不是两条路，这一条判的是同一条路的两头：同一条脚本里写完立刻取，与这一次调用收尾之后另一次调用取。五格逐字节相同：`edit_data 91867d9eafc67389`、`frame db8b1049a5834c49`、`viewport_batch fcbba407529ac4ad`、`dump_bones d73baafa2912c202`、`evidence.product_sha256 07c969c25de2cc73`；写前 `frame bc9f6e5669644a24`。`test_416` 的 A 行：`rest=bc9f6e5669644a24 written=6c9fd59f1cdd899b deleted=bc9f6e5669644a24`。
2. 成立——`da250cab`。同一个键在一条脚本里问两次，五格逐字节相同（`test_416` 的写后一问与再问一格不差）；跨调用也相同（收尾之后那次调用读到的就是第 1 条那五格）。
3. 成立——`da250cab`。代码里收尾没有留下写：`OperatorDoor::shut_the_scope` 只弹表面与作用域号，"收尾不改任何东西"写在 `src/operators/registry.cpp:606`；`OperatorScopeReport` 只剩计数与"这一段写过没有"（`src/operators/registry.h:383-394`）；唯一的监听者是窗口，收尾只做 `forget_the_inner_answer()` 与 `refresh_the_widgets()`（`src/gui/the_catch_up_seam.cpp:78-86`），后者发的全是只读读数（同文件 `96-99`）。读数：一条只读脚本收尾前后 `frame` 摘要两次都是 `bc9f6e5669644a24`；收尾之后那一格没有谁重算（这一跑的工程没有物理档，`world_diagnostics.rebuilds` 全程 0）；带物理的那一条读数是 `test_417` 的 A 行——写一根没有刚体挂着的骨，`rebuilds` `2 -> 2`，写那根有刚体的（`rod`）才 `-> 3`，所以从前每次写脚本收尾都付的那一次世界重建不再付。
4. 成立——`da250cab`。写门那一句就写在 `src/core/edit_data_write.h:12-17`；门的签名只有 `(const EditData &old, 一笔, EditDelta *, …)`（同文件 `25-29`、`36-40`、`48-52`），没有存储、没有可写引用、没有会话。查询那一侧：`ReadingContext` 只有 const 编辑数据与解析好的资产（`src/operators/interaction_context.h:102-120`），可写会话只在 `InteractionContext`（同文件 `124-128`）；存储是宿主随会话进来的那一份 `const DerivedStore &`（`src/session/app_session.h:473`、`815`），查询经 `cache()` 取它（同文件 `639`）。ADR 0049 第 9-10 行是同一句话。
5. 成立——`da250cab`。`DerivedStore` 只出现在定义 `src/session/derived_store.h:70`、宿主那一格 `src/control/host.h:89`（唯一持有），以及两处 const 引用（`src/session/app_session.h:815`、`src/session/timeline.h:956`）。`src/core`（编辑数据在这里）与 `src/eval`、`src/operators`、`src/gui` 里 `DerivedStore` 一次都不出现；`edit_data.h`、`edit_values.h`、`view.h`、`model_asset.h` 里没有它的名字，include 它的只有 `app_session.h`、`timeline.h` 与它自己的 `.cpp`。依赖单向：它反过来 include 输入那一侧的头（`derived_store.h:3-8`）。
6. 成立——票 17 落的（`a0d62add`、`39c496e5`，票 17 今天已 `resolved`）。存储自己记账并按可重算性结算：五类各占多少、丢过几格、帧缓存问中几次（`src/session/derived_store.h:41-53`、`57-64`）；`evict_one` 就是那一序（`src/session/derived_store.cpp:185-211`），`settle()` 只在世界之前那四类里走（同文件 `213-229`）；读数入口是 `derived_store` 与 `derived_store_budget` 两条算子（`src/session/derived_store_operator.cpp`）。判据 `test_419`（9 案）判四件：各类分别记账、压上限只丢下一位那一类、压到比世界还小 `held_bytes` 停在世界那一格上且 `rebuilds` 不动、两千次编辑的驻留不超上限。
7. 成立——`da250cab`。旧读数那 5.47 ms 是收尾对 267k 键整份走两遍的走查，那一族整条删了（不是变快）；删键今天是纯函数里的一笔（`write_a_bone_key`，`src/core/edit_data_write.h:25-29`），没有按键数走的走查。今天两次独立跑的读数（`miku.pmx` + `lamb-long.vmd`，物理关；整份动作 15,037 个骨键、83 条带键的骨轨；在同一条轨上 set+delete，只计 `motion_delete_key` 那一次调用）：

| 那条轨上的键 | 中位（第一次跑 / 第二次跑） | 同一份文档里那条 835 键的密轨 |
|---|---|---|
| 400 | 0.7236 / 0.7664 ms | 0.7654 / 0.7833 ms |
| 1,600 | 0.8065 / 0.6795 ms | — / 1.1263 ms |
| 6,400 | 0.8341 / 0.5640 ms | 0.9924 / 1.0758 ms |

键数 16 倍，中位留在 0.56–0.84 ms 这一带，两次跑之间的抖动比键数带来的差别大；与旧读数 6.15 ms 差一个量级。另一组读数说轴不是键数而是"有几份模型"：一份模型 15,037 键 0.8403 ms、两份 30,074 键 1.1064 ms、四份 60,148 键 2.3963 ms（世界重建都是 0）。这一条只有读数，没有判据：成本不进判据。
8. 成立——`da250cab`，今天补的判据 `test_423`（4 案）判它。同一条脚本里一条 `motion_delete_key` 之后立刻读：`row_model` 里那根骨的 `key_frames` 从 `[0]` 回到 `[]`，`evidence` 的 `evidence_bone_keys` 从 1 回到 0、`product_bytes` 从 185 回到 74、`product_sha256` 从 `2d5bf64d40cb64dc` 回到 `be6fb1a367041647`（写前那一份）。三条反证都红并点名：删后的行模型换回写后的 → `rows did not follow the delete`；evidence 换回写后的 → `1 bone key(s) where the same document before the write said 0`；产物换回写后的 → `product bytes did not follow the delete`。

清单：`migration/inputs-checklist.md` 的批 04 那一行勾掉、状态改成"已完成（批 04）"。
