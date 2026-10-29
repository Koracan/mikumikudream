# 14: 0 份模型的会话就是一个会话

**What to build:** 一份模型都没有的会话，要有"带模型的会话"有的一切，**只有语义上真正要求一份模型的那几样例外**（不是"当前实现顺手这么写"）。每一处把 0 份模型当退化情形的地方，逐条判成"语义要求"或"实现遗迹"，遗迹全部收掉。

**Blocked by:** 13

**Status:** resolved

- [x] 全树清查：每一处"0 份模型"的分支/早退/读数/文案都被点名，并判成"语义要求"或"实现遗迹"（见下面的清查表）
- [x] 所有"实现遗迹"收掉：0 份模型的会话在同一件事上给出与带模型会话同形状的答案（形状相同，数值当然可以是 0/没有）
- [x] 语义要求那几样，拒绝时点名"这个场景里没有模型"，并说清要哪一样东西才做得到
- [x] 判据：一条模块判"0 份模型的会话与带模型的会话在'与模型无关'的那些读数上逐格同形状"，反证能咬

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


## 清查表

行号是起点 `a482b641` 上的。三档：语义要求（要一份模型的骨/顶点/形态/约束来算）、实现遗迹（与有没有模型无关的那件事，收掉）、
归票 13（同一处事实的另一半，那条分支在改，本票不碰）。

### 装载

| 出处 | 今天的行为 | 判成什么 | 为什么 |
| --- | --- | --- | --- |
| `app_session_load.cpp:120` | 0 份模型的工程走一条早退：换会话、`release_session`、清键选择，跳过"站到某一帧 → 问视口像素 → adopt"整套 | 实现遗迹 → 收掉（与带模型同一条装载） | 一份工程里有几份模型与"它是不是一份会话"无关；早退让 0 份模型的工程少了视口像素检查与拾取会话 |
| `app_session_load.cpp:196` | 早退分支里的 `gizmo_.release_session()` | 归票 13 | 那条分支正在删这三处绑定，本票不碰 |
| `app_session_load.cpp:209` | `had` 用"上一份场景里有没有模型"给新建工程的回答选两句话 | 实现遗迹 → 收掉（一句话） | 新建工程之后的事实与上一份场景有几份模型无关 |
| `app_session_load.cpp:254` | `do_add_model` 的守卫读拾取会话 | 归票 13 | 票面点名了它：装第一份也走这道门 |
| `app_session_load.cpp:443`–`466` | `do_import_model` 先接上拾取会话再追加、失败回滚 | 归票 13 | 同上 |
| `app_session_load.cpp:500` | 装动作："这个场景没有模型可挂动作" | 语义要求 | 动作是某一份模型的动作 |
| `app_session_load.cpp:663` | 打开工程的回答：0 份时不说 reference，说"0 model instance(s)" | 不是遗迹（同一句的两种取值） | 它说的就是"这个场景里有几份" |
| `app_session_load.cpp:800` | 烘焙导出在 0 份模型时拒绝 | 语义要求 | 烘焙把一份模型的动作塌成纯 FK |
| `app_session_load.cpp:1377` | 镜头轨导出的回答说"no model had to be named" | 不是遗迹 | 那道门本来就不点名模型 |
| `timeline.cpp:295` | 镜头轨来源 = `project(<第 0 份模型的动作来源>)` | 实现遗迹 → 收掉（这份工程文件；没有镜头键时为空） | 镜头轨是场景的，它的来源不是某一份模型的动作文件 |
| `timeline.cpp:307` `309` | 装载日志的 bone keys / morph keys 取第 0 份模型 | 实现遗迹 → 收掉（场景合计） | 场景级日志不替某一份模型说话；合计在 0 份时是 0，两种情形同一个形状 |
| `timeline.cpp:313` | 自证要一份模型的骨与顶点才能复现一份动作 | 语义要求 | 复现用的是那一份模型的骨与顶点 |
| `timeline.cpp:357` | 0 份模型时也说"文件里没记来源" | 实现遗迹 → 收掉（0 份时说"这份工程有 0 份模型，没有可复现的动作"） | 拒绝的理由要说真的那一句 |
| `timeline.cpp:386` | `meta_.model_name = 第 0 份模型的名字` | 实现遗迹（部分）→ 这一格留着，改读"装载之后会话站着的那一份"（0 份时为空） | 它与 `state.model_name` 是同一个读法（`test_60` 判这两道门逐格对账）；收掉的是拿它当会话那一格用：gizmo 装载日志与两处探头日志原来打印"model ''"，改成报份数 |
| `timeline.cpp:403` | 装载日志说"model '<第 0 份>' (N bones, M vertices) x K instance(s)" | 实现遗迹 → 收掉（一句：K model instance(s), frames …） | 同一份日志对 0 份与 N 份要同形 |
| `timeline.cpp:411` | 有模型时才报 skin 那一格 | 语义要求 | skin 是那次蒙皮的耗时，没有模型就什么都没蒙 |
| `timeline.h:666` | `from_project()` 读"工程文件里记过几份模型" | 实现遗迹 → 收掉（读装载请求自己的 project_load_path） | 事实是"这一份会话从一份工程文件开出来"，0 份模型的工程也开自文件 |
| `timeline_edit.cpp:162` `189` | 撤销/重做之后"落到的模型"在场景空时报 0 | 实现遗迹 → 收掉（报越界 = 没有落到的模型） | 0 不许冒充"没有" |
| `timeline_edit.cpp:396` | 挪工程那一段记录的守卫，注释说"铺开它会让 from_project() 说这是一份工程" | 实现遗迹（措辞与依赖）→ 注释改掉，守卫留 | 守卫的理由是"没有记录可挪"，不是 from_project() |
| `timeline_edit.cpp:437` | 拒绝里列出场景的顺序，0 份时是 `none` | 语义要求 | 点名的那个入口本来就要求一份存在的模型 |
| `timeline_edit.cpp:667` | 存盘的"空就补一份" | 反证缝（默认恒假） | 只有测试注入才打开，为往返那条判据的反证 |
| `timeline_edit.cpp:749` `750` | 存盘日志的 bone/morph keys 取第 0 份模型 | 实现遗迹 → 收掉（场景合计） | 同装载日志 |
| `timeline_edit.cpp:865` | 越界时"没有模型就没有末尾可删" | 语义要求 | 删的是某一份模型最后一帧上的键 |

### 行模型与视图行

| 出处 | 今天的行为 | 判成什么 | 为什么 |
| --- | --- | --- | --- |
| `row_model.cpp:287` | 0 份模型时行表只有工程那一行 | 实现遗迹 → 收掉（工程根 + 场景的镜头那一行；那一行的构造抽成一处，两种表共用） | 镜头轨是场景的，0 份模型时它照样有行，带模型时它也有 |
| `row_model.cpp:289`（`project_only`） | 一格说"这份表只剩工程" | 实现遗迹 → 删（schema /3 → /4） | 它与 `has_model=false` 是同一事实的两处来源，而这名字本身把 0 份模型当成退化 |
| `row_model.cpp:228` | 行身份的说明："project:0 是 0 份模型剩下的那一行" | 实现遗迹 → 收掉（工程根 / 镜头道） | 表的形状变了，这句跟着说真的 |
| `app_session_rows.cpp:31` | "没有这一行"的拒绝列的是一份带模型的表的行 | 实现遗迹 → 收掉（根行说"模型的，或 0 份模型时工程的"） | 同一句要覆盖两种表 |
| `app_session_rows.cpp:48` `69` | 形态行/控制器行的选择守卫读拾取会话 | 实现遗迹 → 删 | 有这两族的行就说明场景里有模型，拾取会话永远在 |
| `app_session_rows.cpp:84` | 镜头行不进选择 | 语义要求 | 会话的选择是骨、形态与模型，镜头轨不在这几格 |
| `app_session_rows.cpp:89` | 工程那行的拒绝说"工程那一行就是整份行模型" | 实现遗迹 → 收掉 | 现在表里还有镜头那一行 |

### 世界与手势

| 出处 | 今天的行为 | 判成什么 | 为什么 |
| --- | --- | --- | --- |
| `timeline_world.cpp:317` | "世界站在游标上"要求场景里有模型 | 实现遗迹 → 收掉 | 世界那一套（帧、推进、重建）是会话的簿记；0 份模型时它照样有帧号与游标 |
| `timeline_gesture.cpp:11` | IK 半场在 0 份模型时早退 | 实现遗迹 → 收掉（那个循环本来就是空的） | 早退不改变任何一个数，只把 0 份当成退化 |
| `timeline_gesture.cpp:68` | `republish_the_frame` 在 0 份模型时拒绝 | 实现遗迹 → 收掉 | 把这一帧再算一遍与有几份模型无关 |
| `timeline_gesture.cpp:94` | 拖动帧要一份模型 | 语义要求 | 候选姿态是某一份模型的一根骨的旋转 |
| `timeline_collapse.cpp:182` | 折叠控制器要一份骨架 | 语义要求 | 折叠写的是那一份模型的骨键 |
| `timeline_controllers.cpp:47` | 建控制器要一份骨架 | 语义要求 | 链是从那一份模型的骨与 PMX IK 认出来的 |
| `timeline_ik_graph.cpp:21` | 建 IK 图要一份模型的 PMX IK | 语义要求 | 图从那一份模型的 PMX IK 派生 |
| `timeline_digest.cpp:457` `501` | 装 IK 图要与那一份模型的骨名/骨数对账 | 语义要求 | 对账的另一半是那份模型 |
| `timeline_run.cpp:187` | dump 里 `ik_graph_driven_frames` 取第 0 份，0 份时是 0 | 语义要求 | 那是"装进来的那一张图"的读数，图属于一份模型 |

### 编辑与键

| 出处 | 今天的行为 | 判成什么 | 为什么 |
| --- | --- | --- | --- |
| `app_session_edit.cpp:444` | 选骨在 0 份模型时拒绝，话是"there is no model yet" | 语义要求（措辞收掉：点名"这个场景里没有模型"） | 骨下标是某一份模型的骨 |
| `app_session_edit.cpp:465` `506` `524` `591` `643` `753` `862` `939` `1096` `1138` `1192` `1195` `1200` `1209` `1230` `1244` `1278` | `!gizmo_.has_session()` 一串守卫与读数，说"还没有会话 / 操作会话没接上（那是缺陷）" | 实现遗迹 → 收掉（要模型的那几处改成按名说"这个场景里没有模型、要哪一样"；纯读数那几处去掉守卫） | 拾取会话永远在；差的从来不是会话 |
| `app_session_edit.cpp:1082` | 骨那几格的本领在越界时返回 | 语义要求 | 那一根骨属于某一份模型 |
| `app_session_keys.cpp:82` | 写控制器值在 0 份模型时说"没有会话" | 语义要求（措辞收掉） | 值住在某一份模型的控制器轨道或骨键里 |
| `app_session_keys.cpp:161` | 写键曲线在 0 份模型时说"没有会话" | 语义要求（措辞收掉） | 曲线属于某一份模型某一条键 |
| `app_session_view.cpp:209` | appearance 拒绝里的"this session has no model instance, so there is no geometry to assemble" | 实现遗迹 → 删（走不到：有会话就一定 attempt） | 那句话在说一件已经不成立的事 |
| `app_session_view.cpp:584` | `pixel_of` 的守卫读拾取会话 | 实现遗迹 → 收掉（改判模型） | 骨的世界位置是骨的，读数本身是会话的 |
| `app_session_view.cpp:637` | 拾取相机那一格在 0 份模型时缺席，注释写"0 份模型的会话没有拾取会话" | 实现遗迹 → 收掉（0 份模型的工程也接拾取会话；注释改掉） | 这正是用户点名的那一处 |
| `edit_seam.cpp:193` | 还原一条骨键时那一份模型不在就返回 | 语义要求 | 骨键住在某一份模型的动作里 |

### 装配与拾取

| 出处 | 今天的行为 | 判成什么 | 为什么 |
| --- | --- | --- | --- |
| `viewport_scene.cpp:446` | execute 模式的 `--model` 必填 | 语义要求 | 几何来自那份模型的蒙皮结果 |
| `viewport_scene.cpp:873` | 0 份模型时不建骨骼叠加层 | 语义要求 | 叠加层画的是某一根骨 |
| `viewport_scene.cpp:898` | 装配日志点名第 0 份模型 / 0 份时说"no model instance at all" | 实现遗迹 → 收掉（只说份数） | 场景级日志不替某一份说话，两种情形同形 |
| `gizmo_session_ops.cpp:111` `1078` | 拖动与回车要一份模型 | 语义要求 | 两者都要那一份模型算出来的骨世界位置与键空间 |
| `gizmo_session.cpp:615` | execute 模式的拾取要 `--model` | 语义要求 | 拾取的是那份模型算出来的骨位置与蒙皮顶点 |
| `app_session_readings.cpp:547` | `dump_bones` 要一份模型 | 语义要求 | 交出去的是一份骨架 |
| `physics_probe_operator.cpp:504` `522` `684` | execute 模式自己按文件造一份单模型场景 | 语义要求 | 没有模型就没有刚体、骨与要采样的动作 |

### 读数与窗口

| 出处 | 今天的行为 | 判成什么 | 为什么 |
| --- | --- | --- | --- |
| `session_state.cpp:251` | `model_reference` 的门是"有会话" | 实现遗迹 → 收掉（门改成"当前模型在"） | 那一格说的是当前模型的 reference；0 份时它是空串在冒充"没有" |
| `app_session.cpp:647` | 当前模型缺席时按 `index` 0 读 reference | 实现遗迹 → 收掉（读挪进 present 分支） | 0 不许冒充"没有" |
| `app_session.cpp:628`–`670` | 与模型无关的那几格（帧、时间轴、撤销、profile、渲染器、选择、候选）两者都报 | 不是遗迹 | 已经是同形；`test_285` 逐格钉住 |
| `gui/window_probe.cpp:1213` | `--shot` 在 0 份模型时拒绝拍照 | 实现遗迹 → 收掉 | 一份 0 模型的窗口本来就能拍；拒绝的理由是"验收要一张带模型的图"，那是器械自己的事 |
| `gui/structure_view.cpp:213` `220` `379`、`gui/time_view.cpp:557` `572`、`gui/properties_panel.cpp:431`、`gui/window_probe.cpp:349` | 控件按 `has_model` 决定有没有选中项、显示不显示模型那一格 | 语义要求 | 选中的是某一份模型的一行骨/形态，显示的是当前模型的名字与路径 |

### 这一票新增的判据

`tests/test_285_a_session_with_no_model_is_a_session.py`：两份工程由产品自己写出来（一份有一份模型、一份 0 份，带同一条镜头轨），
两处会话开在同一台没有界面层的宿主上，判 `state` 的格子集合与"与模型无关"的那几格逐格相同、行表两边都有镜头那一行且键帧
就是盘上那条轨、`appearance` 两边都是一帧；反证注入 `$MMDM_ROW_MODEL_ZERO_MODEL_IS_A_PROJECT_ONLY=1` 把"0 份模型的表只剩
工程那一行"塞回去，第二条必红并点名丢掉的是镜头那一行。



## Comments

落地：main `d0c6f105`（分支提交 `a3dd60a4`）。清查表在本文末尾那一节（实施方写的，60+ 行，一行一处，
三档：语义要求 / 实现遗迹 / 归票 13）。

### 主控独立复核（我自己跑的一趟，不看它的读数）

    0 份模型的会话：has_session=True has_model=False instances=0 model_index=None from_project=… end_frame=0
                    state 的格子 34 个；appearance ok=True upload_frame=0 upload_vertices=0（一帧照旧在）
                    pick(400,300) -> [FAIL] viewport pick (400, 300): this scene holds no model - picking wants the
                                     bone world positions a model's skeleton …（按名拒绝，什么都没动）
    装一份模型之后：  instances=1 model_identity=#1 has_model=True undo_depth=1
                    state 比 0 份时**只多这六格**：model_identity / model_index / model_name / model_path /
                    model_reference / motion_path
    （合并 13/16 之后整条快档：cases=2156 passed=2156 failed=0 errored=0 skipped=0 unknown=0 => green）

### 收掉的遗迹（要点，逐条前后读数在清查表里）

- 0 份模型的**工程**不再走一条跳过视口像素 / adopt / reference 注记的早退分支；
- 会话级日志与 meta 不再替第 0 份说话（镜头轨来源 `project(<这份工程文件>)`、bone/morph keys 报场景合计、
  装载日志报份数而不是"第 0 份的名字与骨数"）；
- `from_project()` 从"工程里记了几份模型"改成"这次装载是不是自文件"；`landed_model` 的 `0` 兜底改成越界；
- 行模型：0 份模型也有**镜头那一行**（`camera:0`，键帧就是盘上那条轨），`project_only` 那格删掉；
- 17 处 `!gizmo_.has_session()` 与"还没有会话"的措辞：要模型的改按名拒绝并点名要哪一样，纯读数的去掉守卫；
  `read_pose` / `pose_if_computed` / `morph_weight` 拆成"没有会话"与"没有模型"两句；
- `model_reference` 那一格的门从"有会话"改成"当前模型在"（0 份时**缺席**，不是空串）；
- 世界与手势不再要求一份模型；装配日志报份数；`--shot` 不再拒绝 0 份模型的窗口。

### 新的判据

`tests/test_285_a_session_with_no_model_is_a_session.py`（5 臂）：两份由产品自己写出来的工程（1 份 / 0 份，同一条镜头轨）
开在同一台没有界面层的宿主上，判 state 的格子集合与"与模型无关"的那几格逐格相同、行表两边都有镜头那一行、
appearance 两边都是一帧。反证：`MMDM_ROW_MODEL_ZERO_MODEL_IS_A_PROJECT_ONLY=1` 把"只剩工程那一行"塞回去 → 第二条红。

### 还欠一处（我复核时撞见的，已另派）

窗口面板的措辞还在把 0 份模型当退化：`properties_state` 印的是 `model ''`（空名字而不是"没有模型"），
`properties_pose` 说的是 `no model yet: this scene holds 0 model instance(s) - import a PMX …`（"yet" 那口气）。
读数本身同形状，话没说到位。这一处的收尾记在票 15。
