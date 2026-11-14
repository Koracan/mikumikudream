# 01: 每一格都有家

Status: 等用户点头。点头之前不进票 02，也不动一行源码。

四份普查是本表的附件，逐格的写者/读者清单在那里：

| 附件 | 范围 | 格 |
| --- | --- | --- |
| `census/A1-app-session-and-project-layer.md` | AppSession、项目层、借条、宿主面定义面 | 66 |
| `census/A2-the-timeline-object.md` | 时间线对象（TimelineSession） | 25 |
| `census/A3-the-gizmo-object-and-the-values.md` | 手柄对象与三份值自身 | 58 |
| `census/A4-the-cross-cuts.md` | 跨切：重复、死格、结果、链接面读数 | 40 行（不重复计数） |

## 口径与总数

格 = 一行一个数据成员声明（成员变量、struct 字段）。函数、访问器、`constexpr`/`static const` 常量、`using` 别名不算。

总数 **149** = A1 66 + A2 25 + A3 58。A4 的 54 格是四个 owner（AppSession 14 + ProjectLayer 9 + TimelineSession 25 + GizmoSession 6）的子集，它的 40 行是跨切项，不与上面相加。

六种去处的分布（按四份附件主表逐行数出来的）：

| 去处 | 格 | 说明 |
| --- | --- | --- |
| 编辑数据 | 19 | 全是三份值自身的格（EditData 及其子值） |
| 视图 | 27 | 三份值自身 25 + `ProjectLayer::playing_` + `TimelineSession` 一格 |
| 编辑史 | 7 | EditStack 与 UndoEntry 自身的格 |
| 派生存储 | 10 | 时间线的驻留键、解析图缓存、IK 半边读数等 |
| 宿主面 | 37 | 渲染设备、导出线程表、画面、判词两格、存盘点、会话代号、跑的方式、派生存储与画面判词的持有者 |
| 删 | 49 | 借条六格、十一格"结果搬运"、两本日志、死副本、三处缝线、装载观察、自证 |

与旧读数的差（都重测过）：

- `AppSession` 14 格，与旧读一致。
- "抽象会话在借条里被读 14 次，其中 13 次 `static_cast<AppSession&>` 下转"——**今天已是零**：那个 `mmdm::Session` 在 `16840012` 被删，`static_cast<AppSession` 全仓零匹配。同一缝上剩下的抽象是 `SessionLender`：四个虚函数、69 处引用、23 个文件。
- "借条形参位约 256"——实测 262（`WritingContext &` 91 + `ReadingContext &` 171），差 +6。
- "时间线的读数结构里有一批副本与死副本"——坐实：`TimelineRun` 一个结构 85 个字段，其中 66 个全仓零触碰，另有一整套世界读数格零触碰。

## 结果（不该进三份值）

| 结果 | 今天几处 | 去处 |
| --- | --- | --- |
| 装载那一刻的观察 | `format_note_`、`reference_note_`、`frame_note_`、`carrier_`（7 字段自证）、`TimelineRun` 的 6 个装载格 | 回那一步的答案，格删 |
| 某一步的拒绝文本 | `last_error_`（33 处读者）、`AppOutcome::message` 与 `AppVerdict::message` 两份 | 随答案走；判词只留最近一句 |
| 判词里搬运的十一格 | `generation`、`notes`、`product_summary`、`export_progress`、`file_path`、`file_source`、`file_from_queue`、`log_line`、`view_nav`、`help_kind`、`help_payload` | 回答案，判词只剩 `status` + `message` |
| 自证类 | `from_project()`（读"format 标签非空"）、`ProjectEvidence::record_end/live_end` | 删 |
| 上一跑那一半的读数 | `ik_half_`、`ik_half_totals_`（读者零）、`evaluations_` 的样本格 | 前两格进派生存储并补键（`ik_half_totals_` 直接删） |
| 判据伸进产品的手 | `export_hold_taken_`（只服务 `$MMDM_EXPORT_HOLD`） | 与它服务的那趟判据一起删 |
| 一次调用的副本 | `SessionBorrow::surface_/operator_name_`、`HostSessionLender::surface_` | 删（属于那一次调用） |
| 两本日志 | `TimelineSession::log_`、`GizmoSession::log_`、`timeline_log_seen_` | 删；拒绝文本已在答案里 |

## 重复（留哪一处）

| 事实 | 几处 | 留哪一处 |
| --- | --- | --- |
| 会话代号 | `ProjectLayer::session_generation_` 与 `TimelineSession::session_sequence_`（后者一格两个名字） | 留工程层那一格；时间线那一格降回"这份值自己的序号"，不许再叫 `session_generation` |
| 物理档 | `EditData::profile_`（恒 builtin）、`ProjectSessionOptions::profile`（文档叶）、`world_profile_`、`meta_` 五格 | 见下面裁决一 |
| 子步 | 文档叶 `session().substeps`（读者零）、`meta_.substeps`（世界键读它） | 留文档叶，世界键改读它 |
| 派生存储与画面与判词的持有者 | 会话上三条 const 引用 + 宿主三格；另有 `temporary_session.cpp` 一台无窗宿主 | 留宿主；"一台宿主一份" |
| 手里那张画面 | `AppSession::the_picture_` 与 `SessionHost::the_picture_` | 留宿主 |
| 判词 | `AppSession::the_verdict_` 与 `SessionHost::verdict_` | 留宿主 |
| 在不在播 | `ProjectLayer::playing_` 与 `gui/time_view.h:364` | 见裁决二 |
| 帧缓存计数 | `DerivedStore` 的 `frames_asked/answered` 与 `TimelineSession::cache_hits_/misses_` | 留存储那一对 |
| 解析图缓存 | 存储的 `parsed_graphs` 与会话的 `derived_graphs_`（键是资产指针） | 两格都进存储，键改成身份 |
| "谁在问" | 六份（借条两处、借条源两处、口上一叠、读数上下文一格） | 留每个绑定自己那一格 |

"三处为够到会话而缝的线"点名完毕，去处都是删：`ProjectLayer::Hosting::the_operator_session`（`project_layer.h:23`）、`GizmoSession::the_operator_session_`（`gizmo_session.h:445`）、`GizmoSession::playback_runs_`（`gizmo_session.h:448`，唯一读点 `gizmo_session_ops.cpp:151`）。

## 死格（点名的，附证据在附件里）

| 死格 | 判据 |
| --- | --- |
| `EditHistory` 整类（`values_`、`cursor_`） | 全仓零实例化，与 `EditStack` 重复 |
| `SavePoint::value` | 零构造、零读者 |
| `ReadingContext::restore` | 零写点；13 处读全在一个永远走拒绝的算子里 |
| `TimelineRun` 的 66 个字段 | 全仓零触碰（含整套世界读数格、`carrier` 死副本） |
| `ik_half_totals_`、`log_parse_problems_` | 各自 accessor 零调用 |
| `write_the_profile`、`write_the_model_static` | 两个写门零调用者（前者的"格"见裁决一：不是死格，是家找错了） |
| `GizmoSession::log_`、`timeline_log_seen_` | 无可执行的读者 |

四个 owner 的 54 格里没有一格是"零写者"的；真正的零写格在借条上（`ReadingContext::restore`）。

## 裁决

下面七条我按自己的判断落定，票 02 照它做；三条标了"要你拍板"的，等你一句话改。

一（要你拍板）、档位是编辑数据。文档叶 `ProjectSessionOptions::profile` 是唯一家（它今天已经在 `EditData` 里，也已经在工程文件里），换档是一次编辑（进身份、进撤销、进文件）；`EditData::profile_` 那份解析出来的内容与 `profile_identity_` 删，解析结果进派生存储、按名字键；`AppSession::profile_choice_` / `physics_profile_` / `TimelineSession::world_profile_` / `meta_` 的五格删。理由：`"同一份内容同一份字节"` 要求盘上的字节是编辑数据的函数，而今天存盘用的是运行期那一格（`timeline_edit.cpp:441`），也就是宿主状态渗进了文档字节。

二（要你拍板）、`playing` 是视图。理由：它由 `play_pause` 那条算子写，算子只收三份 const 值，而六种写面里只有"写视图"容得下它；`View` 已经装着 `panels`、`display`、`overlay` 这类"此刻怎么看"的格，播放是同一族。另一条说得通的去处是宿主面的"跑的方式"，但那样 `play_pause` 就得绕过算子改宿主，破了"会话只能从算子调用口被读写"。

三（要你拍板）、判词由宿主从返回的答案写，口的形参里没有判词。spec 的原话是"判词在宿主，由口写"；我建议把"由口写"改成"由口交出、宿主收下"，因为口一旦拿宿主那一格当形参，它就同时认识宿主面了，而那正是这一轮要拆的耦合。今天 6 处读 `the_last_verdict().generation` 的读者在新形状里读的就是那一步的返回值，所以没有第二处需要知道"内层调用落下了没有"。

四、`project_path_`、`save_point_`、`session_generation_` 是宿主面：它们不进任何字节产物，且同一处装载/保存写它们。把 `project_path_` 当编辑数据会让"同一份内容存到两个路径"变成两份内容。

五、派生存储与画面与判词：每台宿主唯一持有。`mmdm python` 那条路不是"第二个持有者"，是"第二台宿主"（它今天自己造存储/画面/判词/借条源/检查点监听者，只差一扇窗）。

六、求值器与姿态表进派生存储（世界已经在那里，且有预算与淘汰）；`assets_` 也进派生存储，但记一笔：它的键是盘上文件（路径 + 字节），不是三份值的身份——存储的契约因此写成"按它算出来的那一份东西的身份"。

七、`preview` 留视图，`substeps` 进编辑数据（它改求值结果），`frame_cache` 进宿主面（它只改快慢，不改字节）。`frame_cache` 因此离开工程文件。

## 票 02 的清单（裁决落地）

1. 档位：接上文档叶 `ProjectSessionOptions::profile`（存盘写它、读它回来）；删 `EditData::profile_` 与 `profile_identity_`；删会话上那四格；解析按名进派生存储。
2. 子步：世界键改读 `edit_.project().session().substeps`，删 `meta_.substeps`。
3. 会话代号：`TimelineSession::session_sequence_` 改名降级，六个键改读值的身份；`timeline.h:549` 那个同名 accessor 删。
4. `playing` 搬进 `View`；`gui/time_view.h:364` 那一份降为读者。
5. 删死格：`EditHistory` 整类、`SavePoint::value`、`ik_half_totals_`、`log_parse_problems_`、`TimelineRun` 的 66 个死字段、两本日志。
6. 结果回答案：三个装载 note、`carrier_`、`last_error_`、判词十一格。
7. 两个写门：`write_the_profile` 接上（或者与 1 一起消失）；`write_the_model_static` 若真无人用，删。
8. 判据按红处置：票 02 会让一批判据红，红的删、不改造（票 03 统一做，票 02 只贴红清单）。

## 这一票没有改动任何源码

`git status` 只有本目录下未跟踪的报告。

八、A2 剩下两条不单列裁决，一并落定：`the_channel_is_behind_the_picture_` 与它描述的姿态通道同住派生存储（帧缓存关着时它是唯一答案，不能靠比较换掉）；`derived_graphs_` 进存储时键改成资产身份，地址作键那条风险不许跟着搬。

## 附件里的存疑已全部收口

A1 六条、A2 八条、A3 七条、A4 六条，收口结果就是上面七条裁决与下面这张去向表。若你同意七条，四条附件里不再有悬着的格。
