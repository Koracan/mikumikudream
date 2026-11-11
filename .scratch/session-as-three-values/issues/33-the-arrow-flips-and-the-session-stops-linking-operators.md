# 33: 箭头掉头：会话不再链算子

**What to build:** 今天的链接图是 `mmdm_session PUBLIC mmdm_operators`（会话链算子）。**把它反过来**：`mmdm_session` 不再链 `mmdm_operators`；实现那一摊（`mmdm_operator_implementations`）照旧链会话——**算子看得见会话，会话看不见算子**。

**Blocked by:** None

**Status:** ready-for-agent

## 更正（这一票先前写错，已重写）

先前我是拿"链接图里要避开环"当理由，提了一个"把会话的服务下沉成 `mmdm_document`、算子层只链下层"的方案。**那是反的**：整轮要做的就是把 `mmdm_session → mmdm_operators` 掉头成 `mmdm_operators → mmdm_session`，而我那条建议等于把会话再往下一层推、让算子链一个既不是会话也不是值的新层。

E3 撞到的那个环，成因也不是"算子该链下层"，而是：**它把 193 行"门"留在了会话里，那些门又去调实现库**，于是 `mmdm_session → implementations → mmdm_session`。

## 环的正确解法

- 会话**不许直接调实现库**：那些门要么整条搬走（发起人上移到宿主），要么变成一次**按名调用**（走 `mmdm_operators` 里那扇门，而那是声明叶子）。
- 会话**不许再链 `mmdm_operators`**：它不该发起任何算子调用。今天它链着，是因为它还留着 7 处按名调用（`edit_seam.cpp` 6、`gizmo_session_controllers.cpp` 1）与若干"门"。
- 于是三条不变式：**声明叶子只链内核**；**实现层链会话**；**会话不链算子**。

## 任务

1. 删掉会话里那 7 处按名调用：发起人（一次用户动作、一段脚本、一条界面动作）上移到宿主，或由宿主递进来的闭包发起。
2. 删掉会话里那些只做转发的"门"（E3 在 `app_session_edit.cpp` 里留下了 28 道）。**不许留转发层。**
3. `src/session/CMakeLists.txt` 的 `target_link_libraries(mmdm_session ...)` 里删掉 `mmdm_operators`；`src/operators/CMakeLists.txt` 的 `mmdm_operator_implementations` 保留 `mmdm_session`（那是我们要的箭头）。
4. 判据：**链接图里没有 `mmdm_session → mmdm_operators`、没有环**，且 `mmdm_session` 的 TU 里不出现 `OperatorDoor` 的调用（`grep` 原文）。

## 硬要求

- 行为零变化优先：每条提交自己三样绿。
- 不许 friend / 公开转发口 / 临时 accessor。
- 三样绿 + 整档 1629；件数净增减 ≤ 0。

## Comments

E3 的读数（919 行搬走 = 944 行实现 + 193 行门、26/31 签名仍带 `TimelineSession&`）说明：**只搬实现体、把门留在会话里，是搬不动箭头的**。门就是"会话还看得见算子"的那条残边。

E1 的读数：删掉三个上下文类型后有 317 个错误点（86 机械 + 219 结构（14 条事实）+ 12 无法表达），另有**算子层按名调用 76 个不同的 `AppSession` 方法**全部编得过——那 76 个调用是"算子看得见会话"的正面证据，也是这一票之后要逐个换成"值 + 服务"的清单。

