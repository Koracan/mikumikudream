# 03: 会话的算子实现搬到算子层

**What to build:** 会话层今天自带十个算子实现（内容摘要、派生存储读数、相位、行模型、手柄与属性等）。把它们搬进算子层。搬完会话层只剩三份值、落地点与撤销史操作。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] 构建通过；注册表与 `--api-json` 不变
- [x] 读数：会话层里注册实现的调用数归零
- [x] 相关判据原样绿；没有新增一格缓存

## Comments

### 落到算子层的哪一半

`src/session` 里那十份（八份 `.cpp` 加两份头，865 行）搬到 `src/operators/`。它们不能与声明同一份库：`mmdm_operators` 是只链 core 的叶子（`test_143` 逐条守着），而实现要读会话。于是算子层多一份 `mmdm_session_operators`（链 `mmdm_operators` / `mmdm_session` / `mmdm_core` / `mmdm_io`），按模块登记进 `MMDM_MODULE_LIBS`；组合根与模块表那一行 `{"session", session::session_operators}` 一个字没动。跟着改的只有五份文件里的六行 include（三份搬过去的实现、`registration.cpp`、`gui/the_catch_up_seam.cpp`）。

唯一一处改名：`session` 那一份清单头落成 `operators/session_operator_list.h`（求值层搬上来的那一份叫 `operators/operator_list.h`，两份不能同名）。

### 读数（前 → 后）

- `src/session` 里 `set_the_implementation` 的调用：12（8 份文件）→ 0；`src/operators` 里同一个调用：0 → 12。
- `--api-json`：两跑逐字节相同，且与改动前那一份逐字节相同（`a9aa73ed…`）：71 条算子，Visible 56；写面 空集 28 / 文档 26 / 视图 12 / 两者 5。
- 会话库对算子层的依赖没有动（驱动仍是票 05，箭头仍是票 06）：`mmdm_session` 照旧链 `mmdm_operators`。

### 判据改动

- `tests/test_143_the_operator_api_is_a_leaf.py`：只给 `reader_table()` 添了一行 `src\operators\mmdm_session_operators.lib` 与它的理由。判定函数一条没改 —— 它本来就要求新的库写下自己为什么要链声明那一份。

### 搬完之后仍在原处的两处（不在这一票里动）

- `src/session/row_model.h` 里还留着 `row_model_answer` 的声明，而它的定义随文件搬到了算子层。搬之前也没有读者；删声明还是把定义也收掉，属于票 05 那一批。
- `src/operators/session_operator_list.h` 里的 `the_session_row_refusal` 同样没有读者（搬之前就没有）。

### 三样原文（收尾 rebase 到 main `364e1bda`（求值那一票已并）之后、干净树上的一趟）

- `mise run build`：`[OK] …\build\mmdm.exe`
- `mise run test --tier fast --no-build -j 10`：`20261110T104029Z-fast-j10` cases=1493 passed=1493 failed=0 errored=0 skipped=0 unknown=0 => green（dirty=no，`c07b04a2`，exe `6d1ce501…`）
- `mise run test --tier self-test --no-build`：`20261110T104216Z-self-test-j8` cases=402 passed=402 failed=0 errored=0 skipped=0 unknown=0 => green（同一份 exe 字节）

rebase 到求值那一票之后，`src/operators/CMakeLists.txt` 里两个目标各占一段（`mmdm_edit_operators` 在前、`mmdm_session_operators` 在后），叶子那一份一个字没动。
