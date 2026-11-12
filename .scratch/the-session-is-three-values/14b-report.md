# 14b 报告：名字说它是什么

分支 `stageii/14b-the-names-are-their-own`，基线 `d5b9f2cf`（`lint: the six parcels and the_answer are gone, so their
frozen names go too`，`git log --oneline -1` 确认）。三个提交，一个概念一个：

| 提交 | 内容 |
| --- | --- |
| `95d7b7f1` | 22 个文件改名（`git mv`），27 个文件里 36 行 include 跟着改 |
| `df792478` | 17 个类型改名，12 个文件 120 行替换 |
| `80b2f4f2` | 两张冻结表删空，文件头那段「终局上限 2」改成已完成的口径 |

两次改名各自单独编译过一次（先文件、编译；再类型、编译），全绿。旧树零改动。

## 一、文件：22 个

| 现在 | 改成 |
| --- | --- |
| `the_state.h/.cpp` | `state.h/.cpp` |
| `the_door.h/.cpp` | `door.h/.cpp` |
| `the_values.h/.cpp` | `values.h/.cpp` |
| `the_reading_text.h/.cpp` | `reading_text.h/.cpp` |
| `the_bytes_on_disk.h/.cpp` | `bytes_on_disk.h/.cpp` |
| `the_export_table.h/.cpp` | `export_table.h/.cpp` |
| `the_state_family.h/.cpp` | `state_family.h/.cpp` |
| `the_digest_family.h/.cpp` | `digest_family.h/.cpp` |
| `the_export_family.h/.cpp` | `export_family.h/.cpp` |
| `the_writing_family.h/.cpp` | `writing_family.h/.cpp` |
| `the_rows.h/.cpp` | `row_model.h/.cpp` |

`the_rows` 落在 `row_model`：它答的是行模型（`session::RowModel`），与旧树 `session/row_model.h` 分处两片目录，
include 一律写全路径（`operators_next/row_model.h`），所以不冲突。新层里 `the_` 开头的文件现在是零个。

改动只有两种：文件搬家和 include 路径。头文件都是 `#pragma once`，没有一处带文件名的宏要跟着改；
`CMakeLists.txt` 用的是 `file(GLOB ...)`，一个字都没动。

## 二、类型：17 个

| 现在 | 改成 | 它是什么 |
| --- | --- | --- |
| `TheState` | `StateReading` | `state` 那条读数的答案；真正的状态是 `State` |
| `TheEvidence` | `EvidenceReading` | 读数 |
| `TheAppearance` | `AppearanceReading` | 读数 |
| `TheDigest` | `DigestReading` | 读数 |
| `TheTimeline` | `TimelineReading` | 读数 |
| `TheRenderDevice` | `RenderDeviceChoice` | 一个请求，不是读数 |
| `TheExportTable` | `ExportTable` | `State` 的一格 |
| `TheExportFlight` | `ExportFlight` | 那个东西 |
| `TheExportProgress` | `ExportProgress` | 那个东西 |
| `TheScope` | `ScopeReport` | 作用域可以嵌套，冠词是假的 |
| `TheStateStamp` | `StateStamp` | 同上 |
| `TheSavePoint` | `SavePoint` | 同上 |
| `TheBytesOfOneScope` | `BytesOfOneScope` | 同上 |
| `TheDigestOfACall` | `DigestOfACall` | 同上 |
| `TheSample` | `Sample` | 同上 |
| `TheListenerIsRunning` | `ListenerIsRunning` | 守卫，按它做什么命名 |
| `TheDepthGoesDownLast` | `DepthGoesDownLast` | 同上 |

改名全是整词替换（`\bTheX\b`），所以 `TheStateStamp` 不会被 `TheState` 那条吃掉，`AnswerShape::ExportProgress`
不会被 `TheExportProgress` 那条碰到。新名字与仓里现存的名字逐个比对过：`ExportProgress` 只出现在
`enum class AnswerShape` 的枚举子里（作用域限定，不是类型名），`Sample` 只出现在着色器源码的 `.Sample(...)` 与
`SamplerState` 里，都不撞。改完编译器一次就过。

一处顺带的发现：第一次整词替换把 `src/operators/registry.cpp`（旧树）那份自己写的 `TheListenerIsRunning`
也改了，当次 `git checkout --` 撤回。旧树那个类是那个文件里的私有副本，与新层那个同名不同物，两不相干。

## 三、留下的冠词：零枚

两张表都删空（`ARTICLE_TYPES_FROZEN = ()`、`ARTICLE_FILES_FROZEN = ()`），没有行使「留 ≤2」的例外。
判的理由：新层里今天没有任何一个名字真的在说「程序里只有一份」。

- `State &` / `OperatorDoor &` 是货真价实的单例，但它们的名字是 `State` 与 `OperatorDoor`——那个东西本来就
  不带冠词，唯一性由 `the_state()` / `the_door()` 这两个函数名承担（见下一节）。为「单例」再给类型戴一顶帽子，
  只会把「唯一性」这条读数摊薄到两个地方。
- 守卫（`ListenerIsRunning`、`DepthGoesDownLast`）每次进门都构造一次，本来就不是「那一个」；`ScopeReport`
  的作用域可以嵌套，冠词在那里是假的；`Sample`、`BytesOfOneScope`、`DigestOfACall` 都是每次调用一个新的。
- 承重的冠词在别处（`gui/the_catch_up_seam.cpp`，不在 `NEXT_LAYERS` 里，本来就不占这两张表的名额）。

## 四、函数名一个字没动

`the_state()`、`the_door()`、`the_values` 里的 `the_timeline_end()` / `the_display_frame()` / `the_model_order()`、
门里的 `the_scope`、`shut_the_scope()`、族里的 `register_the_rows_family()`、`the_rows_of()`——全部照旧。

理由是设计的原话：函数名读起来是散文，「这次调用的会话」「那个存盘点」本来就答的是那一份；而类型与文件名
命的是东西本身，东西不该先假定只有一份。这一票只改类型名与文件名，散文一行没碰，所以 `the_xxx()` 与
`the_` 文件名的反差现在成了判据本身：看到 `the_`，它是一个句子；看到没有冠词的名字，它是一个东西。

## 五、表删空，文件头改成已完成的说法

`scripts/lint/source_hygiene.py` 三处：

1. 文件头那段「两张表加起来终局上限 2，票 14b 清到那一步；在那之前超员不报错」换成今天的口径：两张表是
   棘轮，今天都是空的，一个名字要戴冠词只剩一种说法（真的标记「程序里只有一份」），并且得亲手写进表里、
   说清是哪一份；上限 2 仍然在，但留白是常态，不是欠账。
2. 两条常量上面那句「已经披着冠词……只许变短」换成「允许披着冠词……今天没有一条」，各自补一句那个名额
   是为谁留的。

判定逻辑一行没动（`ARTICLE_DECLARATION`、`problems_of`、`NEXT_LAYERS` 原样），所以这一票只搬走了名单，
没有松掉棘轮。

## 六、棘轮还活着：红绿各一遍

正控一：造 `src/operators_next/the_probe.h`（内容只有 `#pragma once`）。

```
$ python scripts/lint/source_hygiene.py --all
src/operators_next/the_probe.h:1: article-in-file-name: the_probe.h: the article marks the one probe in the program; a file names the thing
PROBE_EXIT=1
$ mise run lint
[lint] $ python scripts/lint/source_hygiene.py --all
[lint] 1 hit(s) in 1 file(s):
src/operators_next/the_probe.h:1: article-in-file-name: the_probe.h: the article marks the one probe in the program; a file names the thing
[lint] ERROR task failed
$ git add src/operators_next/the_probe.h && python scripts/lint/source_hygiene.py --staged
src/operators_next/the_probe.h:1: article-in-file-name: the_probe.h: the article marks the one probe in the program; a file names the thing
PROBE_STAGED_EXIT=1
```

正控二：类型那一条。造 `src/operators_next/probe_article.cpp`，里面 `struct TheProbe {};` 与一个对照 `struct Probe {};`：

```
$ python scripts/lint/source_hygiene.py --all
src/operators_next/probe_article.cpp:3: article-in-type-name: TheProbe: the article marks the one probe in the program; a type names the thing
src/operators_next/the_probe.h:1: article-in-file-name: the_probe.h: the article marks the one probe in the program; a file names the thing
TYPE_PROBE_EXIT=1
```

对照 `Probe` 没有第三条，五行之后没有第六行。两个探针都删掉之后：

```
$ python scripts/lint/source_hygiene.py --all
ALL_EXIT=0
$ mise run lint
[lint] $ python scripts/lint/source_hygiene.py --all
MISE_LINT_EXIT=0
```

两张表是空的，红绿都还在，说明空表不等于关掉判据。

## 七、读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0，全档 `[OK] ...\build\mmdm.exe`；新层 18 个 TU 强制真重编（`CCACHE_RECACHE=1`）零 error 零 warning |
| 2 | `mise run lint` | exit 0，无输出 |
| 3 | `./build/shadow_tree_runs.exe` | exit 0，`instrument done steps=32 failures=0`；写面那行照旧 `face name=instrument_move_the_cursor document=no view=yes history=no` |
| 4 | `mise run test --tier fast` | `passed 134, failed 0, errored 0, skipped 0`，exit 0（`#20261112T164932Z-fast-j8`，`@80b2f4f2`，green） |
| 5 | `./build/mmdm_gui.exe --api-json` | `operators 112`，与主检出（基线 `d5b9f2cf`）那份构建的计数相同（票面那个 73 是旧计数，不是这一票的判据） |

器械末两行原文：

```
step=32 store when=after held_bytes=167 budget_bytes=322 frames=0
[ ok ] the outermost close settled the store to its budget
instrument done steps=32 failures=0
```

## 八、范围的边界

- 旧树 `src/operators/registry.cpp` 里仍有一份自己的 `TheListenerIsRunning`（那个文件私有的守卫）。它是旧树，
  这一票的规定是旧树一行都不动；`NEXT_LAYERS` 也不扫它，所以 lint 不会为它红。新层的同名类已经改成
  `ListenerIsRunning`，两个类型从此连名字都不同了。
- `tests/the_shadow_tree_runs.cpp` 只改了四行 include，别的一字未动（`git diff` 逐行核过）。
- 旧树零改动：`git diff --stat d5b9f2cf -- src/session src/gui src/cli src/operators src/core src/eval src/render
  src/mmd src/io src/report src/bake src/physics src/cpu_render src/control` 零行。

## 九、一处留给下一票的观察（这一票没动）

`digest_family.cpp:24` 现在是 `enum class ScopeReport { TheEditData, TheViewportBatch, TheFrame };`。三个枚举子
仍披冠词，而作用域限定已经说了「哪一个」——冠词在那里是第二次说同一件事。它们不在票面那两张表里，
`ARTICLE_DECLARATION` 那条正则也看不见枚举子（名字前面没有关键字），所以 lint 今天对它们沉默。
要把这条也钉住，得给棘轮加第三条规则（枚举子、以及任何 `The[A-Z]` 标识符），那是 14a 那一类活，不是改名；
按「纯改名、不许夹带」的规定，这一票留它在原地，写在这里供裁。

## 十、注释

这一票没有新增一条注释。改的全是名字，解释性的文字一条都没有多：文件头那段是改写原有的一段，
不是新的说明。
