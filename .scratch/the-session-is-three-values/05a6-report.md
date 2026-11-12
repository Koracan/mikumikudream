# 05a6 报告：账那一族（存储的账与它的预算）

分支 `stageii/05a6-the-ledger`，基线 `951f7380`（`operators_next: the render device answer keeps its closing brace`，即 main 顶端）。旧树一个字节没动。

四条射程里两条落地（`derived_store`、`derived_store_budget`），两条没写、并说清缺的是哪一格、由哪张票关（`reset_physics`、`world_diagnostics`）。理由在第五节，这一条与派票时的前提不一致，请先看那一节。

## 一、注册了哪两条，写面与纯度怎么自证

签名（`src/operators_next/the_ledger_family.cpp`，四个形参、没有第五个）：

```cpp
AnswerNothing the_account_of_the_store(const Params &, const EditData &, const session::View &, const session::EditStack &);
AnswerNothing the_cap_of_the_store(const Params &params, const EditData &, const session::View &, const session::EditStack &);
```

| 算子 | 可见性 | 答案形状 | 参数 |
| --- | --- | --- | --- |
| `derived_store` | Internal | `Text`（与旧声明同形） | 无 |
| `derived_store_budget` | Internal | `Text` | `bytes`（可省；省了就是读） |

注册在 `register_the_ledger_family()`（:127），两条各一次 `a_ledger_reading` + `add_operator`。写面与纯度是编译期自证（`the_ledger_family.cpp:113-116`）：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_account_of_the_store)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_cap_of_the_store)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_account_of_the_store)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cap_of_the_store)>);
```

第二条写面自证与第四条纯度自证是同一条主张的两面：改预算这笔**写**不改三份值、也不碰 `State`（第三节）。两条都真跑过，输出见第八节第 8 条。

注册钩子今天没有调用者，与 `register_the_state_family()`/`register_the_digest_family()` 同命：装表那一段是前端搬过来那一票的事。

## 二、存储的账：哪几格、各占多少

存储的格子今天有五格能被称：`profile`、`timeline_end`、`frames`、`product_evidence`、`state`。尺子只有一处（`derived_store.cpp:75-145`），`the_account()` 把它排成五行，`held_bytes()` 就是这五行之和：

```cpp
//   derived_store.h:117
std::array<CellAccount, kDerivedCellCount> the_account() const;
//   derived_store.h:120
long long held_bytes() const;
```

行序就是 `settle` 的丢弃序，于是"这份存储花了多少"与"预算先丢哪一格"读的是同一处。答案的文本（`the_ledger_text`）：

```json
{"version":4,
 "budget_bytes":268435456,
 "held_bytes":317,
 "held":{"profile":120,"timeline_end":36,"frames":0,"product_evidence":0,"state":161},
 "dropped":{"profile":0,"timeline_end":0,"frames":0,"product_evidence":0,"state":0},
 "frames_held":0,"evidence_slots":0,"states_computed":1}
```

- `version`：`4`。旧树那一份读数是第 3 版（五类：装配 / 行模型与摘要 / 帧与记名 / 解析过的图 / 世界与快照），这一版换成了存储自己的五格，于是号要往前走一格：体现在这**一处**，不在别处。
- `held` / `dropped` 是同一批名字读两遍：每一格此刻占多少、被预算丢过几格。
- `states_computed` 是 `StateSnapshot::changes`。那一格在 05a2 搬过来之后**没有读者**（旧树里由诊断读数回答），这一票给它接上：只有真重算一次才长。
- 解析过的资产不是这里的一行：它是资产缓存自己的账（`session::asset_bytes`），旧树那一份读数里也从来没有过"资产"这一类；它也没有可被预算丢掉的门（丢不掉的东西不该由预算称）。日志行把这一句说出来，不留在人脑子里。

## 三、预算住在谁身上（判据："这个动作改的东西属于谁"）

预算在存储身上，两格（`derived_store.h:126-127`）：

```cpp
    long long budget_bytes = kDefaultDerivedBudgetBytes;
    DroppedCells dropped;
```

**判断：`derived_store_budget` 收四个形参，不要 `State &`。** 理由按判据说，不按"它是不是写"说：这笔调用改的是存储的上限，而存储是这一层自己按层内取用点（`the_derived_store()`）拿到的对象；`State` 装的是"跨调用、且不属于任何一台机器"的那三格（存盘点、工程路径、导出表），上限不在其中。给这一刻加 `State &`，等于说"这笔调用写这一层的状态对象"——它不写。四形参才是诚实的签名，第二条 `static_assert` 就是这句话的钉子。

代价如实记：`writes_of` 说"它不写三份值"，而它确实改了一格进程内的存储。这与每一条读数都做的事同形（读数都在填存储的缓存），区别只是它改的是"丢多少"而不是"算什么"。预算的改动在这一次调用的作用域收尾时生效——`settle()` 只有门一个主人（`the_door.cpp:129`），这一票不给它加第二个。答案带的是"调用的那一刻"的账，日志行说清"收尾时按新上限结算"。

读/改同一支：`bytes` 省掉就是读（上限不动，日志行说"这一笔没动什么"），给了就是把上限说成那个数。0 与负数按名字拒绝，非整数由门拒（`invalid-params`）。上限是上限，不是变化量。

## 四、`settle` 现在丢哪几档

`derived_store.cpp:163-192`，顺序与 `the_account()` 的行序同一处：

| 档 | 丢一格是什么 | 计数器 |
| --- | --- | --- |
| 1 | 解析过的档位（`profile = ProfileSlot{}`） | `dropped.profile` |
| 2 | 时间轴末尾那一格（`timeline_end = TimelineEndSlot{}`） | `dropped.timeline_end` |
| 3 | 帧记事本，从最早的帧丢起，一帧一删 | `dropped.frames` |
| 4 | 产物证据，按模型一格 | `dropped.product_evidence` |

不丢的两格：状态快照（下一次调用就问它）、解析过的资产（它没有自己的丢弃门）。

与 05a4 交过来的那一版有两处不同，都是为了"账说多少就是多少"：

1. 前一版丢档位与末尾只把 `holds` 置假，载荷（`PhysicsProfile` 那几串、末尾那 36 字节）仍住在存储里，账却已经报 0——一份说了谎的账。现在整格换掉，账上走的字节真的还回去了。
2. 产物证据只称"握着"的槽（前版把所有槽的 `sizeof` 都算上，没握东西的槽也占着账）。

尺子的口径照仓库原有那一份（`session/derived_bytes.h` 的头注释）：容器算元素数乘元素大小，字符串算自己的字节，**格子的头不在账上**——账记的是内容，不是装着内容的那个对象。所以 `held_bytes()` 不再把 `sizeof(DerivedStore)` 加进去（前一版加了），`state` 那一格从前一版只称两串改成称 `AppState` 的每一格（16 串、5 组串、2 组整数）。

## 五、`reset_physics` 与 `world_diagnostics`：没写，缺的是同一格

**派票那句前提与树上的事实不一致，先说这条**：世界今天**不在**新树的派生存储里。05a1 搬进 `operators_next/derived_store.h` 的第一格是状态快照，不是世界；新树的 `DerivedStore` 从头到尾没有世界那一格（`git grep -n 'PhysicsStepper\|WorldKey\|world_ledger' -- src/operators_next src/host_next src/session_next` 零匹配）。世界还在旧树的 `session::DerivedStore` 里（`src/session/derived_store.h:30` 的 `WorldResource`、`:40` 的 `WorldLedger`），由时间线机器（`src/session/timeline*.cpp`、`TimelineSession::the_world()/world_ledger()/world_readings()/reset_physics()`）持有与推进。

于是这两条今天都答不了，缺的是同一格：**世界自己**——一台建在 `WorldKey` 上的 `PhysicsStepper`、它自报的 `PhysicsWorldReadings`（重建次数、步数、帧号、求值次数）、以及那本 `WorldLedger`（快照恢复、重放帧数、这一次命中没有、走了几步、花了多久）。这一格由**票 09a（时间线机器）**关：世界是那台机器的活状态，按"机器各有自己的工作状态、不进 `State`"那条裁决，它随机器进新层。

- `world_diagnostics`：七格全是那一格自己的账（`world_builds` / `snapshot_restores` / `replayed_frames` / `hit` / `substeps` / `steps` / `elapsed_ms`），没有一格能由三份值算出来。今天写它只能写一条永远拒答的产品范围，硬规矩禁止，所以不写。
- `reset_physics`：它的主语就是世界（"丢掉世界的历史、在会话站着的那一帧重新播种，然后接着走"）。没有世界就没有可失效的那一格；而给存储加一格没人写的世界（唯一写者要等 09a）就是死格，与新树"没有写者的槽不留"同一条。它也不是靠 `State` 或三份值就能答的：旧实现要 `evaluator_`、`the_world()`、`apply_seed_preroll(the_start_point_of_the_preview())`、重放那一段（`src/session/timeline_world.cpp:301` 起），全在机器上。

两条都没有在注册表里留名字、也没有留"暂不支持"的分支：等 09a 把世界那一格交出来，它们就是"读那一格的账"与"把那一格置为不成立"两句，形状与本票这两条同族。

## 六、热文件：一个字节没动

`the_values.*` 与 `the_reading_text.*` 这一票没有改（`git diff --stat 951f7380 -- src/operators_next/the_values.h src/operators_next/the_values.cpp src/operators_next/the_reading_text.h src/operators_next/the_reading_text.cpp` 零行）。本族的答案文本只有本族一个读者（两条算子同一份 text），所以它住在 `the_ledger_family.cpp` 自己的匿名名字空间里，没有往热文件里加引用点——兄弟票正在那两份文件上工作，少一处引用就少一处冲突。

## 七、注释逐处理由

新写的每一处注释都是"代码自己看不出为什么必须这样"，一条一句：

| 处 | 为什么非写不可 |
| --- | --- |
| `derived_store.h:32-34`（改了一句） | 上限这一格的主人是谁：它属于存储；"搬动它的读数"指到本票 |
| `derived_store.h:37` | 5 这个数是账的行数，两处用到（数组界与行数），不是魔数 |
| `derived_store.h:98-99` | 计数器为什么按格分：一句"丢过什么"要答得出来 |
| `derived_store.h:106-107` | 一行的三格各是什么（名字、此刻的字节、丢过几次） |
| `derived_store.h:114-116` | 行序就是丢弃序；资产不在这里的理由（没有可被丢掉的门） |
| `derived_store.h:118-119` | 尺子的口径：容器算元素、字符串算自己、空格子算零 |
| `derived_store.cpp:75-77` | 同上，并说清"格子的头不在账上"这条口径的理由 |
| `derived_store.cpp:126-127` | 状态快照为什么整份称，而不是只称两格 |
| `the_ledger_family.cpp:17-18` | 版本号为什么要动（两版之间格子集合不同） |
| `the_ledger_family.cpp:21-22` | 文本的形状：一批名字读两遍 + 三个计数 |
| `the_ledger_family.cpp:39` | 那一句话说什么 |
| `the_ledger_family.cpp:54-55` | 这条读数的答案为什么是"缓存的账"而不是会话的格 |
| `the_ledger_family.cpp:67-70` | 第三节那个判断：改写存储的一笔为什么仍是四形参（这一票要写下来的那句） |
| `the_ledger_family.cpp:109-111` | 那两行 `static_assert` 是自证，不是装饰 |

## 八、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0（含 `shadow_tree_runs`）。警告两条，都不是这一票的：Qt 私有模块那条 CMake 警告；`tests/the_shadow_tree_runs.cpp(46,13): warning: enumeration value 'RenderDevice' not handled`（`git log -1 -S RenderDevice -- src/operators_next/the_answer.h` = `7c942f0b`，05b 带来的，那一份文件本票不许改） |
| 2 | `mise run lint` | exit 0 |
| 3 | 注册与自证 | 见第一节：`the_ledger_family.cpp:127` 两条注册，`:113-116` 四条 `static_assert` |
| 4 | 预算的读写落在谁身上 | `derived_store.h:126-127`（`budget_bytes`、`dropped` 都在存储上）；`settle` 的四档见第四节 |
| 5 | 旧树零改动 | `git diff --numstat 951f7380 -- src/session src/gui src/cli src/operators src/core src/control tests \| wc -l` = `0`（`--stat` 同样零行） |
| 6 | 产品侧不变 | `./build/mmdm.exe --api-json` 的 `operators` 仍 **73** 条（`schema` 仍是 `mmdm.api/26`）；`ninja -t commands mmdm.exe` 的链接行里 `next` 零匹配，新层不在产品的链接闭包里，这一票在结构上碰不到产品字节。两个 exe：`build/mmdm.exe` `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859`、`build/mmdm_gui.exe` `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`（这份 worktree 的第一趟构建就是在基线源码上做的，之后没有再重链过这两支） |
| 7 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`stale=no`、`exe-sha256=bea4586b…`；两趟：提交前 `build/test-results/20261112T155102Z-fast-j4.txt`（`dirty=yes`），提交后（pre-commit 的格式化把 `derived_store.cpp` 与 `the_ledger_family.cpp` 各重排了几行，重编后又跑了一趟）`build/test-results/20261112T155526Z-fast-j4.txt`（`dirty=no`）；两趟同一条 exe、同一组读数；**红模块名清单：无** |
| 8 | 两条真跑一次 | 临时目标（跑完已删，源码与输出留在 `build/tmp/05a6/`，未入库）。空存储：`held_bytes=0`，五行全 0。跑过一次 `state` 之后：`held_bytes=317`，`{"profile":120,"timeline_end":36,"frames":0,"product_evidence":0,"state":161}`、`states_computed=1`。`derived_store_budget`（不写 `bytes`）：上限仍是 268435456、日志行说"这一笔没动什么"。`bytes=0` 与 `bytes=-5` 按名字拒；`bytes=12abc` 由门拒（`invalid-params`）。`bytes=1`：答案里 `budget_bytes` 已是 1；作用域收尾后 `held_bytes=161`、`dropped={"profile":1,"timeline_end":1,"frames":2,"product_evidence":0}`，帧记事本两格真的没了；`bytes=268435456` 把上限说回去，答案的 `budget_bytes` 跟着回默认值 |
| 9 | `build/shadow_tree_runs.exe` | exit 0，13 步、0 失败。那一支称存储的两步：收尾前 `held_bytes=669 budget_bytes=317 frames=2`，收尾后 `held_bytes=161 budget_bytes=317 frames=0`（档位与末尾两格被丢掉后已经低于上限的过程，仍旧把帧记事本丢空——它判的两句仍然绿） |

## 九、与派票前提的分歧（要技看的两条）

1. **世界不在新树的存储里**，所以 `reset_physics` 与 `world_diagnostics` 两条都不在本票。缺的那一格叫世界，由 09a 关（第五节）。若要让它们早一点落地，那要先决定"世界这一格以什么形状进新树的存储"，而那是 09a 的形状，不是账能替它定的。
2. **`derived_store_budget` 的 `bytes` 从必填改成可省**（省了就是读上限）。旧产品那一支必填，产品条数与形状不受影响（新层还没进产品）。若你要求与旧声明一模一样，把 `required` 改回 `true` 是一行。

## 十、下一票从这里接

- 09a 把世界那一格搬进 `DerivedStore` 之后：`world_diagnostics` 就是读那一格的 `PhysicsWorldReadings` + `WorldLedger`（七格照旧，用 `json::integer`/`json::number` 拼，与旧树那条同形）；`reset_physics` 就是把那一格换掉（`world = WorldSlot{}` 一类），账上多一行 `world`，`settle` 里它排在最后并且永远不动它（它的主人是它自己的键，不是预算）。两条都属于本族，形状照 `a_ledger_reading` 写，签名字段不用加。
- 装配、行模型、解析过的图那几格搬进来时，`the_account()` 加行、`kDerivedCellCount` 加一、`version` 加一，三处同一笔改动。
- 寄存器装表那一段（前端那一票）要调 `register_the_ledger_family()`。
