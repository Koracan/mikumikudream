# 02 报告：三份值补全并去重（在旧树上做）

分支 `stageii/02-the-three-values`，基线 `47470fbf`。本票全部改动都在这一条分支上，主检出一个字节没动。

提交（一次提交一个概念）：

| sha | 提交 |
| --- | --- |
| `2b985d17` | core: the edit data drops the profile cell and the two dead write gates |
| `7f52ac57` | session: the profile and the substeps are the document cells and the run record loses its dead cells |
| `ba46cd6d` | session: the timeline value keeps its own sequence and the project layer keeps the session generation |
| `2504c24f` | session: whether the timeline plays is a cell of the view |
| `e3b9a711` | session: the results of a step travel with its answer and the verdict keeps one sentence |
| `3c5918fd` | session: the derived graph, the frame counts and the cache counters keep one home in the store |
| `c30e9611` | session: a new document is born on the run mode the host shape derives |
| `0e2dd42c` | session: the profile of a new document is the one its shape names |
| `b6f77b51` | criteria: the view probe counts the cells it still carries |
| `46f7b9b7` | scratch: the three values say what they now hold and what stayed red |

规模：`61 files changed, 643 insertions(+), 1197 deletions(-)`（其中 `src/session/edit_history.h/.cpp` 89 行整份删）。

## 一、逐条落地

### 裁决一 / 清单 1：档位是编辑数据

删掉的格与门：

- `EditData::profile_`、`EditData::profile_identity_`（`src/core/edit_data.h` 两格）、`write_profile()` 身份叶与两个构造函数里的 profile 形参（`src/core/edit_data.cpp`，-`EditData::compute()` 的 children 从 5 份降到 4 份 —— 少一个 child 是允许的行为变化）。
- `TimelineRun::profile_request/profile/profile_origin/profile_handover/profile_sha256`（原 `src/session/timeline.h:349-353`）。
- `AppSession::profile_choice_`、`AppSession::physics_profile_`（原 `app_session.h:745,746`）与 `profile_choice()` accessor；`set_profile` 从"记一个名字"改成"就地换档"。
- `TimelineSession::world_profile_`（原 `timeline.h:904`）。
- `write_the_profile`（原 `edit_data_write.h:119` / `.cpp:340`，零调用者）。

现在唯一家：

- 文档叶 `ProjectSessionOptions::profile`：`src/core/project_value.h:24`。
- 存盘写它：`src/session/project_file.cpp:149`；读盘写回它：`src/session/project_file.cpp:452`；存盘那一处只写 `project.session()`，不再从会话上抄一份：`src/session/timeline_edit.cpp:427`。
- 解析出来的 `PhysicsProfile`：派生存储 `DerivedStore::ProfileSlot`，键是文档叶那串名字 — `src/session/derived_store.h:184-189`；唯一解析入口 `TimelineSession::the_resolved_profile()` — `src/session/timeline_world.cpp:84`。
- 换档是一次编辑：`TimelineSession::switch_profile` 把 `profile` + `substeps` + 档位声明的 gravity 一次写进文档，值没动就不压格（`src/session/timeline.cpp` 的 `switch_profile`）；文档身份包含这两格 — `src/core/project_value.cpp`（`payload.text(session_.profile); payload.i64(session_.substeps);`）。

### 裁决七（前半）/ 清单 2：子步

- 世界的键读文档叶：`src/session/timeline_world.cpp:115` `resolve_physics_inputs(the_resolved_profile(), options.substeps, edit_.project().gravity())`；世界每拍走几步读同一格（`continue_the_world_one_beat`）。
- 删 `TimelineRun::substeps`；存盘不再用运行期那一格覆盖它。

### 清单 3：会话代号只剩工程层

- 删 `timeline.h` 那个同名 accessor `session_generation()`（原 `:549`）。
- `session_sequence_` 改名降级成"这份值自己的序号"：`the_value_sequence_`（`src/session/timeline.h:807`），accessor `the_value_sequence()`（`:464`），唯一推进点 `begin_a_new_value_sequence()`（`src/session/timeline.cpp:180`）。
- 它那六个键改读新名字或值的身份：帧缓存 `timeline_frame_cache.cpp:21`、每帧记名 `timeline_digest.cpp:603,622`、`frame_state` 判据 `timeline.cpp:904`、产物证据 `edit_seam.cpp:77`、行模型 `readings.cpp:28,32`、`AppStateStamp` `readings.cpp:45`（`app_state.h:90` 的 `the_value_sequence`）。
- `GizmoGesture::session_generation` 一并改叫 `the_value_sequence`，于是"会话代号"这个名字全仓只剩工程层那一族：`ProjectLayer::session_generation_`（`src/session/project_layer.h:53`），写点 `note_the_generation_moved`（`project_layer.cpp:19`），读者 `AppSession::session_generation()`。

### 裁决二 / 清单 4：在不在播进视图

- 删 `ProjectLayer::playing_` 与它的两扇门；`playing` 成为视图的一格：`src/session/view.h:103`（格）、`:81`（读者）、构造形参 `view.h:65`、身份 `view.cpp` 的 `write_playback`。
- 写门只有一条 `write_the_playback`（`src/session/view_write.cpp`），写者是 `AppSession::note_the_playback`（`app_session.h`）；读者 `AppSession::playing()`（`app_session.h:507`）；拾取会话问的是同一格（`project_layer.cpp`）。
- `src/gui/time_view.h:364` 那一份降为读者：唯一写点 `time_view.cpp:560` 落的是 `refresh(state, rows, playing)` 交进来的那一格，参数来自 `session.playing()`（`interface_reading_operators.cpp:473`、`interface_input_operators.cpp:535`），控件没有第二条路写它。

### 清单 5：死格

| 死格 | 删了什么 |
| --- | --- |
| `EditHistory` 整类 + `SavePoint`（含 `SavePoint::value`） | `src/session/edit_history.h/.cpp` 两份文件整份删（89 行；CMake 是 GLOB，无需改） |
| `TimelineSession::ik_half_totals_` | 格、`IkHalfTotals` 类型、accessor、五处 `+=`（`timeline_gesture.cpp`） |
| `TimelineSession::log_parse_problems_` | 格与唯一写点 `note_the_graph_parse_problem` |
| `TimelineRun` 的 66 个零触碰字段 | 逐字段删；另外 6 个"只写不读/只被日志读"的（`ok`、`camera_track_source`、`camera_keyframes`、`edit_graph`、`ik_graph_text_bytes`、`ik_graph_text_sha256`）也一起删 —— 两本日志死后它们成了零读者，留着就是我自己新造的 dead cell。剩下的 7 格是 `start_frame`、`end_frame`、`step_seconds`、`physics_advanced`、`preview`、`world_start`、`time_base`（`src/session/timeline.h:346-354`） |
| 两本日志 | `TimelineSession::log_`（+ accessor，108 处语句）、`GizmoSession::log_`（+ `note()` + `drain_timeline_log()` + `timeline_log_seen_`，约 45 处） |
| 只有一句"它留在会话里"的散文 | `carrier_stays_in_the_session_text()`（零调用，且那句话已不成立） |

### 清单 6：结果回答案

| 结果 | 现在的家 |
| --- | --- |
| 某一步的拒绝文本 | `TimelineFrameSample::problem`（`src/session/timeline.h:277`）：`go_to`/`advance` 写它，10 个读者改读那一步交回来的 sample |
| 装载那一刻的观察（三个 note） | `AppSession::ProjectLoadNotes`（`app_session.h:658`），`load_project` 用形参交出，`open_project` 的答案直接用 |
| 装载的自证（`carrier_`） | `open(..., CarrierVerdict *)` / `load_motion_into(..., CarrierVerdict *)` 的出参 → `AppOutcome::carrier`（`app_session.h:330`），两处装载答案用它说一句；写回缝不再重复装载那一句（三条 `apply_*` 少一个形参，`EditOutcome` 少三格，那三格本来零读者） |
| 判词里搬运的十一格 | 删；`AppVerdict` 只剩两格（`app_session.h:418-421`），写它的只有 `finish`（`the_answer.cpp:59-60`） |

读者改读答案：

- `src/gui/session_executor.cpp` 两处"从判词抄一份"的整段删（答案自己带着 `result.record` 里那几格）。
- 两处"内层调用落了没有"的探针（`the_last_verdict().generation`）改成窗口自己那一格：`window.the_inner_command_landed()`，立旗点在 `land_the_inner_answer` / `run_named_action` / `run_the_session_operator`（`src/gui/shell.cpp`）。

成员表（结果类不进三份值）：

```
struct AppVerdict { std::string status; std::string message; };            // 2 格
struct AppOutcome { ...; CarrierVerdict carrier; };                        // 装载那一步的自证
struct TimelineRun { start_frame end_frame step_seconds physics_advanced
                     preview world_start time_base };                      // 7 格，全是宿主面
```

### 清单 7：两个写门

- `write_the_profile`：与清单 1 一起消失（零调用者）。
- `write_the_model_static` + `StaticWrite`：零调用者，删。

### 清单 8：判据按红处置

一趟 `mise run test --tier fast --no-build -j 8`（先 build 过）：

```
counts: cases=1484 passed=1473 failed=4 errored=7 skipped=0 unknown=0 => not green
```

红的模块（不修，票 03 统一处置）：

| 模块 | 条数 | 红在什么形状上 |
| --- | --- | --- |
| `test_148_the_session_actions_are_the_library_private` | 1 | 判据自己的那一段源码（`unit_outside_host_face.cpp`）按旧签名调 `set_profile("witness")`；今天它要两个形参（名字 + 拒绝文本） |
| `test_210_the_status_line_and_the_star` | 1 | 切一次物理预览之后标题带星：换档现在是一次编辑（裁决一"进撤销"），值动了，星就亮 |
| `test_415_the_gravity_has_one_home` | 2 | 它判"关掉再打开物理时 depth 不动"；今天那是两笔编辑（档位是编辑数据），depth 2 -> 5 |
| `test_418_the_frame_keys_follow_the_view` | 7 | 器械那一行自报 `cells=7`（帧缓存命中/失效两格随重复一起删了），判据仍按 9 格数 |

同一次改动里有三条红是真抓出产品缺陷、已修（属于产品，不属于判据）：

1. `export_baked_vmd` 交 0 字节的临时动作（`write_motion_bytes` 里删日志时把 `for (warnings)` 留成了单句循环，`*out = bytes` 变成循环体，没有警告就一次都不执行）——`src/session/timeline_edit.cpp`。
2. 派生的约束图派生失败（图指针为空）时 `DerivedStore::settle` 解引用空指针，整批控制端口连接被重置（512 条 error）——`src/session/derived_store.cpp` 的 `bytes_of(DerivedGraph)`。
3. 同一类残骸还有一处 `if (!result->skipped.empty())` 吞掉了下一句——`src/session/gizmo_session_ops.cpp`。

## 二、验收读数

1. `mise run build` exit 0（`[OK] ...\build\mmdm.exe`）。
2. `mise run lint` exit 0。
3. 三份值之外编辑事实与视图事实为零 —— 逐条 grep 见下面第三节。
4. 重复只剩一处 —— 七条 grep 见下面第三节。
5. 结果类不进三份值 —— 成员表见清单 6。
6. 一趟 fast 档：(见上表)。
7. 本报告。

## 三、证据（命令与输出）

### 档位

```
$ git grep -n 'profile_identity_\|EditData::profile\|profile_choice_\|physics_profile_\|world_profile_' -- src tests
(无输出)

$ git grep -n 'profile_request\|profile_handover\|meta_\.profile' -- src tests
(无输出)
```

### 子步

```
$ git grep -n 'meta_\.substeps' -- src
(无输出)
```

### 会话代号

```
$ git grep -n 'session_sequence_\|session_sequence()' -- src tests
(无输出)

$ git grep -n 'TimelineSession::session_generation\|timeline().session_generation' -- src
(无输出)
```

### 在不在播

```
$ git grep -n 'playing_' -- src/session
src/session/view.h:103:    bool playing_ = false;          <- 唯一的一格

$ git grep -n 'playing_' -- src/gui
src/gui/time_view.h:196:    bool playing() const { return playing_; }
src/gui/time_view.h:364:    bool playing_ = false;
src/gui/time_view.cpp:560:    playing_ = playing;             <- 唯一写点，落的是答案交进来的那一格
```

### 死格

```
$ git grep -n 'EditHistory\|SavePoint\|ik_half_totals\|log_parse_problems\|carrier_\|last_error_' -- src tests
(无输出；tests 里只剩一个组合式用例类名 TheStarFollowsTheSavePointTest)

$ git grep -n 'write_the_profile\|write_the_model_static\|StaticWrite' -- src tests
(无输出)
```

### 结果类

```
$ git grep -n 'format_note\|reference_note\|the_last_verdict().generation' -- src
(无输出)

$ git grep -n 'the_last_verdict' -- src
src/operators/reading_operators.cpp:103:    const AppVerdict &carried = session.the_last_verdict();   <- 只读 status/message
src/session/app_session.h:521:    const AppVerdict &the_last_verdict() const { return the_verdict_; }
```

### 解析图与帧缓存计数（存储一处）

```
$ git grep -n 'derived_graphs_' -- src
src/session/derived_store.h:175:    mutable std::vector<DerivedGraph> derived_graphs;
src/session/timeline_digest.cpp:435,...
(读者写的都是 derived_.derived_graphs，键是资产身份)

$ git grep -n 'cache_hits_\|cache_misses_' -- src
(无输出；会话上那一对已删，命中/失只剩存储的 frames_asked/frames_answered)
```

## 四、没做完 / 拿不准

1. 裁决七的后半（`frame_cache` 离开工程文件、进宿主面）没做：它不在本票八条清单里，而它会再拆 `ProjectSessionOptions` 一格并动工程文件的键集合。我做了清单 2 点名的那一半（世界键读文档叶、删 `TimelineRun::substeps`），并把 `profile` 与 `substeps` 放进了文档身份（裁决一"进身份"）；`frame_cache` 仍留在文档叶里，且不进身份。
2. `switch_physics(on)` 的目档现在是常量 `"stable"`（`kAppSessionProfileDefault`）：`physics_profile_` 删掉之后，"关掉再打开回到哪个档"没有第二处可读。于是"命名档 -> 关 -> 开"不再回得去原来那一份命名档（会回到 `stable`）。`test_210`/`test_415` 的红是这条行为变化的影子。
3. `seed_preroll()`、`cache_size()`、`evaluations()` 今天零调用；不在这张票的死格清单上，留着。
4. `ProjectLayer::save_point_` 与 `project_path_` 按裁决四留在宿主面，本票没动。
5. `test_148` 的红是判据自己那段源码的签名，改它属于票 03 的"整批删/重写判据面"，我没有动。
