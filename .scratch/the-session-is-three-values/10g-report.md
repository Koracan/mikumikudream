# 10g 报告：影子树回正名（删 `_next`）

分支 `stageii/10g-the-shadow-trees-take-their-names`，基线 `27fc6808`，代码终态 `c4ec7c26`（这份报告是它之后的一条 scratch 提交）。

| 提交 | 内容 | 体量 |
| --- | --- | --- |
| `0044b8c4` | 第 1 条：三个目录接过产品的名字，指向它们的每一个指针跟着走 | 185 files, +621/−621 |
| `9a695626` | 第 2 条：schema 去掉迁移期那个词 | 1 file, +1/−1 |
| `c4ec7c26` | 第 3 条：ADR-0028 里指行模型的那一处 | 1 file, +1/−1 |
| 本报告 | `.scratch/` 下这一份 `.md` | 1 file |

## 零、六条读数

| # | 判据 | 读数 |
| --- | --- | --- |
| 1 | `git grep -n '_next' -- src CMakeLists.txt cmake` | **空**（rc=1）；`git grep -n 'mmdm.api.next' -- src docs` 也空（rc=1） |
| 2 | `--api-json` 72 / 111 条名字不变，唯一差异是 `schema` 那一格 | **是**：cli 72 条、gui 111 条名字逐个相同；两份 JSON 除那一行外逐字节相同（第一节贴了两份 `diff`） |
| 3 | 器械、四档、pack | 器械 `instrument done steps=483 failures=0`；fast **134** 绿；self-test **383** 绿；full **196** 绿；`mise run pack` 绿（zip `9566307e…`） |
| 4 | 同一枚 exe、同一输入两次逐字节相同 | **相同**：`--api-json` 两次、`--smoke-test` 两次、`--picture` 两次（PNG 1232225 字节，`7e45e55a…`） |
| 5 | 纯改名：`git diff` 里没有第三样东西 | **184 个文件逐个验证**：把九条替换打到基线那份上，与新那份逐字节相同（第四节） |
| 6 | `mise run build` / `mise run lint` | 两条都 exit 0 |

## 一、第 1 条：三个目录、三个目标、include 前缀、注释里的路径

### 改的是九种拼法，一种不多

| 旧拼法 | 新拼法 | 基线里的处数（`.scratch`、`third_party` 不计） |
| --- | --- | --- |
| `operators_next` | `operators` | 376 处 / 110 文件 |
| `session_next` | `session` | 141 处 / 80 文件 |
| `host_next` | `host` | 67 处 / 28 文件 |
| `MMDM_CLI_NEXT_SOURCES` | `MMDM_CLI_SOURCES` | 2 处 / 1 文件 |
| `MMDM_SESSION_NEXT_SOURCES` | `MMDM_SESSION_SOURCES` | 2 处 / 1 文件 |
| `MMDM_OPERATORS_NEXT_SOURCES` | `MMDM_OPERATORS_SOURCES` | 2 处 / 1 文件 |
| `MMDM_HOST_NEXT_SOURCES` | `MMDM_HOST_SOURCES` | 3 处 / 1 文件 |
| `MMDM_NEXT_PROJECT_FILE_INTERNAL_H` | `MMDM_OPERATORS_PROJECT_FILE_INTERNAL_H` | 2 处 / 1 文件 |
| `mmdm.api.next/2` | `mmdm.api/2` | 1 处 / 1 文件（第 2 条那条提交） |

前三条覆盖目标名（`mmdm_session_next` 等）、目录名（`add_subdirectory(src/session_next)`）、include 前缀（`#include "session_next/view.h"`）与注释里点的路径（`session_next/bone_overlay.h` 那一族，`src/` 里 7 行、5 个文件）。`mmdm_python_host` 一个字节没动。

### 顺带删掉的两处大写 `_NEXT`（判断，写在票面字面之外）

判据 1 的 grep 是小写 `_next`，所以有五处大写标记它照不到；票面 Comments 那句"留着它等于在仓库里留一句'这是新东西，旧的还在'"照样管它们：

- 四片 CMakeLists 的源文件清单变量：`MMDM_{CLI,SESSION,OPERATORS,HOST}_NEXT_SOURCES` → 去掉 `NEXT_`。它们点名的正是这三棵树自己的源码清单。
- `src/operators/project_file_internal.h` 的 include guard：`MMDM_NEXT_PROJECT_FILE_INTERNAL_H` → `MMDM_OPERATORS_PROJECT_FILE_INTERNAL_H`。仓里这条约定是 `MMDM_<目录>_<文件>_INTERNAL_H`（`MMDM_HOST_PYTHON_SCRIPT_INTERNAL_H`、`MMDM_CONTROL_CONTROL_PORT_INTERNAL_H` 两处都是这个形状），而 `NEXT` 那个词就是这里该说的目录名。

删完之后 `git grep -n '_NEXT' -- src CMakeLists.txt cmake` 也空了（rc=1）。这两笔仍在"改名 + CMake 行"里，不是第三样东西；要严格照票面字面，这两笔可以单独退掉，判据 1 的读数不受影响。

### 没动的三样

- **命名空间**：早就是 `mmdm::session` / `mmdm::operators` / `mmdm::host`，一个都不改。
- **散文里的"影子树 / 新层"**：那不是 `_next`，是另一件事（顶层 CMakeLists 那句"影子树：新会话层、新算子层、新宿主层"仍然成立），本票不碰。
- **`scripts/lint/source_hygiene.py` 的 `NEXT_LAYERS` / `in_next_layer` / `next_layer` 这几个名字**：它们说的是"冠词那两条判据只管哪三片目录"，不是路径。**只改了那一个元组的三条路径**（`("src/session/", "src/operators/", "src/host/")`）——不改这一处，改名之后冠词判据会一片都不扫，而且是静悄悄地不扫。

### 这一条不改变任何输出

改完（schema 还没动）先跑了一遍两个前端：`--api-json` 与基线那两份 **`cmp` 无输出**（cli `c4305f51…`、gui `a99f81af…`，后者与 10c3/10c4 两份报告记的是同一枚）。也就是说第 1 条这条提交的产物与基线逐字节相同。

## 二、第 2 条：schema

`src/host/api_document.cpp:19` 一处：

```diff
-const char kApiJsonSchema[] = "mmdm.api.next/2";
+const char kApiJsonSchema[] = "mmdm.api/2";
```

`/2` 是这份表的版本，前面那个词是迁移期的临时标记；旧产品那一条号已经随旧层消失，所以 `/2` 不与任何东西撞名。

### 两份 `--api-json` 的 `diff`（改前 vs 改后）

命令行那枚（72 条）：

```diff
2c2
<   "schema": "mmdm.api.next/2",
---
>   "schema": "mmdm.api/2",
```

界面层那枚（111 条）：

```diff
2c2
<   "schema": "mmdm.api.next/2",
---
>   "schema": "mmdm.api/2",
```

两份 `diff` 都只有第 2 行。字节数：cli 65724 → 65719，gui 83290 → 83285，两边都少 5 个字节（`.next` 那五个字母）。名字、次序、其余每一格逐字节相同：`set(schema)` 之外两块 dict 相等、顶层键次序相等、算子名字表 `nb == na` 为 `True`（72 条 / 111 条）。sha256：cli `c4305f51…` → `2cb8beaa…`，gui `a99f81af…` → `d275ccc9…`。

## 三、第 3 条：文档

全仓只有一处 `docs/` 把 `_next` 当现状写：

```diff
-两块视图读同一份会话侧的行模型（`src/session_next/row_model.h`：身份、层级、这一行在哪些帧有键）
+两块视图读同一份会话侧的行模型（`src/session/row_model.h`：身份、层级、这一行在哪些帧有键）
```

（`docs/adr/0028-layout-and-row-model.md:5`，实际改动只是那一段路径。）

`.scratch/` 下 83 份 `.md` 里也有 `_next`，一个字都没改：那是历史报告，改了就等于把当时的读数改写成今天的读数。ADR-0061 里那句 `mmdm.api/24` → `/25` 同理不动——它记的是那一版的决定。

## 四、"没有第三样东西"

```
$ git diff --shortstat -M 27fc6808 c4ec7c26
 186 files changed, 623 insertions(+), 623 deletions(-)
```

186 = 142 个重命名 + 40 个改动 + 2 个新增 + 2 个删除（`src/operators/families.cpp` 与 `src/session/CMakeLists.txt` 改动行太多，git 没把它们认成重命名，按整份记：46 + 9 行）。

那 39 个改动过的文件（不在三片目录里，是指向它们的 include 行、CMake 行与两行注释）：

```
 CMakeLists.txt                                     |  8 ++--
 benchmarks/two_models_one_move.py                  |  2 +-
 scripts/lint/source_hygiene.py                     |  2 +-
 src/cli/CMakeLists.txt                             | 10 ++---
 src/cli/birth_view.h                               |  2 +-
 src/cli/main.cpp                                   | 10 ++---
 src/cli/script_entry.cpp                           | 14 +++---
 src/cli/session_gesture.cpp                        | 20 ++++-----
 src/gpu_render/bone_overlay_layer.cpp              |  2 +-
 src/gpu_render/bone_overlay_layer.h                |  2 +-
 src/gpu_render/offscreen_frame.cpp                 |  2 +-
 src/gpu_render/offscreen_frame.h                   |  2 +-
 src/gpu_render/render_core.h                       |  4 +-
 src/gui/CMakeLists.txt                             |  6 +--
 src/gui/call_entry.cpp                             |  8 ++--
 src/gui/interface_structure.cpp                    |  4 +-
 src/gui/interface_support.cpp                      |  2 +-
 src/gui/interface_support.h                        |  6 +--
 src/gui/interface_time.cpp                         | 10 ++---
 src/gui/interface_viewport.cpp                     |  8 ++--
 src/gui/interface_window.cpp                       |  2 +-
 src/gui/main.cpp                                   |  4 +-
 src/gui/operator_table.cpp                         | 34 +++++++-------
 src/gui/picture_probe.cpp                          |  4 +-
 src/gui/probes.cpp                                 |  2 +-
 src/gui/script_entry.cpp                           |  6 +--
 src/gui/smoke.cpp                                  |  2 +-
 src/gui/structure_view.h                           |  4 +-
 src/gui/viewport.h                                 |  4 +-
 src/gui/window.cpp                                 | 10 ++---
 src/gui/window.h                                   |  8 ++--
 src/gui/window_gesture.cpp                         | 10 ++---
 tests/probes/probe.h                               | 52 +++++++++++-----------
 tests/probes/probe_the_batch.cpp                   |  2 +-
 tests/probes/probe_the_edit_writes.cpp             | 10 ++---
 tests/probes/probe_the_gesture_writes.cpp          | 16 +++----
 tests/probes/probe_the_gizmo.cpp                   |  8 ++--
 tests/probes/probe_the_graphs.cpp                  | 12 ++---
 ...t_428_the_range_shrinks_and_the_cursor_stays.py |  2 +-
 39 files changed, 158 insertions(+), 158 deletions(-)
```

（39 而不是 40：第 40 个是 `docs/adr/0028-layout-and-row-model.md`，落在第 3 条那条提交里；`src/host/api_document.cpp` 整份被认成 `R`，schema 那一行计在那一条重命名上。）

### 比"看 diff"更硬的证明：184 个文件逐个重放

脚本：对整支 `27fc6808..c4ec7c26` 里动过的每一对（旧路径, 新路径），把九条替换打到基线那份字节上，再与新那份逐字节比。

```
files compared: 184
files that differ by anything other than the nine substitutions: 0
```

184 = 142 重命名 + 40 改动 + 2 对（`families.cpp`、`session/CMakeLists.txt`）按目录名配的对。也就是说：整支 623 增 / 623 删里的每一行，都只差那九种拼法里的一个；没有缩进、没有重排、没有换行变化、没有一处顺手改写。

## 五、读数原文

```
$ git grep -n '_next' -- src CMakeLists.txt cmake ; echo rc=$?
rc=1
$ git grep -n 'mmdm.api.next' -- src docs ; echo rc=$?
rc=1
$ git grep -n '_NEXT' -- src CMakeLists.txt cmake ; echo rc=$?
rc=1
```

剩下还带 `_next` 的都是英文里的 next，不是这条路：`scripts/h2_compare.py` 的 `_next_pow2`、`tests/probes/probe_the_world.cpp` 的 `the_next_frame`、`tests/test_01_python_home.py` / `test_02_python_embed.py` / `test_05_portable_data.py` 里四个 `…_next_to_the_exe…` 用例名，以及 `third_party/bullet-2.76` 自己的 `m_next`。

```
$ ./build/shadow_tree_runs.exe | tail -2
probe=batch done steps=16 failures=0
instrument done steps=483 failures=0
```

| 档 | 读数 | 结果文件 |
| --- | --- | --- |
| fast | `passed 134, failed 0, errored 0, skipped 0, unknown 0` | `build/test-results/20261114T011754Z-fast-j10.txt` |
| self-test | `passed 383, failed 0, errored 0, skipped 0, unknown 0` | `build/test-results/20261114T012301Z-self-test-j10.txt` |
| full（先 `mise run portable-build`，再 `--no-build`） | `passed 196, failed 0, errored 0, skipped 0, unknown 0` | `build/test-results/20261114T013536Z-full-j10.txt` |

三档都是 `exit 0`、`dirty=no`、`stale=no`、`@c4ec7c26`、`exe-sha256=b3a7ae03e1c9b619fc7ade9cfdefd3395556e6c29b7cd22e46a210d6ebc96b1d`。full 那一趟的跑法：`mise run portable-build` 绿（`build/portable-build/mmdm.exe`）之后 `mise run test --tier full --no-build -j 10`。

```
$ mise run pack
[OK] the zip is built: build/dist/MikuMikuDream-0.1.0-win64-portable.zip
[INFO]   77 entries, 29467214 bytes, sha256=9566307eb87f704e3270434d3f5ca7c97de12fb2a87350537b367dc3223d3292
```

同一枚 exe、同一输入两次：

| 输入 | 两次 | 值 |
| --- | --- | --- |
| `mmdm.exe --api-json` | 相同 | `2cb8beaa…` |
| `mmdm_gui.exe --api-json` | 相同 | `d275ccc9…` |
| `mmdm_gui.exe --smoke-test` | 相同 | `041832b5…`（与 10c4 报告记的是同一枚） |
| `mmdm_gui.exe --picture pic-N.png` | 相同 | 1232225 字节，`7e45e55a…`（与 10e 报告记的是同一枚） |

`--picture` 两趟的 stdout 只差回显的那个文件名（`path="pic-1.png"` / `path="pic-2.png"`），画出来的字节逐字节相同。

```
$ mise run build   → [OK] build/mmdm.exe（exit 0）
$ mise run lint    → [lint] python scripts/lint/source_hygiene.py --all（exit 0）
```

## 六、留给下一票的（都不是本票的活）

- 散文里的"影子树 / 新层"那套词：改名之后它们说的仍是同一批目录，但"影子"这个比喻的时机已经过去。这属于措辞，不属于 `_next`。
- `scripts/lint/source_hygiene.py` 的 `NEXT_LAYERS` / `in_next_layer` / `next_layer` 三个名字（不是路径，见第一节"没动的三样"）。要改就是那条判据自己的词汇，一处三行。
