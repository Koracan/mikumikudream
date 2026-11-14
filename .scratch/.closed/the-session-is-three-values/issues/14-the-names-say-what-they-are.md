# 14: 名字说它是什么（把冠词收回去）

**What to build:** 新层里 `the_` 被用滥了：16 个文件里 12 个带它，类型里 20 多个 `The*`。用户的判据：**`the` 标记"这个东西只有一份"**。照这条把名字收回去。

**Blocked by:** 05a3、05a5、05a6、13（它们正在改这些文件）

**Status:** 拆成两半：14a（lint 棘轮，现在）与 14b（改名，票 15 之后）

## 拆法（技负责，用户要求提前）

- **14a 现在做**：把两条规矩立进 lint，并把今天已有的违规**冻结成白名单**（只许变短，不许变长）。它只碰 `scripts/lint/source_hygiene.py`，与票 15 的大重构零冲突，而且**立刻**挡住下一批新文件继续披冠词（06/07/08 正要新建文件）。
- **14b 紧接票 15**：改名的活儿落在 15 之后，因为 15 自己就在把 `written.h` → `answer.h`、`the_answer.*` → `answer.*`；两份重命名分开做只会多一次全仓 churn。14b 的完成条件是"白名单清空或只剩票 11 之后要保留的那一两枚"。

- [ ] 文件按"那个东西"命名，不带冠词（见下表）
- [ ] 答案是读数的类型叫 `*Reading`；是"那个东西"的类型不带冠词
- [ ] `the_xxx()` 这类**函数**名保留（它们读起来是散文："这次调用的会话"、"那个存盘点"）
- [ ] 守卫/旗子按它做什么命名，不按句子命名
- [ ] `mise run build` 全档绿、器械 13 步 0 失败、fast 134 绿、`--api-json` 仍 73
- [ ] `mise run lint` 立一条新规矩把这件事钉住（见下），并证明它**会红**

## 表：文件

| 现在 | 改成 | 理由 |
| --- | --- | --- |
| `the_state.h/.cpp` | `state.h/.cpp` | 文件命名那个东西（`State` 与 `State &the_state()`） |
| `the_door.h/.cpp` | `door.h/.cpp` | `OperatorDoor` 与 `the_door()` |
| `the_answer.h/.cpp` | `answer.h/.cpp` | `Answer`、`the_answer_of<>` |
| `the_values.h/.cpp` | `values.h/.cpp` | 值的算术，没有唯一性 |
| `the_reading_text.h/.cpp` | `reading_text.h/.cpp` | 没有唯一性 |
| `the_bytes_on_disk.h/.cpp` | `bytes_on_disk.h/.cpp` | 没有唯一性 |
| `the_export_table.h/.cpp` | `export_table.h/.cpp` | 它是 `State` 的一格 |
| `the_state_family.cpp` | `state_family.cpp` | "family" 已说明是集合 |
| `the_digest_family.*` | `digest_family.*` | 同上 |
| `the_export_family.*` | `export_family.*` | 同上 |
| `the_writing_family.*` | `writing_family.*` | 同上 |

反例（不动）：`derived_store.h`、`operator.h`、`registry.h`、`session.h`、`written.h`、`landing.h`、`session_host.h` —— 它们本来就是"那个东西"的名字。

## 表：类型

| 现在 | 改成 | 理由 |
| --- | --- | --- |
| `TheState` | `StateReading` | 它是 `state` 那条读数的答案；**真正的状态是 `State`**。现在这两个名字互相冒充 |
| `TheEvidence` | `EvidenceReading` | 同上 |
| `TheAppearance` | `AppearanceReading` | 同上 |
| `TheDigest` | `DigestReading` | 同上 |
| `TheTimeline` | `TimelineReading` | 同上 |
| `TheRenderDevice` | `RenderDeviceChoice` | 它不是读数，是一个请求 |
| `TheExportTable`/`TheExportFlight`/`TheExportProgress` | `ExportTable`/`ExportFlight`/`ExportProgress` | 它们是"那个东西"，不是读数 |
| `TheScope` | `ScopeReport` | 作用域可以嵌套，冠词不标记唯一性 |
| `TheStateStamp` | `StateStamp` | 同上 |
| `TheAnswer` | `Answer` | 同上 |
| `TheListenerIsRunning`/`TheDepthGoesDownLast` | 由执行者按"它做什么"命名 | 它们是把句子当名字；作用域嵌套时冠词就是假的 |

## Comments

这不是审美。`State` 与 `TheState` 并存的时候，读代码的人会以为后者是"那个状态"——它是**一条读数的答案**。冠词本该消歧，这里却在造歧义。

## 把这件事钉在 lint 里（用户 2026-11-13 追加）

用户的话：**`the_` 泛滥起来，本来想强调的地方就被淹没了**（他的例子是 `the_catch_up_seam`——那里冠词是承重的，它标记"前端追上来的那道缝"只有一道）。

光靠"大家记得"不行。在 `scripts/lint/source_hygiene.py` 里立两条：

1. **类型不披冠词**：`src/*_next/` 里出现 `struct The…`/`class The…`/`union The…`/`enum The…`/`using The… = …` 就是一条问题。
2. **文件名披冠词要有名额**：`src/*_next/` 里以 `the_` 开头的文件名，必须出现在脚本里的一份**显式名单**中，且名单长度 ≤ 2；不在名单里、或名单超员，都是问题。名单现在是空的——那张票改完之后才会有人往里加，每加一个都要改脚本，那点摩擦就是这件事的全部意义。

两条都只对新层生效（旧树那 7 个 `the_*` 文件随票 11 一起走，现在不动它）。lint 不是判据，它是卫生检查，读源码文本本来就是它的事。

**证明会红**：先加一个 `the_probe.h`（写完删）看到 lint 报红，再删掉看它变绿——正控与反证各一条，贴原文。
