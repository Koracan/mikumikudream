# 14: 0 份模型的会话就是一个会话

**What to build:** 一份模型都没有的会话，要有"带模型的会话"有的一切，**只有语义上真正要求一份模型的那几样例外**（不是"当前实现顺手这么写"）。每一处把 0 份模型当退化情形的地方，逐条判成"语义要求"或"实现遗迹"，遗迹全部收掉。

**Blocked by:** 13

**Status:** claimed

- [ ] 全树清查：每一处"0 份模型"的分支/早退/读数/文案都被点名，并判成"语义要求"或"实现遗迹"
- [ ] 所有"实现遗迹"收掉：0 份模型的会话在同一件事上给出与带模型会话同形状的答案（形状相同，数值当然可以是 0/没有）
- [ ] 语义要求那几样，拒绝时点名"这个场景里没有模型"，并说清要哪一样东西才做得到
- [ ] 判据：一条模块判"0 份模型的会话与带模型的会话在'与模型无关'的那些读数上逐格同形状"，反证能咬

## 为什么

用户的原话：这种"0 份模型的会话没有拾取会话"的存在，说明"0 份模型的会话"还没有被当作一个真正的会话看待。
它应该有一个带模型会话有的任何东西，除了语义上（而不是当前实现导致）要求必须有模型的部分。这一批如果收不干净，
这次重构就是彻底失败。

## 清查的起点（我扫出来的，逐条自己核，别照抄）

`grep -rn 'models\.empty()' src/` = 40 处，另外还有 `!gizmo_.has_session()`、`has_model`、`instances == 0`、
"there is no model yet / no model instance"那一族文案。代表性的几处：

- 装载：`app_session_load.cpp:120`（0 份模型的工程走一条早退分支，跳过"站到某一帧 / adopt / 拾取会话"整套）、
  `:196`（空工程 `release_session()` —— 这一处归票 13）、`:209`（`had` 的语义）；
- 装载期的读数与日志：`timeline.cpp:295/307/313`（`camera_source_` 与"the motion is EMBEDDED: bone keys …"都从
  `project_.models[0]` 取）、`:386`（`meta_.model_name`）、`:403/411`；
- 编辑与键：`app_session_edit.cpp:444`、`app_session_keys.cpp:82/161`；
- 行模型：`row_model.cpp:287`（0 份模型时行表长什么样 —— 时间轴行、镜头行、视图行是不是还在）；
- 世界：`timeline_world.cpp:317`（世界推进的门是否真的需要一份模型）、`timeline_gesture.cpp:11/68/94`、
  `timeline_collapse.cpp:182`、`timeline_controllers.cpp:47`、`timeline_ik_graph.cpp:21`、`timeline_digest.cpp:457/501`；
- 撤销：`timeline_edit.cpp:162/189`（追加/撤销里的 `landed_model` 兜底）、`:437`；
- 装配与像素：`viewport_scene.cpp:898`（0 份模型时装配那句话说"no model instance at all"）、`gizmo_session_ops.cpp:111/1078`；
- 读数：`app_session_readings.cpp:547`。

## 判"语义要求"与"实现遗迹"的尺子

语义要求（可以拒绝、可以缺席）：要一份模型的骨/顶点/形态/约束来算的东西 —— 烘焙一份动作、自证一份产物、
按模型算派生量（骨数/顶点数/几何）、拾取一根骨、写一条骨键、IK 约束图。

实现遗迹（必须与带模型的会话同形状）：拾取会话本身存在、世界那一套（帧/时间/推进的簿记）、撤销与存盘、
时间轴与镜头轨、行模型与视图行、读数里"会话"那一层（`has_session` / `undo_depth` / `profile` / `frame` /
`start_frame` / `end_frame` / `camera` / `appearance` 里与模型无关的那几格）、装载期日志与 meta 的措辞
（0 份模型的装载不该说"第一份模型的动作有几条键"，而该说"这份会话没有模型"）。

## 判不了什么

一份模型的骨/形态/顶点相关的那几格在 0 份模型时的"值"（它们不存在，不是 0）。
