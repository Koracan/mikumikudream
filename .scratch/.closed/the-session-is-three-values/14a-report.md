# 14a 报告：给冠词立一道棘轮

只动了一个文件：`scripts/lint/source_hygiene.py`。两条规则都只对新层生效，目录写在常量
`NEXT_LAYERS` 里（`src/session_next/`、`src/operators_next/`、`src/host_next/`）；票 11 改目录名时
改的就是这一处。

## 两条规则

1. `article-in-type-name`：code 里 `struct`/`class`/`union`/`enum`/`enum class`/`using`
   后面那个名字以 `The` 开头且紧跟大写字母，一条。作用域是词法切出来的 code 段，注释与字符串里写的名字
   不算。`using TheFoo = int;`、前向声明 `struct TheFoo;`、`enum class TheFoo` 都命中。
2. `article-in-file-name`：新层里基名以 `the_` 开头的文件，一条，行号记 1。

两条都在 `problems_of` 里，和注释、CJK 那两条同一处，所以 `--all`（工作树）与 `--staged`（暂存
blob）两种模式一起命中，`mise run lint` 与 pre-commit 钩子因此都管得住。命中时那一行是：

```
src/operators_next/the_probe.h:1: article-in-file-name: the_probe.h: the article marks the one probe in the program; a file names the thing
```

路径、行号、规则名、"该怎么改"一句都在。类型那条同一个句式，只是末尾作 `a type names the thing`：
名字命那个东西，冠词留给"只有一份"的读者。

## 冻结名单

两份模块级常量，注释写明"只许变短"：

- `ARTICLE_TYPES_FROZEN`：23 个类型名，从 `TheAnswer` 到 `TheView`。
- `ARTICLE_FILES_FROZEN`：24 个文件名，从 `the_answer.cpp` 到 `the_writing_family.h`（`the_` 开头的
  12 对 `.h/.cpp`）。

两份表不是抄来的：先把两张表留空跑一遍 `--all`，出来的 47 条（23 条类型 + 24 条文件）原样收进去，
再跑就绿了。所以"今天已有的违规"与表一一对应，不多一条也不少一条。

冻结按名字，不按位置：同一个冻结的名字换个文件再写一遍是同一条违规，不报。这样另一棵正在改名的树合并
进来时，路径变了不会凭空红一片；要更紧就把它改成 `(路径, 名字)` 键，代价是每次文件改名都要动表。

## 为什么过渡状态不报红

终局是两张表加起来不超过 2 条（`the_catch_up_seam` 那种承重的冠词）。今天有 47 条，把它们清掉是 14b
的活儿，而 14b 要等票 15 那批重命名落地之后再动，否则同一批文件要改两遍。

所以脚本对"超员"不设判据：`len(表) > 2` 不报错，只写在文件头的注释里。这一票要的是"不许再长"——
新名字进不来，删掉的行不许回来；把"立刻变短"也做成判据，树会从今天一直红到 14b 干完，红灯就不再是
读数，而成了背景噪音。棘轮往一个方向转，不靠一次跳到底。

## 14b 要清到哪一步

- 两张表加起来 ≤ 2，且留下的那 1～2 条必须是票 11 之后仍然承重的名字，其余全删（行删掉，不是注释掉）。
- 目录若在票 11 里改了名，`NEXT_LAYERS` 跟着改，否则规则扫的是不存在的路径、永远绿——这是这一票唯一
  会悄悄变哑的地方。
- 改名时 `TheState` → `StateReading` 这类动的是声明名；`the_state.h` → `state.h` 动的是文件名。
  表里每一行消失的方式就是对应的那次改名。

## 读数

1. `mise run lint`（`--all`，工作树干净）：exit 0，无输出。

2. 正控：文件冠词。造 `src/operators_next/the_probe.h`（内容只有 `#pragma once`）：

```
$ python scripts/lint/source_hygiene.py --all
src/operators_next/the_probe.h:1: article-in-file-name: the_probe.h: the article marks the one probe in the program; a file names the thing
EXIT=1
[lint] 1 hit(s) in 1 file(s):
```

   `mise run lint` 同样 exit 1（`[lint] ERROR task failed`）。暂存后 `--staged` 也命中：

```
$ python scripts/lint/source_hygiene.py --staged
src/operators_next/the_probe.h:1: article-in-file-name: the_probe.h: the article marks the one probe in the program; a file names the thing
STAGED_EXIT=1
```

   删掉文件后 `python scripts/lint/source_hygiene.py --all` → `ALL_EXIT=0`。

3. 正控：类型冠词。造 `src/operators_next/probe_article.cpp`，六种声明各写一遍，另加两个不带冠词的
   对照：

```cpp
#pragma once

struct TheProbe {};
using TheProbeAlias = int;
union TheProbeUnion {};
enum TheProbeEnum { probe_one };
enum class TheProbeScope { probe_one };
struct Probe {};
using ProbeAlias = int;
```

```
$ python scripts/lint/source_hygiene.py --all
src/operators_next/probe_article.cpp:3: article-in-type-name: TheProbe: the article marks the one probe in the program; a type names the thing
src/operators_next/probe_article.cpp:4: article-in-type-name: TheProbeAlias: the article marks the one probeAlias in the program; a type names the thing
src/operators_next/probe_article.cpp:5: article-in-type-name: TheProbeUnion: the article marks the one probeUnion in the program; a type names the thing
src/operators_next/probe_article.cpp:6: article-in-type-name: TheProbeEnum: the article marks the one probeEnum in the program; a type names the thing
src/operators_next/probe_article.cpp:7: article-in-type-name: TheProbeScope: the article marks the one probeScope in the program; a type names the thing
EXIT=1
[lint] 5 hit(s) in 1 file(s):
```

   `Probe` / `ProbeAlias` 不报，五行之后没有第六行。删掉文件后回绿（`ALL_EXIT=0`）。

4. 反证：冻结生效。对着已在表里的三个文件显式点名（里面有 `TheState`、`TheEvidence`、`TheAppearance`、
   `TheSavePoint`、`TheView` 等 12 个冻结类型）：

```
$ python scripts/lint/source_hygiene.py src/operators_next/the_reading_text.h src/operators_next/the_state.h src/session_next/written.h
FROZEN_EXIT=0
```

   文件名同样：`the_reading_text.h` 在 `ARTICLE_FILES_FROZEN` 里，所以那两条也不报。

5. `git status --short`：只有 `scripts/lint/source_hygiene.py`（这份报告与它一起提交）。

6. `mise run build`：exit 0，`[OK] ...\build\mmdm.exe`（ccache 369 请求 368 命中）。源码一个字没动。
