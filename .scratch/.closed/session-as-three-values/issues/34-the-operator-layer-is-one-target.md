# 34: 算子层是一层：把 `mmdm_operator_implementations` 并回 `mmdm_operators`

**What to build:** 删掉 `mmdm_operator_implementations` 这个目标。声明（`registry.cpp`）与实现（17 个 cpp）都住进 **`mmdm_operators`**，它链 `mmdm_session`（+ core/eval/io）。**`mmdm_operators` 不是声明叶子。**

**Blocked by:** 33

**Status:** ready-for-agent

## 为什么它从一出现就是错的

这个目标是**为了躲开反箭头**才分出来的：会话链算子（它要调那扇门），实现又要链会话，两个方向一合就成环，于是把实现拆到第二个目标里绕开链接器。**它是一块垫片，不是一个层。**

用户的话：「`mmdm_operator_implementations` 又是什么？这个东西从不应该存在，实现就在 `mmdm_operators` 里。」

## 任务

1. `src/operators/CMakeLists.txt`：把 `mmdm_operator_implementations` 的 17 个源文件并进 `mmdm_operators`；删掉那个目标；`mmdm_operators` 的 `target_link_libraries` 改为 `mmdm_core mmdm_eval mmdm_session mmdm_io`。
2. `mmdm_registration` 里删掉对它的引用（只链 `mmdm_operators`）。
3. 两个器械（`session_state_shape_test` 等）里删掉对它的引用。
4. 因为 `mmdm_operators` 现在链会话，**任何把它当叶子链的地方都要重新审**：`src/registration/CMakeLists.txt`、`src/session/CMakeLists.txt`（票 33 已删）、器械与测试的链接行，逐条贴原文。

## 验收

- `grep -rn "mmdm_operator_implementations" src tests mise.toml` → **零行**；
- `mmdm_operators` 的 `target_link_libraries` 原文里有 `mmdm_session`；
- 链接图无环（贴 CMake 原文或 `cmake --graphviz` 的边）；
- 三样绿 + 整档 1629；件数净增减 ≤ 0。

## Comments

这一票是纯链接/目标层面的重排：**行为零变化**，判据只许改 include 与链接行，期望值一格不动。

票 33 之后才做得成：今天 `mmdm_session` 还链着 `mmdm_operators`，一合并就成环。

