# 10: 约束图跟着当前模型

**What to build:** 装进会话的那张约束图、由它派生的控制器、以及图与动作的对账，全部按当前模型回答。图与模型的绑定仍按名字加骨数（换一份模型来读按名拒绝），不改成下标。

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] 一份两模型工程：切到第二个模型，读数报出的约束条数与它的 IK 骨数对上
- [ ] 在第一个模型上改图、切到第二个再切回来：改动还在，第二个模型没有被写进任何一条约束
- [ ] 两条链名字与骨数都相同的两个模型：切过去之后按名字仍能对上（不因为下标不同而拒绝）
- [ ] 撤销一次图改动：只回到当前模型那一步
- [ ] 单个模型时与今天逐格相同

## 今天的样子

图与会话一对一（`src/session/timeline.h:620-621`），派生只从 `scene_.models[0]` 读（`src/session/timeline_ik_graph.cpp:24`、`src/session/timeline_controllers.cpp:50`），对账那几处也按第一个模型（`src/session/timeline_digest.cpp:438`、`src/session/app_session_readings.cpp:94`、`src/session/gizmo_session.h:308`、`src/session/timeline_run.cpp:184`）；`IkGraphDelta::model` 是个恒写 0 的哑字段。

## 判不了什么

- "一份会话里同时存在两张图"不在这一批：面上只承认当前模型，图跟着当前模型走；切换是换一张还是重派生由实现选一条，但两条都必须让上面第 2 条绿。
