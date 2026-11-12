# 05a6 报告：账那一族（存储的账与它的预算）

分支 `stageii/05a6-the-ledger`，基线 `951f7380`，已并三次 main（`c08224c2` 那次带 05a4 摘要 / 05a5 行模型 / 13 落地收成一个；`92a675fc` 那次带 05a3 骨架一族；`23ca68a1` 那次带 14a 的取名棘轮）。旧树一个字节没动。

四条射程里两条落地（`derived_store`、`derived_store_budget`），两条没写、并说清缺的是哪一格、由哪张票关（第十节）。

顺带把这一票真正的结构收益做了：**尺子从 `derived_store.cpp` 里拆掉，每一格自己报自己的字节数、自己会松手，丢次序成了一份表**（第五节）。下一格（09a 的世界）进来时，`derived_store.cpp` 一个字都不用动。

## 一、注册了哪两条，写面与纯度怎么自证

签名（`src/operators_next/ledger_family.cpp`，四个形参、没有第五个）：

```cpp
AnswerNothing the_account_of_the_store(const Params &, const EditData &, const session::View &, const session::EditStack &);
AnswerNothing the_cap_of_the_store(const Params &params, const EditData &, const session::View &, const session::EditStack &);
```

| 算子 | 可见性 | 答案形状 | 参数 |
| --- | --- | --- | --- |
| `derived_store` | Internal | `Text`（与旧声明同形） | 无 |
| `derived_store_budget` | Internal | `Text` | `bytes`（必填，与旧声明同形） |

注册在 `register_the_ledger_family()`，两条各一次 `a_ledger_reading` + `add_operator`。写面与纯度是编译期自证：

```cpp
static_assert(writes_of_the_implementation<decltype(&the_account_of_the_store)>.empty());
static_assert(writes_of_the_implementation<decltype(&the_cap_of_the_store)>.empty());
static_assert(!touches_the_state_of_the_implementation<decltype(&the_account_of_the_store)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_cap_of_the_store)>);
```

第二与第四条是同一条主张的两面：改预算这笔**写**不改三份值、也不碰 `State`（第三节）。两条都真跑过，见第九节第 8 条。

注册钩子今天没有调用者，与 `register_the_state_family()`/`register_the_rows_family()`/`register_the_rig_family()` 同命：装表那一段是前端搬过来那一票的事。

## 二、存储的账：九格，每一格自己报自己

存储有九格能被称：`profile`、`timeline_end`、`parsed_graphs`、`derived_graphs`、`row_model`、`frames`、`product_evidence`、`rig`、`state`。

**尺子不再是 `derived_store.cpp` 里的一段函数**：每一格在自己的定义旁边带一个 `bytes()`（`derived_store.h`，与格子同一个头），合成容器的那几格带一个"称自己"的小成员（`the_bytes_of_the_frames()` 一类）。`held_bytes()` 现在是一行：

```cpp
    //   The bytes the cells hold: the account's own sum, so a cell is counted in one place only.
    long long held_bytes() const { return the_account().total(); }
```

它把和交给账自己算（`Account::total()` 把那九行加起来）。**没有写成 `profile.bytes() + timeline_end.bytes() + …` 那样的一行加法，是有意的**：那样的加法会把每一格再点名一次，于是"这一格占多少"就有两个来源——正是这一票要拔掉的那颗钉子。现在一格只在 `the_account()` 里出现一次。

答案的文本（`the_ledger_text`）真跑出来长这样（空会话跑过 `state`、`row_model`、`properties` 之后）：

```json
{"version":4,
 "budget_bytes":268435456,
 "held_bytes":553,
 "held":{"profile":120,"timeline_end":36,"parsed_graphs":0,"derived_graphs":0,
         "row_model":236,"frames":0,"product_evidence":0,"rig":0,"state":161},
 "dropped":{"profile":0,"timeline_end":0,"parsed_graphs":0,"derived_graphs":0,
            "row_model":0,"frames":0,"product_evidence":0,"rig":0,"state":0},
 "frames_held":0,"evidence_slots":0,"states_computed":1}
```

- `version`：`4`。旧树那一份读数是第 3 版（五类：装配 / 行模型与摘要 / 帧与记名 / 解析过的图 / 世界与快照），这一版换成了存储自己的九格，于是号要往前走一格：体现在这**一处**。
- `held` / `dropped` 是同一批名字读两遍：每一格此刻占多少、被预算丢过几格。
- `rig` 在这里是 0：那个会话没有模型，姿态表里没有一帧可算（`properties` 按名字拒了）。姿态表是最大的一格，它的字节数由 `RigSlot::bytes()` 报：机器的每一行求值（骨、形态权重、蒙皮顶点与法线）加上姿态表的每条通道。
- `state` 是 `StateSnapshot::bytes()`：那一份答案的 16 串、5 组名字与 2 组下标。它也是 `states_computed`（`changes`）唯一的读者——那一格在 05a2 搬过来之后一直没有读者。
- 解析过的资产不是这里的一行：它是资产缓存自己的账（`session::asset_bytes`），旧树那一份读数里也从来没有过"资产"这一类；它也没有可被预算丢掉的门。日志行把这一句说出来。

## 三、预算住在谁身上（判据："这个动作改的东西属于谁"）

预算在存储身上，两格：`budget_bytes` 与 `dropped`。

**判断：`derived_store_budget` 收四个形参，不要 `State &`。** 这笔调用改的是存储的上限，而存储是这一层自己按层内取用点（`the_derived_store()`）拿到的对象；`State` 装的是"跨调用、且不属于任何一台机器"的那三格（存盘点、工程路径、导出表），上限不在其中。加 `State &` 等于说"这笔调用写这一层的状态对象"——它不写。

代价如实记：`writes_of` 说"它不写三份值"，而它确实改了一格进程内的存储；这与每一条读数都在做的事同形（读数都在填缓存），区别只是它改的是"丢多少"。改动在这一次调用的作用域收尾时生效——`settle()` 只有门一个主人（`the_door.cpp:129`），这一票不给它加第二个。答案带的是"调用的那一刻"的账，日志行说清"收尾时按新上限结算"。

`bytes` 必填：读上限这件事由 `derived_store` 答（它答的就是那份账，上限在里头），一条算子不该按形参在不在切换两种语义。0 与负数按名字拒绝，非整数由门拒。上限是目标，不是变化量。

## 四、`settle` 现在丢哪几档（表）

丢次序写成了一份表（`DerivedStore::the_order_a_cap_drops_them()`，在头里、与格子相邻），`settle()` 只是走一遍它：

```cpp
void DerivedStore::settle() {
    if (held_bytes() <= budget_bytes)
        return;
    for (const ADroppedCell &cell : the_order_a_cap_drops_them()) {
        while (held_bytes() > budget_bytes && cell.let_one_go(*this))
            dropped.*(cell.dropped) += 1;
    }
}
```

| 档 | 格子 | 松手是什么 | 计数器 |
| --- | --- | --- | --- |
| 1 | `profile` | 整格换掉（一次名字解析） | `dropped.profile` |
| 2 | `timeline_end` | 整格换掉（一次走键） | `dropped.timeline_end` |
| 3 | `parsed_graphs` | 丢一份（一次解析文本） | `dropped.parsed_graphs` |
| 4 | `derived_graphs` | 丢一份（一次从资产推） | `dropped.derived_graphs` |
| 5 | `row_model` | 整格换掉（一次过值与其记录点名的文件） | `dropped.row_model` |
| 6 | `frames` | 从最早的帧丢一格（一次求值） | `dropped.frames` |
| 7 | `product_evidence` | 按模型丢一格（一次编码） | `dropped.product_evidence` |
| 8 | `rig` | 只让答案走（姿态表排最后：丢的是答案，不是那台机器） | `dropped.rig` |

不丢的两格：`state`（下一次调用就问它）、解析过的资产（它没有自己的丢弃门）。它们在账上各有行，`dropped` 永远是 0。表里没有它们，理由写在表前那一段注释里。

每一格"松手一次"是自己的事（`ProfileSlot::let_it_go()`、`let_a_frame_go()`……），所以这张表只有两列：谁松手、记到哪一格计数器上。

## 五、并 main 与拆热点

### 这一次（05a3 骨架一族）

`derived_store.cpp` 的尺子又一次两边都改过（本票把它收成六行之和，05a3 又加了 `rig`/`parsed_graphs`/`derived_graphs` 与 `the_bytes_of_the_rig` 一族），冲突正落在那一段上。既然这一票的射程就是这本账，处置是把尺子整个拿掉：

| 文件 | 改了什么 |
| --- | --- |
| `derived_store.h` | 每一格在自己定义旁带 `bytes()`（`state`、`product_evidence`、`row_model`、`profile`、`rig`、`parsed_graphs`、`derived_graphs`、`timeline_end`），可丢的格子再带一个 `let_it_go()`；合成容器的那几格带一个称自己的成员与一个松手的成员；`kDroppableCellCount = 8`、`kDerivedCellCount = 9`；`the_account()`、`Account::total()`、`held_bytes()`、丢次序表全在这一份头里 |
| `derived_store.cpp` | 尺子那一段（`the_bytes_of_the_*` 一族）整段删掉，`held_bytes()` 删掉（搬进头），`settle()` 变成上头的循环；其余取用器（`rig`、图那几格、行模型、帧记事本）一个字没动 |

一处口径把 05a3 那边的算法对齐过来：`the_bytes_of_the_rig` 原本算 `sizeof(RigSlot)`、也不称姿态表；现在 `RigSlot::bytes()` 算它真正握着的东西（机器每一行求值 + 姿态表的每条通道 + 键那串），不算格子的头——与本票那条"账记内容不记结构"（`session/derived_bytes.h` 的头注释）同一条。

### 上一次（05a4/05a5/13）

| 文件 | 冲在哪 | 解法 |
| --- | --- | --- |
| `derived_store.cpp` | `held_bytes()` 的算法 | 把 05a5 的行尺子收进同一把尺子，成为一格 |
| `derived_store.cpp` | `settle()` 的次序 | 取并集：行模型插在"便宜"那一侧 |
| `derived_store.h` | `RowModelSlot` 与本票的账 | 计数、行数与实现都跟着长 |
| `ledger_family.cpp` | 无冲突 | 账的文本仍在本族匿名名字空间里，`the_reading_text.*` 一个字节没动 |

### 没做的那一半

设计稿里同一段还写着器械那处热点（每族自己提供 `probe_the_<family>`，器械按顺序调）。这一票没做：它要动的是每一个族文件与 `tests/the_shadow_tree_runs.cpp`，而族文件正是兄弟票在写的地方——那是另一张票的射程。要做的话，我下一票开头就做。

## 六、取名：棘轮立起来之后的三处

14a 的取名棘轮只对"它之后新建的名字"生效，而这一票早于它，于是三处成了新违规，红的是 `mise run lint`：

| 旧名 | 新名 | 为什么 |
| --- | --- | --- |
| `the_ledger_family.h` / `.cpp` | `ledger_family.h` / `.cpp` | `the` 标"这个东西只有一份"，文件不披冠词（`git mv`；这一层的 CMakeLists 用 glob，没有名字要同步） |
| `DerivedStore::TheAccount` | `DerivedStore::Account` | 同上：类型名不披冠词 |
| `register_the_ledger_family()` | 不动 | 函数名读起来是散文，冠词照旧 |

改完 `mise run lint` 零命中（exit 0）。

## 七、热文件与器械

- `the_values.*` 与 `the_reading_text.*` 这一票没有改：本族的答案文本只有本族一个读者，住在 `ledger_family.cpp` 自己的匿名名字空间里。
- `tests/the_shadow_tree_runs.cpp` 改了一处：`shape_name` 的 `switch` 少了 `AnswerShape::RenderDevice`（05b 带来的 `-Wswitch`），补上那一格。器械是工具不是判据，三个新层零警告，它不该是唯一的例外。

## 八、注释逐处理由

| 处 | 为什么非写不可 |
| --- | --- |
| `derived_store.h` 尺子那一段 | 账的口径（容器算元素、格子不算头）不写就有人照着"sizeof 全部"重写一遍 |
| `derived_store.h` 上限那一句 | 上限这一格的主人是谁：它属于存储；"搬动它的读数"指到本票 |
| `derived_store.h` 两个计数常量 | 9 与 8 的关系（账的行数 = 可丢的 + 不丢的状态快照） |
| `derived_store.h` 每一格的 `bytes()`/`let_it_go()` | 一个声明没有注释就是没有注释；只有 `RigSlot::let_it_go()` 一句写了"丢答案不丢机器"，因为那句话只看代码看不出来 |
| `derived_store.h` `the_account()` / `held_bytes()` | 行序就是丢弃序；`held_bytes()` 为什么把和交给账而不是再点名一遍 |
| `derived_store.h` 丢次序表 | 为什么是这个次序、为什么 pose 表最后、为什么状态快照与资产不在表里 |
| `derived_store.cpp` `settle()` | 这个循环只知道"格子说自己松没松手"，次序不在这里 |
| `ledger_family.cpp` 版本号 / 文本 / 日志句 / 两条实现 / 自证 | 版本号为什么要动、文本的形状、日志说什么、为什么是缓存的账、为什么预算那笔仍是四形参、四行 `static_assert` 是自证 |

## 九、验收读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0（含 `shadow_tree_runs`），零编译警告；只剩配置期那条 Qt 私有模块的 CMake 警告（不是我们的代码） |
| 2 | `mise run lint` | exit 0（14a 的取名棘轮立起来之后先是三处红：`TheAccount`、`the_ledger_family.h`、`the_ledger_family.cpp`；按第六节改名后零命中） |
| 3 | 注册与自证 | 见第一节 |
| 4 | 预算的读写落在谁身上 | 见第三节；`settle` 八档表见第四节 |
| 5 | 旧树零改动 | `git diff --numstat 951f7380 -- src/session src/gui src/cli src/operators src/core src/control` 零行；`-- tests` 只有器械（本票两行 `RenderDevice` + 并进来的 05a3/05a5 的步骤） |
| 6 | 产品侧不变 | `./build/mmdm.exe --api-json` 的 `operators` 仍 **73** 条（`schema` 仍 `mmdm.api/26`）；`ninja -t commands mmdm.exe` 的链接行里 `next` 零匹配；两个 exe 与基线同一条 sha256：`build/mmdm.exe` `bea4586b…`、`build/mmdm_gui.exe` `d73c62a1…` |
| 7 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`stale=no`、`exe-sha256=bea4586b…`；四趟：合并前 `build/test-results/20261112T162028Z-fast-j4.txt`（`dirty=yes`），合并提交之后 `…T162213Z-fast-j4.txt`（`dirty=no`、`@b22e3dd6`），改名之前 `…T162613Z-fast-j4.txt`（`dirty=yes`），改名提交之后 `build/test-results/20261112T162832Z-fast-j4.txt`（`dirty=no`、`@baa8940a`）；四趟同一条 exe、同一组读数；**红模块名清单：无** |
| 8 | 两条真跑一次 | 临时目标（跑完已删，源码与输出在 `build/tmp/05a6/`，未入库）。空存储：九行全 0、`held_bytes=0`。跑过 `state`+`row_model`+`properties` 之后：`held_bytes=553` = `profile` 120 / `timeline_end` 36 / `row_model` 236 / `state` 161（`rig` 为 0：那个会话没有模型，姿态表没有可算的一帧）。`derived_store_budget` 不给 `bytes`：`invalid-params`、`requires --bytes`。`bytes=1` 之后收尾丢掉 `profile` 1、`timeline_end` 1、`row_model` 1、`frames` 2，`held` 落到 161（只剩状态快照：预算一格也不动它） |
| 9 | `build/shadow_tree_runs.exe` | exit 0，**32 步、0 失败**（05a3 与 05a5 各加了步）；称存储那两步：收尾前 `held_bytes=675 budget_bytes=323 frames=2`，收尾后 `held_bytes=167 budget_bytes=323 frames=0` |

## 十、`reset_physics` 与 `world_diagnostics`：没写，缺的是同一格

**派票那句前提与树上的事实不一致，主控已认下这条错误**：世界今天**不在**新树的派生存储里。05a1 搬进 `operators_next/derived_store.h` 的第一格是状态快照，不是世界。世界还在旧树的 `session::DerivedStore` 里（`src/session/derived_store.h:30` 的 `WorldResource`、`:40` 的 `WorldLedger`），由时间线机器持有。

于是这两条今天都答不了，缺的是同一格：**世界自己**——一台建在 `WorldKey` 上的 `PhysicsStepper`、它自报的 `PhysicsWorldReadings`、以及那本 `WorldLedger`。

- `world_diagnostics`：七格全是那一格自己的账，没有一格能由三份值算出来。今天写它只能写一条永远拒答的产品范围，硬规矩禁止，所以不写。
- `reset_physics`：它的主语就是世界。没有世界就没有可失效的那一格；给存储加一格没人写的世界（唯一写者要等 09a）就是死格。旧实现要 `evaluator_`、`the_world()`、`apply_seed_preroll()`、重放那一段，全在机器上。

**主控裁决（已定）**：世界那一格进 `DerivedStore`（`PhysicsStepper` + `PhysicsWorldReadings` + `WorldLedger`，按 `WorldKey` 命键），由 09a 落地；落地后这两条归本族补齐，形状照 `a_ledger_reading`。两条都没有在注册表里留名字、也没有留"暂不支持"的分支。

## 十一、下一票从这里接

- 09a 加世界那一格，按这一票定下的形状只需要四处：`struct WorldSlot` 带自己的 `bytes()` 与 `let_it_go()`、成员一格、账里一行（`held`/`dropped` 各一处）、以及——若它参与丢弃——表里一行。**`derived_store.cpp` 不用动。** `world_diagnostics` 与 `reset_physics` 随后归本族补齐。
- 装配、解析过的图那几格若要加，同上：格子自己报字节，账里加一行，`kDroppableCellCount` / `kDerivedCellCount` 各加一，`version` 加一。
- 器械那处热点（每族一个 `probe_the_<family>`）留给下一票。
- 寄存器装表那一段（前端那一票）要调 `register_the_ledger_family()`。
