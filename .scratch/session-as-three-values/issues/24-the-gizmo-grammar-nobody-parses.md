# 24: 没人解析的那套把手语法

**What to build:** 删掉两处只有声明与定义、没有任何调用者的函数：(s        ) => Q + s + Qparse_gizmo_op(s        ) => Q + s + Q（`src/session/gizmo_session.cpp:233`）与 (s        ) => Q + s + Qgizmo_op_syntax_text(s        ) => Q + s + Q（`src/session/gizmo.cpp:465`）。它们的读者是上一轮删掉的那条探针（`run_gizmo_session`），探针走了，语法还在。

**Blocked by:** 07（它在动 `gizmo_session.h` 一带，等它那批落地再做，免得白解冲突）

**Status:** ready-for-agent

- [ ] 先量：这两个函数各自多少行；它们独占的类型与分支（解析出来的 `GizmoOp` 种类、语法说明那几句、只为它们存在的辅助函数）
- [ ] 删的时候连根拔：只被它们用的种类与辅助一起删；`GizmoOp` 自己仍被活代码构造，留着
- [ ] 三样绿；`--api-json` 两跑逐字节不变；件数净增减 ≤ 0（这一票是纯删，应当是 0 或负）

## Comments

实测（`22f88469`）：(s        ) => Q + s + Qparse_gizmo_op(s        ) => Q + s + Q 全树 2 处命中（声明 + 定义），(s        ) => Q + s + Qgizmo_op_syntax_text(s        ) => Q + s + Q 同样 2 处；同族的 (s        ) => Q + s + Qcombine_drag_results(s        ) => Q + s + Q 有 2 处活调用者，**不要删**。

来源：票 05b 的收尾报告（它删了 `run_edit_op` 却没动这套语法，理由正当：那是另一处的事）。

