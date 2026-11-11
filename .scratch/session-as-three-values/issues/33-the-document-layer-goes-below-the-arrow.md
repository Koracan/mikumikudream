# 33: 文档层落到箭头下面（举动的实现才可能只靠值活着）

**What to build:** 把今天住在 `TimelineSession` 里的**服务**（求值、世界、解析资产、派生存储、撤销栈、工程文件读写、时间线那套）连同三份值一起，落到**算子层下面**成一个独立目标（暂名 `mmdm_document`）；`mmdm_operator_implementations` 只链它，**不再链 `mmdm_session`**。

**Blocked by:** None

**Status:** ready-for-agent

## 为什么（实验 E3 的读数，不是推测）

实验 E3 把 `app_session_edit.cpp`（919 行）真的搬到算子层并编过，读数：

- 31 条函数里 **26 条签名仍收 `TimelineSession&`**（`GizmoSession&` 15、`DerivedStore&` 1、`bool playing` 1），**0 条是纯三份值函数**；——**实现体搬了地方，会话类型没离开签名，只是从第 0 个形参挪到第 5 个**。
- 编到第 3 轮出现 **链接成环**：`mmdm_session` 要链 `mmdm_operator_implementations`，而后者本来就链 `mmdm_session`。静态库靠链接器重复解开，所以"绿"，但**箭头不是转向，是成环**。
- **没有判据看着这个环**：`tests/src_read_audit.py` 不许判据读 `src/` 文本，`grep mmdm_operator_implementations tests/*.py` 一条都没有，于是 1490 例全绿与结构成环同时成立。

结论：**只搬实现体不行**。实现体之所以要 `TimelineSession&`，是因为它要的服务都在 `TimelineSession` 里；服务不下来，签名就干净不了。

## 任务

1. 把 `TimelineSession` 的服务面**原样**下沉成 `mmdm_document`（行为一行不改，只动目标边界与命名空间归属）：求值、世界与求值器、解析资产缓存、派生存储、撤销栈、工程文件读写、时间线求值。
2. `mmdm_operator_implementations` 的 `target_link_libraries` 里删 `mmdm_session`，加 `mmdm_document`；`mmdm_session` 反过来链 `mmdm_document`。**验收是链接图里没有环**（贴 `cmake --graphviz` 或 CMake 文件原文）。
3. `AppSession` 仍然持有三份值；它不再持有"服务"。

## 硬要求

- **行为零变化**：这一票只改目标边界、include 与命名空间；判据只许改 include 路径与类型名，**期望值一格不动**。
- 一条提交一件事，每条自己三样绿。
- 不许为编过而加 friend / 转发口 / accessor；若某处只能靠 friend 编过，**停下上报**（那说明服务还没切干净）。
- 三样绿 + 整档 1629；件数净增减 ≤ 0。

## Comments

E1 的读数与这条一致：删掉三个上下文类型后 317 个错误点里 **219 是"结构"**，去重成 **14 条事实**，其中 `surface`/手势现场/`ViewportSite` 是"这一次调用的现场"（调用者手里），其余全是**会话或宿主里的一格**——也就是这一票要搬下去的那些服务。

另一条读数：算子层今天按名调用 **76 个不同的 `AppSession` 方法**（`timeline_session(` 92 次、`note_refusal(` 26 次、`gizmo(` 21 次最多），全部编得过。服务下沉之后，这 76 个调用才可能逐个换成值与服务。

