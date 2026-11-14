# 33: 会话不再调算子（掉头的前提）

**What to build:** 把 `mmdm_session → mmdm_operators` 这条边删掉。它之所以存在，是因为会话里还留着 **7 处按名调用**（`edit_seam.cpp` 6、`gizmo_session_controllers.cpp` 1）与一批只做转发的"门"。发起人（一次用户动作、一段脚本、一条界面动作）上移到宿主。

**Blocked by:** None

**Status:** ready-for-agent

## 这是掉头的**前提**，不是掉头本身

今天的链接图：

```
mmdm_operators                     = 只有 registry.cpp（被当成"声明叶子"） → mmdm_core
mmdm_operator_implementations      = 17 个实现文件            → mmdm_operators, mmdm_core, mmdm_eval, mmdm_session, mmdm_io
mmdm_session                       → mmdm_operators, …（← 这条边是反的）
mmdm_registration                  → mmdm_operators, mmdm_operator_implementations, 全部模块
```

要的形状（票 34 做）：**`mmdm_operators` 就是算子层，声明与实现都在里面，它链会话**；`mmdm_session` 不链算子。所以先把这条反边删掉，否则一合目标就成环。

## 任务

1. 先量：会话里每一处 `OperatorDoor::…call(` 的**发起人是谁**（哪条宿主动作、哪段脚本、哪条界面动作），逐个列出。
2. 把发起上移：这些调用要么由宿主发起，要么由宿主递进来的闭包发起；**会话里一格不留**。
3. 删掉会话里只做转发的"门"（E3 在 `app_session_edit.cpp` 里留过 28 道，实际以今天的树为准）。**不许留转发层。**
4. `src/session/CMakeLists.txt` 里删 `mmdm_operators`。

## 验收（都是原文）

- `grep -rn "OperatorDoor" src/session` → **零行**；
- `grep -n "mmdm_operators" src/session/CMakeLists.txt` → **零行**；
- 链接图：`mmdm_session` 不再出现在 `mmdm_operator_implementations` 的依赖**上游**（贴 CMake 原文）；
- 三样绿 + 整档 1629；件数净增减 ≤ 0；判据只许改读数点。

## Comments

E1 的读数：算子层按名调用 **76 个不同的 `AppSession` 方法**（`timeline_session(` 92 次、`note_refusal(` 26 次、`gizmo(` 21 次最多）——那是"算子看得见会话"的正面证据，留着；这一票删的是**反向**的那 7 处。

E3 的读数：把 919 行搬进实现库、把 193 行门留在会话里，就成环（`session → 门 → implementations → session`）。**门是"会话还看得见算子"的残边**，所以要删的是门。

