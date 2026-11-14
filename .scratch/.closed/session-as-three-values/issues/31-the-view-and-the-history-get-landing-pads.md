# 31: 视图与史也有落地点，写面的形状就是返回类型

**What to build:** 今天只有 (s        ) => Q + s + QLandTheEdit(s        ) => Q + s + Q（编辑数据）。把视图与史也补成落地点，并让"写面的形状是返回类型"真正落地（(s        ) => Q + s + QAnswerWith(s        ) => Q + s + Q 壳在，**0 个实现体**用它；写面还在 (s        ) => Q + s + QOperatorResult::the_edits(s        ) => Q + s + Q）。

**Blocked by:** None

**Status:** ready-for-agent

## 实测（票 07b 在 (s        ) => Q + s + Qcd464fcc(s        ) => Q + s + Q 上量的）

- 声明表 **51 行** = 48 个 (s        ) => Q + s + QSessionRows::run_*(s        ) => Q + s + Q（48/48 收 (s        ) => Q + s + QAppSession&(s        ) => Q + s + Q）+ 3 个自由读数。
- 按"能不能只靠三份值算出来"分：读 **8**、单值写 **24**、需要派生存储的动作 **3**、宿主/工程/导出/物理 **15**、播放 **1**。
- 缺的机器：没有视图与史的落地点（(s        ) => Q + s + Qtake_the_view(s        ) => Q + s + Q 只是 TimelineSession 的方法）；(s        ) => Q + s + QAnswerWith(s        ) => Q + s + Q 0 个实现体；(s        ) => Q + s + Qset_the_implementation(s        ) => Q + s + Q 只认 (Params, ReadingContext&) 与 (Params, WritingContext&)。

## 任务

1. **P2**：视图与史各有一个落地点（(s        ) => Q + s + QLandTheView(s        ) => Q + s + Q / (s        ) => Q + s + QLandTheHistory(s        ) => Q + s + Q 或一个合起来的类型），由调用者递进来；门在实现返回后、手势收尾前落值。**落地点不写史**（ADR 0061）。
2. **P3**：24 行单值写改成 (s        ) => Q + s + QAnswerWith<...>(s        ) => Q + s + Q；删 (s        ) => Q + s + QOperatorResult::the_edits(s        ) => Q + s + Q；注册处按 (s        ) => Q + s + Qthe_write_face(s        ) => Q + s + Q 算；加 (s        ) => Q + s + Qstatic_assert(s        ) => Q + s + Q。

## 一条要给清的判断（别整锅端）

那 15 行里**有几行改的其实是三份值**（模型与动作在 (s        ) => Q + s + QEditData(s        ) => Q + s + Q 里：(s        ) => Q + s + Qadd_model(s        ) => Q + s + Q / (s        ) => Q + s + Qdelete_model(s        ) => Q + s + Q / (s        ) => Q + s + Qmove_model(s        ) => Q + s + Q / (s        ) => Q + s + Qopen_motion(s        ) => Q + s + Q / (s        ) => Q + s + Qopen_camera(s        ) => Q + s + Q）。先逐行量"它改的是三份值里的哪一份、还是宿主事实"，给一张表：

- 改三份值的 → 留着，做成 (s        ) => Q + s + QAnswerWith<...>(s        ) => Q + s + Q；
- 改宿主事实的（工程文件、导出作业、渲染设备、物理档）→ 离开声明表（票 14 后半）。

**不许一次把 15 行全搬走**：那会把 (s        ) => Q + s + Qadd_model(s        ) => Q + s + Q 这类按名可调的编辑从脚本里删掉，而它们本来就是编辑。

## 硬要求

- 一条提交一件事，每条自己三样绿；先出表与顺序，我点头再动手。
- 不许出现 (s        ) => Q + s + Qconst AppSession&(s        ) => Q + s + Q 作为新签名；不许 friend/转发口/临时 accessor；不许两个签名并存过夜。
- (s        ) => Q + s + Q--api-json(s        ) => Q + s + Q 变了要解释并带版本（今天 (s        ) => Q + s + Qmmdm.api/26(s        ) => Q + s + Q）。
- 判据只改读数点；件数净增减 ≤ 0。

## Comments

来源：票 07b 的第一步报告第 4 节（它按"撞到先动别的票就停下来上报"停下，没有硬吞）。它的拆解表把 P2/P3 排在 P1/P4/P5 之前，我按它的顺序把 P2+P3 立成这一票。

