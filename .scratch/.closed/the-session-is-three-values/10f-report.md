# 10f 报告：答案的拼法搬到更低一层

## 一、一句话

`number_text` / `vec3_text` / `quote` 连同那句"答案文本是输出的一部分，所以这一处是全树唯一的拼法"一起，从 `src/session/the_answer.h`（旧层的答案头）搬到新的 `src/io/text_spelling.h`。接口、实现、格式一字未动；旧头只剩 begin / finish / fill_edit，用 `using` 从低层头取那三个名字，旧层所有调用点一字未改；新算子层那 14 个 include 点改指低层头。

## 二、为什么选 `src/io/`，不选 `src/report/`

理由只有一条：**这三个函数是"输出文本怎么拼"，不是"报告里装什么"**。

- 它们产出的东西与 `src/io/json_writer.{h,cpp}` 是同一族：那里同样是"把一个数、一段字符串拼成要写出去的文本"（`json::number`、`json::quote`）。差别只在产物面向谁——JSON 那份要能回读，这三个要给人读。同一件事的两个邻居放在同一层。旧头那句注释自己就写着"答案文本是**输出**的一部分"。
- `src/report/` 装的是报告本身（`manifest.h` 的执行产物清单、`digest.h` 的证据摘要、`json_reader.h`）。它是"报告里写什么"，不是"一个字怎么拼"。而且 `mmdm_report` 链 `mmdm_io`——report 当初链 io 正是为了复用 io 的转义，避免第二份 UTF-8 清洗实现。把更低的拼法放到更高一层，等于把这条已有的层序倒过来。
- 分层上也不吃亏：`mmdm_io` 只链 `mmdm_core` 与 nanoem，是能用上这三个函数的最轻一层；三个函数只依赖 `core/key_types.h` 的 `Vec3` 与 `<cstdio>`，没有第二条边。

名字：文件 `text_spelling`（拼法），命名空间 `mmdm::io`，函数名原样 `number_text` / `vec3_text` / `quote`。

## 三、旧头怎么取名字

`src/session/the_answer.h` 现在 include `io/text_spelling.h`，并在 `namespace mmdm::session` 里写三行 using：

```cpp
using io::number_text;
using io::quote;
using io::vec3_text;
```

这是"从低层头取"，不是"再声明一遍"：旧层 `src/session/*.cpp` 与旧算子层 `src/operators/*.cpp` 里那些不带限定的 `quote(...)` / `number_text(...)` 调用点因此一个字都不用改（`src/operators/*.cpp` 也在 `namespace mmdm::session` 里）。搬的是名字的门牌，不是调用点。

## 四、14 个 include 点清单

`git grep -l 'session/the_answer.h' -- src/operators_next tests/probes` 改前的 14 个（13 个算子 + 1 个探针），改后这一行为空：

| 文件 | 用到的函数（按改后的 `io::` 计数） |
| --- | --- |
| src/operators_next/edit_writes.cpp | number_text ×6、vec3_text ×4 |
| src/operators_next/export_family.cpp | number_text ×1、quote ×14 |
| src/operators_next/gesture_writes.cpp | number_text ×15、vec3_text ×2、quote ×4 |
| src/operators_next/ik_writes.cpp | number_text ×5 |
| src/operators_next/key_writes.cpp | 一个都不用：它当年只为旧头而 include（借的是 `session::begin` 那一族里传过来的声明），这一条边就此断掉 |
| src/operators_next/loaders_family.cpp | quote ×19 |
| src/operators_next/picture.cpp | quote ×2 |
| src/operators_next/reading_text.cpp | quote ×2，另加 `session/app_state.h`：它真的读 `session::AppState` 的每一格，原来是从旧头借来的 |
| src/operators_next/record_writes.cpp | number_text ×4、vec3_text ×1 |
| src/operators_next/scene_family.cpp | quote ×4 |
| src/operators_next/value_writes.cpp | number_text ×2、vec3_text ×1、quote ×6 |
| src/operators_next/view_writes.cpp | number_text ×10、vec3_text ×3、quote ×4 |
| src/operators_next/writing_family.cpp | quote ×11 |
| tests/probes/probe_the_gesture_writes.cpp | number_text ×1、vec3_text ×1 |

## 五、"一处拼法"的证据

1. 旧层改前只有一处 `%.9g`：`src/session/the_answer.cpp:15`（注释里那一句在 `the_answer.h:21`）；改后**零处**——`git grep -c '%.9g' -- src/session` 无输出。旧头现在连一句声明都不带，只有三行 using。
2. 这三个函数在整棵树里仍然只有一份定义：`src/io/text_spelling.cpp`。三份实现与旧实现逐字相同（`"%.9g"`、向量是 `", "` 连接且不带外层括号、名字是单引号）。
3. `git grep -c '%.9g' -- src` 这条读数只换了门牌：旧层少两行（实现行 + 注释行）、`io` 多同样两行，别处一行都没动。
4. 字节一致的判据：同一份输入，`--api-json` 改前改后同一个 sha256（见第七节）。
5. 那 14 个点里没有一处 `mmdm::session::number_text` 之类的限定写法：`git grep -n 'session::number_text' -- src tests` 与另两个名字同样为空。

## 六、给后来人

`src/session/gizmo.cpp:19` 与 `:83` 的 `float_text`（= `json::number`）与 `vec3_text` 是"把向量拼进散文"的**同族第二份**，住在要死的旧层里。**不要合并它**：合并是给一个马上就不存在的文件做重构。它随旧层一起消失，那份清单由删旧层那一票读（`git grep 'vec3_text' -- src/session` 为空即是它走了）。

## 七、读数

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `./build/mmdm.exe --api-json`，改前 / 改后 | 两个文件 sha256 都是 `8edbeb8c14d60182f010ef4e1a0a2a5df484cdaf845b3db33348813a4b0dcaee`（`diff` 为空），`operators` 72 条 |
| 1 | `./build/shadow_tree_runs.exe`，改前 / 改后 | 都是 `instrument done steps=483 failures=0`；正文逐字相同，见下 |
| 2 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0` |
| 2 | `mise run portable-build` 后 `mise run test --tier full --no-build -j 4` | `cases=196 passed=196 failed=0 errored=0 skipped=0`（20261113T114124Z-full-j4） |
| 3 | `mise run build` | exit 0；改动的那 16 个 TU 再用 `MMDM_COMPILER_CACHE=off` 重编一遍，其中 `warning:` 一条都没有（那一趟全树 14 条 warning 全在 `src/core/persistent_key_map.h` 的既有行上） |
| 3 | `mise run lint` | exit 0 |
| 4 | `git grep -l 'session/the_answer.h' -- src/operators_next tests/probes` | 空 |
| 4 | `git grep -n 'session::number_text\|session::vec3_text\|session::quote' -- src tests` | 空 |

器械那份输出里有两处天然不逐字的格子，写在下面免得被当成"没比过"：

- `elapsed_ms`：同一份二进制跑两次都不一样（实测 `2.6163` → `6.4962`）。
- 一条系统错误措辞：`The system cannot find the path specified` 与 `... the file specified`，它只是 `build/tmp/07b1` 这个目录在不在的函数。先把 `build/tmp` 删掉再跑，改后与改前**逐字相同**；同一份二进制在目录已存在的第二次跑里换成另一句，可见它与这次搬家无关。

把 `elapsed_ms` 归一化之后，改前改后的器械正文 `diff` 为空。

## 八、注释申报

新增一处注释，只有一句，是"为什么必须这样"：

- `src/io/text_spelling.h` 里那一句（沿用旧头原句）：数字是 `%.9g`、名字带单引号、答案文本是输出的一部分所以只有这一处拼法。它说的是这三个函数**为什么必须住在一起、且只住一处**，代码本身说不出来。

`src/session/the_answer.h` 的三行 using 没写注释：上面的 include 已经说了名字从哪来。

## 九、改动清单

| 路径 | 改动 |
| --- | --- |
| src/io/text_spelling.h | 新增 16 行：三个声明 + 那一句注释 |
| src/io/text_spelling.cpp | 新增 21 行：三份实现，逐字搬来 |
| src/session/the_answer.h | include 低层头 + 三行 using；删掉三个声明与那句注释 |
| src/session/the_answer.cpp | 删掉三份实现与不再需要的 `<cstdio>` |
| 12 个 `src/operators_next/*.cpp` + `tests/probes/probe_the_gesture_writes.cpp` | include 改指低层头，`session::` 改 `io::`；`reading_text.cpp` 另加 `session/app_state.h`，`key_writes.cpp` 只换 include |

合计：`git diff --stat` 16 个改动文件、176 增 / 197 删（净减 21 行），外加两个新源文件 37 行。`clang-format` 把 `io::` 这个更短的前缀之后那些语句重新排了版，所以 diff 里有些增删是重排，不是改字；文案字面量一个字符都没动（`--api-json` 与器械正文的比对就是证据）。
