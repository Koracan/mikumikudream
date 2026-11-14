# 14b 报告：名字说它是什么

分支 `stageii/14b-the-names-are-their-own`，基线 `d5b9f2cf`（`lint: the six parcels and the_answer are gone, so their
frozen names go too`，`git log --oneline -1` 确认）。五个提交 + 这份报告，一个概念一个：

| 提交 | 内容 |
| --- | --- |
| `95d7b7f1` | 22 个文件改名（`git mv`），27 个文件里 36 行 include 跟着改 |
| `df792478` | 17 个类型改名，12 个文件 120 行替换 |
| `80b2f4f2` | 两张冻结表删空，文件头那段「终局上限 2」改成已完成的口径 |
| `4f090664` | `digest_family.cpp` 的三个枚举子改名：`TheEditData`/`TheViewportBatch`/`TheFrame` → `EditData`/`ViewportBatch`/`Frame` |
| `ffe6255c` | 冠词那条规则从「声明里的名字」改成「名字」：code 里任何 `The[A-Z]` 标识符 |

前两次改名各自单独编译过一次（先文件、编译；再类型、编译），全绿；枚举子那一次编译一次。旧树零改动。
最后一条读数值得单说：整条分支走完，`build/mmdm.exe` 与 `build/mmdm_gui.exe` 的 sha256 与主检出那份构建
逐字相同（`bea4586b…`、`d73c62a1…`）——改名改到产物一个字节都没变，这就是「纯改名」。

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

两张表都删空（`ARTICLE_NAMES_FROZEN = ()`、`ARTICLE_FILES_FROZEN = ()`），没有行使「留 ≤2」的例外。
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

`scripts/lint/source_hygiene.py`：

1. 文件头那段「两张表加起来终局上限 2，票 14b 清到那一步；在那之前超员不报错」换成今天的口径：两张表是
   棘轮，今天都是空的，一个名字要戴冠词只剩一种说法（真的标记「程序里只有一份」），并且得亲手写进表里、
   说清是哪一份；上限 2 仍然在，但留白是常态，不是欠账。
2. 两条常量上面那句「已经披着冠词……只许变短」换成「允许披着冠词……今天没有一条」，各自补一句那个名额
   是为谁留的。
3. 冠词那条规则从「声明」改成「名字」（`ffe6255c`）：`ARTICLE_DECLARATION`（`struct`/`class`/`union`/`enum`/
   `using` 后面那个名字）换成 `ARTICLE_NAME = re.compile(r"\bThe[A-Z]\w*")`，扫的是 code 段里任何一个以
   `The` 开头、紧跟大写的标识符——声明、枚举子、成员、局部一视同仁，藏进枚举子里的冠词与长在类型上的冠词
   是同一件事。`The` 加小写（`Theorem`）不算，函数名是 `the_` 小写，也不受影响。规则名随之从
   `article-in-type-name` 改成 `article-in-a-name`，命中文本的句式照旧（`the article marks the one X in the
   program; a name names the thing`）。两张表的常量名一并从 `ARTICLE_TYPES_FROZEN` 改成
   `ARTICLE_NAMES_FROZEN`——它管的是名字，不再是类型。文件名那条一个字没动。

冻结与判定结构（两张表、`problems_of`、`NEXT_LAYERS`）原样，所以这一票只搬走了名单、收紧了「什么算名字」，
没有第二条判据。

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

正控二：名字那一条（不是声明）。造 `src/operators_next/probe_a_name.cpp`，内容只有一行普通定义
`int TheProbe = 0;`：

```
$ python scripts/lint/source_hygiene.py --all
src/operators_next/probe_a_name.cpp:1: article-in-a-name: TheProbe: the article marks the one probe in the program; a name names the thing
PROBE_EXIT=1
$ git add src/operators_next/probe_a_name.cpp && python scripts/lint/source_hygiene.py --staged
src/operators_next/probe_a_name.cpp:1: article-in-a-name: TheProbe: the article marks the one probe in the program; a name names the thing
PROBE_STAGED_EXIT=1
```

反证：同一个文件换成 `int Probe = 0; int Theorem = 0; int the_lowercase = 0;` 三行，一条都不许有：

```
$ python scripts/lint/source_hygiene.py --all
NEGATIVE_EXIT=0
```

`Theorem`（`The` 加小写）与 `the_lowercase`（小写 `the_`）都不红，说明这条规则盯的是冠词，不是那三个字母。
在规则换成名字版之前，那条只看声明的规则对 `int TheProbe = 0;` 是沉默的——这就是收紧的原因。

探针都删掉之后：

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
| 4 | `mise run test --tier fast` | `passed 134, failed 0, errored 0, skipped 0`，exit 0（`#20261112T170054Z-fast-j8`，`@bc8a543c`，`dirty=no`，green） |
| 5 | `./build/mmdm_gui.exe --api-json` | `operators 112`，与主检出（基线 `d5b9f2cf`）那份构建的计数相同（票面那个 73 是旧计数，不是这一票的判据） |
| 6 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586b…` 与 `d73c62a1…`，与主检出那份构建逐字相同——整条分支走了 22 个文件改名、17 个类型改名、3 个枚举子改名，产物一个字节没变 |
| 7 | `git grep -ho '\bThe[A-Z][A-Za-z0-9_]*' -- src/session_next src/operators_next src/host_next` | 零匹配（exit 1） |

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

## 九、枚举子：同一件事的第二处（第二轮补完）

第一轮做的是票面那两张表里的名字。做完之后 `digest_family.cpp:24` 还剩一处：

```
enum class ScopeReport { TheEditData, TheViewportBatch, TheFrame };
```

枚举子仍披冠词，而 `ScopeReport::` 这个作用域限定已经说了「哪一个」——冠词在那里是把同一件事说两遍，
`ScopeReport::TheEditData` 读起来像「那个编辑数据」，其实是「编辑数据这个范围」。它当时不在票面的表里，
只看声明的规则也看不见它（名字前面没有关键字），所以第一轮把它留在原地。

用户裁决：这是同一件事，合并前补完。第二轮落在两个提交上：`4f090664` 改三个枚举子
（`EditData`/`ViewportBatch`/`Frame`，全是 `ScopeReport::` 限定的引用，与 `mmdm::EditData` 那个类型不同命名空间
也不冲突），`ffe6255c` 把规则从声明收到名字，于是「藏进枚举子/成员/局部」这条路一起没了。两处都做完之后：

```
$ git grep -ho '\bThe[A-Z][A-Za-z0-9_]*' -- src/session_next src/operators_next src/host_next
GREP_EXIT=1
```

零匹配，一条都没有。规则也因此不再是「声明的一览表」，而是一句可以直接读的话：新层的 code 里不许有
`The` 加大写。

## 十、注释

这一票没有新增一条注释。改的全是名字，解释性的文字一条都没有多：文件头那段是改写原有的一段，
不是新的说明。
