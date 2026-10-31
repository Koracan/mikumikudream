# 07: 会话与装载请求都不再持有模型路径

**What to build:** 装载请求与会话上那两对"模型路径 / 动作路径"消失。一份模型的来源与它动作的来源各只写一处，都写在实例上；工程文件从实例序列化，"工程那一段优先、实例兜底"那条优先级规则随之删除。

**Blocked by:** 00, 06

**Status:** resolved

- [x] 装载请求里没有任何一份模型的路径；会话里那两格不存在
- [x] 一份模型的来源与它动作的来源都写在实例上，工程文件从实例序列化
- [x] 工程文件仍然往返：同一份工程存了再读是一个固定点
- [x] 装载与保存里不再出现"按第 0 份写来源"的特例
- [x] 反证：把"第 0 份"那一处特例加回去，往返判据必红

## 今天的样子

装载请求带着一对路径，会话也各存一份，于是"这个会话是从哪来的"有两处来源，读的时候还有一条优先级规则。工程那一侧已经逐模型（每段各带身份、来源、动作、约束图），但动作来源只写在工程那一段上、实例上没有；保存时来源按"第 0 份才写"落盘，镜头来源那一格也从第 0 份上取。

## 判不了什么

工程格式版本要不要涨（现有版本已经放得下这些）。旧工程里没有来源那一段的形状：照旧缺席。


## Comments

落地：main `0654f8c0`（两个 commit：`388dd298` 主体，`b100dc0e` 修主控退回的那一条）。

### 改了什么

- `TimelineRequest` 去掉 `model_path` / `motion_path`（现在以 `int start_frame` 开头）；`GizmoSessionRequest` 同样去掉那一对。
  装载只有一个模型入口 `TimelineSession::load_the_model`（读文件、发身份，来源由实例自己记）；组合只有一个地方
  `open_and_load(session, request, files)`（开会话 → 装模型 → 装 `--ik-graph` → 装动作 → 装镜头轨 → `finish_the_load`），
  `timeline_dump` / 两个 `timeline_*` 入口 / 三个 gizmo 入口 / python 入口都走它；`--model`/`--motion` 只剩命令行参数这一身份。
- `TimelineSession::open` 里"按请求把模型/动作装进第 0 份"的两支删掉（含 `scene_.models[0].motion_source = request.motion_path`）。
- `AppSession::model_path_` / `motion_path_` 删掉（十几处写入一起消失），四处在读数之外**还在读**的地方改读当前实例的
  `source_of_the_current_model()`。
- 工程文件逐段从实例序列化（`fill_project_document`），"工程那一段优先、实例兜底"与"只有第 0 份写动作来源"两条规则一起消失。
- 组合带来的两个装载期事实收进一处：命名帧的两个注入与 shrink 在"装载完成"那一刻跑**一次**；钉住的末尾不被镜头门推后。

### 主控退回的那一条（`b100dc0e`）

第一版装载之后 live 末尾只取**第 0 份**的键（`true_max_key_frame(kTheModelTheSessionIsBornOn)`），还把会话级的数写进第 0 份的
`Motion::max_frame`。两份动作分别结束在 30 与 40 时，装回来 live=30、文件记录 40，于是下一次存盘写 `end_live=30`，
**往返不是固定点**。我复核时撞到的读数：住着的会话 `end_frame=40`，装回来 `end_frame=30 / load_end=40`，
`rt1.json` 与 `rt2.json` 差在 `/scene/timeline/end_live` 40→30。

修法：`TimelineSession::live_end_frame()` = **每一份实例自己的键**（骨/形态/IK/控制器）与镜头轨里最大的那一帧；工程装载用它；
"把会话级末尾写进第 0 份 `max_frame`"那句删掉。同一 commit 里它还补掉了自己第一刀的两处回归（动作门漏说 carrier 判词、
装载期注入跑两遍 —— `test_36` 在 `388dd298` 是 1/5，现在回到 5/5）。

### 原始读数（主控独立复核，合并后在 main 上重跑）

    new_project → import_model(collision-pair) → open_motion(…collision-pair.vmd)
                → import_model(pendulum) → select_bone(index=0, model=#2) → open_motion(…pendulum.vmd)
                → save_project(rt1) → open_project(rt1) → save_project(rt2) → save_project(rt3)
    rt1.json 4416 bytes sha256 9df724b07bd0daa5… （三份逐字节相同）
    rt2.json 4416 bytes sha256 9df724b07bd0daa5…
    rt3.json 4416 bytes sha256 9df724b07bd0daa5…
    装回来：instances=2 model_identity=#1 start_frame=0 end_frame=40 load_end=40

    grep -rn 'model_path_|motion_path_' src/ -> 0
    grep -rn 'index == 0|request_.model_path|request_.motion_path' src/session/timeline*.cpp -> 0
    剩下 21 处 request.model_path/motion_path 全是另外两个"点名文件"的请求结构（EditRequest、ViewportSceneRequest），
    既不是会话也不是装载请求。

### 判据侧

`tests/test_248_a_multi_model_project_survives_the_round_trip.py` 新增"每一段自己的来源"用例与
`TheLiveEndIsTheLargestKeyTest`（3 条：前提、live 末尾是最大的键帧、存-读-存是固定点）；反证（把"只看第 0 份"加回去）
两条必红。主控合并后复核 `test_248|36|20|268|282|283|284|63` 共 `cases=80 passed=80 => green`。

### 判不了什么

工程格式版本要不要涨（现有版本放得下）；旧工程里没有来源那一段的形状（照旧缺席）。
