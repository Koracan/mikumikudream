# 03: 会话的算子实现搬到算子层

**What to build:** 会话层今天自带十个算子实现（内容摘要、派生存储读数、相位、行模型、手柄与属性等）。把它们搬进算子层。搬完会话层只剩三份值、落地点与撤销史操作。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 构建通过；注册表与 `--api-json` 不变
- [x] 读数：会话层里注册实现的调用数归零
- [x] 相关判据：链接图普查那条整条删掉（见下），其余原样绿；没有新增一格缓存

## Comments

### 落到算子层的哪一半

`src/session` 里那十份（八份 `.cpp` 加两份头，865 行）搬到 `src/operators/`。它们不能与声明同一份库：声明那一摊（`mmdm_operators`）只链内核，而实现要读会话——合进那一份，声明就得链会话，会话又链它，构成立刻成环。于是算子层多一份 `mmdm_session_operators`（链 `mmdm_operators` / `mmdm_session` / `mmdm_core` / `mmdm_io`），按模块登记进 `MMDM_MODULE_LIBS`；组合根与模块表那一行 `{"session", session::session_operators}` 一个字没动。跟着改的只有五份文件里的六行 include（三份搬过去的实现、`registration.cpp`、`gui/the_catch_up_seam.cpp`）。

唯一一处改名：`session` 那一份清单头落成 `operators/session_operator_list.h`（求值层搬上来的那一份叫 `operators/operator_list.h`，两份不能同名）。

### 读数（前 → 后）

- `src/session` 里 `set_the_implementation` 的调用：12（8 份文件）→ 0；`src/operators` 里同一个调用：0 → 12。
- `--api-json`：两跑逐字节相同，且与改动前那一份逐字节相同（`a9aa73ed…`）：71 条算子，Visible 56；写面 空集 28 / 文档 26 / 视图 12 / 两者 5。
- 会话库对算子层的依赖没有动（驱动仍是票 05，箭头仍是票 06）：`mmdm_session` 照旧链 `mmdm_operators`。

### 判据处置：删，不是改（打回后重做）

上一版给 `reader_table()` 添了一行，让新库「登记在案」——那是拿判据去维持两处同步。哲学那条是「为了比较两处是否一致而写的判据，说明已经有两处」，处置是删掉副本。于是：

- 删 `tests/test_143_the_operator_api_is_a_leaf.py` 整条：4 例、279 行、两张理由表（读者 8 行 / 非读者 6 行）。不改成别的普查，不补替代。
- 删 `tests/test_142_operators_install.cpp` 的 `MODULE` 自报行，与 `tests/instrument_self_report.py` 里只读它的 `TAG_MODULE` / `modules()`：它是器械自己印的、与安装表同形的副本，没有一条判据读它的名字与条数；`--api-json` 里没有这一行，产品与版本都不用动。
- `tests/test_141_the_sources_say_it.py` 里那句「现在由谁拦：链接集合那一族（test_143 / test_144）」改写成今天的事实：没有判据，由构建结构保证 —— 实现要读会话，回填进声明那一份就成环，构建直接红。
- 表里那 8 条「这条边为什么必须在」的正当去处是声明那条边的同一处（CMake 那一行旁边的注释）；那是票 20 / 22 手里的 CMake，不在这一票的射程里，理由已逐条交给调度。

### 净增减（快档件数）

- 前 1493（`20261110T113611Z-fast-j5`，同一份树上删判据之前）→ 后 1489（`20261110T115300Z-fast-j5`），差额 **−4**，全部来自删掉的这条判据：这一轮重构票里的第一笔负账。
- 它原来保证的约定今天由什么保证：
  - 「声明那一摊只有声明、实现不进它」——CMake 里两个目标的成环事实。`build.ninja` 里 `src\operators\mmdm_operators.lib` 的依赖闭包只有 `src\core\mmdm_core.lib`，而 `src\core\mmdm_core.lib` 连一条 `||` 都没有；链回来的那条边不存在：`src\session\mmdm_session.lib`、`src\operators\mmdm_session_operators.lib`、`src\operators\mmdm_edit_operators.lib` 都链 `mmdm_operators`，而 `mmdm_operators` 不链它们任何一份。回填就成环，构建直接红。
  - 「用得到算子的库都链声明那一摊」——少了就会编不过或链不上，编译器替人看着。
  - 「哪些层不认算子」——没有判据，接受。

### 搬完之后仍在原处的两处（不在这一票里动）

- `src/session/row_model.h` 里还留着 `row_model_answer` 的声明，而它的定义随文件搬到了算子层。搬之前也没有读者；删声明还是把定义也收掉，属于票 05 那一批。
- `src/operators/session_operator_list.h` 里的 `the_session_row_refusal` 同样没有读者（搬之前就没有）。

### 三样原文（rebase 到 main `46e5cb6e`、干净树 `987fe5b7` 上的一趟）

- `mise run build`：`[OK] …\build\mmdm.exe`（这一趟没有编译请求：产物已是最新）
- `mise run test --tier fast --no-build -j 5`：`20261110T115300Z-fast-j5` cases=1489 passed=1489 failed=0 errored=0 skipped=0 unknown=0 => green（dirty=no，exe `c3ef216f…`）
- `mise run test --tier self-test --no-build`：`20261110T115534Z-self-test-j8` cases=402 passed=402 failed=0 errored=0 skipped=0 unknown=0 => green（同一份 exe 字节）
- `--api-json`：两跑逐字节相同，且与改动前那一份逐字节相同（`a9aa73ed…`）。

rebase 到求值那一票之后，`src/operators/CMakeLists.txt` 里两个实现目标各占一段（`mmdm_edit_operators` 在前、`mmdm_session_operators` 在后），声明那一份（`mmdm_operators`）一个字没动。
