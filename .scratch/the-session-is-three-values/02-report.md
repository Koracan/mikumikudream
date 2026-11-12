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
| `3212bab2` | core: the frame cache is this run own cell and the document names whether the stepper runs |
| `10da4a73` | operators: set_profile answers with the cells it landed |
| `809ed20c` | criteria: the two instruments read the sample they were handed |
| `SESSION` | session: a new document keeps the physics shape this run stands on and the bake reads its cell |
| `REPORT` | scratch: the report reads the physics cell and the frame cache back |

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

一趟 `mise run test --tier fast --no-build -j 14`（先 build 过）：

```
counts: cases=1484 passed=1459 failed=16 errored=9 skipped=0 unknown=0 => not green
```

红的模块（不修，票 03 统一处置）。这一轮的 25 条红是**一条**设计变化的影子：物理是不是在跑，从前记在档位名里（`"none"`），今天记在文档的 `physics` 那一格：

| 模块 | 条数 | 红在什么形状上 |
| --- | --- | --- |
| `test_418_the_frame_keys_follow_the_view` | 7 | 按本轮要求保留下来的 `cells=9`：器械那一行只搬得动 7 格（命中/失效两格随会话上那一对删了） |
| `test_415_the_gravity_has_one_home` | 4 | 一条判"关掉再打开物理时 depth 不动"（今天那是两笔编辑），三条拿 `switch_physics(on)` 当"换回默认档"的门口（那个门口删了，换档走 `set_profile`），于是撤销撤到了 `set_frame` 上，帧号回到 0 |
| `test_407_a_new_project_is_the_birth_state` | 3 | 新建之后 `profile` 读 `stable` 而不是 `none`（那一格现在是 `physics: false`），且新建保留这一跑的物理形状 |
| `test_403_the_run_mode_comes_from_the_host_shape` | 2 | 同上：离屏宿主的形状现在读作"名字 stable + 那一格 off" |
| `test_413_the_history_is_a_string_of_values` | 2 | 它的"换档"臂走 `switch_physics(on)`，而这一跑已经在 on，"什么都没翻" |
| `test_414_the_value_and_its_cell_never_fork` | 1 | 同上，它取的那一步不存在了 |
| `test_425_the_inputs_are_values_and_the_doors_are_one_place` | 2 | `KeyError: 'frame_cache'`：它按名字读文档那一格，那一格已经搬进运行记录 |
| `test_80_asset_policy` | 1 | 它把 `test_65` 当控制臂跑，`test_65` 的四条臂要"物理关掉就是把档位名写成 none" |
| `test_192_a_drag_is_a_beat_per_displayed_frame` | 1 | 控制臂要 `profile == "none"` |
| `test_210_the_status_line_and_the_star` | 1 | 切一次物理预览之后标题带星：换档是一次编辑，值动了星就亮 |
| `test_148_the_session_actions_are_the_library_private` | 1 | 判据自己那段源码按旧签名调 `set_profile("witness")`（今天两个形参） |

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

## 四、第二轮的补完（裁决七后半与物理那一格）

### 1. `frame_cache` 离开文档叶，进运行记录

删：

- `ProjectSessionOptions::frame_cache`（`src/core/project_value.h:26`）与它进身份那条路（`project_value.cpp` 只 `session_.physics` 进 payload）。
- 工程文件的 `session.frame_cache` 键（写：`project_file.cpp:149-152` 换成 `physics`；读：把它从 `session_keys` 里去掉，于是旧文件那一格落进 `unknown` 那一族并原样写回）。

唯一家：`TimelineRun::frame_cache`（`src/session/timeline.h:351`，与 `time_base`/`world_start` 同处），写点 `src/session/timeline.cpp:521`（`open()` 落一次），读者 `timeline.cpp:809,899,966`、`timeline_digest.cpp:696`。`TimelineRequest::frame_cache` 仍是这一跑的声明（命令行 `--no-frame-cache` 与 `open_session` 的参数），它只喂那一格。

```
$ git grep -n 'session().frame_cache' -- src
(无输出)

$ git grep -n 'frame_cache' -- src/session/timeline.h
src/session/timeline.h:253:    bool frame_cache = true;      <- 这一跑的声明（TimelineRequest）
src/session/timeline.h:351:    bool frame_cache = true;      <- 这一跑的记录（TimelineRun），唯一家
```

旧文件的行为读数（把一个带 `frame_cache` 而没有 `physics` 的工程交给它，再存一次）：

```
$ python build/probe_old.py
the file this probe loads: {"frame_cache": false, "profile": "profiles/stable.json", "substeps": 2}
 open_project: [OK] opening project '...probe-old.json': format='mmdm.project/3', 0 model instance(s) ...
   cells: {"physics": true, "profile": "profiles/stable.json"}
  saved session segment: {"frame_cache": false, "physics": true, "profile": "profiles/stable.json", "substeps": 2}
```

### 2. 物理那一格进文档，名字不再被 "none" 顶掉

- `ProjectSessionOptions::physics = true`（`project_value.h:26`）：`profile` 永远存真名（"stable" 或一条路径）。
- 文档身份包含它：`project_value.cpp:99` `payload.flag(session_.physics)`。
- 工程文件有 `physics` 键，读不到按 `true`（`project_file.cpp:459`）。
- `switch_physics(on/off)` 只翻这一格、一笔编辑：`app_session_readings.cpp` 的 `switch_physics` 读文档那一格，翻它；`reload_with_profile(name, physics, ...)` → `TimelineSession::switch_profile(profile, physics, ...)` 把名字、子步、物理那格与档位声明的重力一次写进文档。
- "none" 不再是文档叶里的名字：`open()` 把请求里的 "none" 读成"这一格的 off + 默认名"（`timeline.cpp:437-445`），`set_profile("none")` 同理。两个名字收在一处：`timeline.h` 的 `kTheProfileNone` / `kTheProfileDefault`，`kAppSessionProfile*` 现在只是它们的别名。
- 世界的键读（解析出来的档, physics）：`timeline_world.cpp:196` 把这一格混进 `wanted_world_inputs` 的摘要，于是"同一个档、这一格翻转"是另一个世界。
- `TimelineRun::physics_advanced` 删掉：`state.physics`（`readings.cpp:131`）与 `AppPhysics::stepper`（`app_session_readings.cpp:56`）都读文档那一格，一处来源。
- 顺带修掉的两句反话：`reload_with_profile` 里"换档不是一笔编辑"与"The profile is machine state, but…"改成"换档是一笔编辑、游标不挪"。
- `bake` 也读这一格（`app_export.cpp:471`）：`physics` 关的文档烤的是纯 FK，"档位名是 none"这条判据没了。

行为读数（`switch_physics` 关再开，文档叶的名字不动）：

```
$ python build/probe_physics.py
new_project
   cells: {"physics": false, "profile": "stable", "profile_origin": "exe-relative-profiles", "substeps": 2, "undo_depth": 0}
set_profile profiles/stable.json
  [OK] set_profile: the profile of this session is 'profiles/stable.json' and its stepper is on ...
   cells: {"physics": true, "profile": "profiles/stable.json", "profile_origin": "file-path", "substeps": 2, "undo_depth": 1}
switch_physics off
  [OK] physics preview: on=off - the profile of the session is 'profiles/stable.json' -> 'profiles/stable.json' ... physics=off ...
   cells: {"physics": false, "profile": "profiles/stable.json", "profile_origin": "file-path", "substeps": 2, "undo_depth": 2}
switch_physics on
  [OK] physics preview: on=on - the profile of the session is 'profiles/stable.json' -> 'profiles/stable.json' ... physics=on ...
   cells: {"physics": true, "profile": "profiles/stable.json", "profile_origin": "file-path", "substeps": 2, "undo_depth": 3}
save_project
  project file 'session' segment: {"physics": true, "profile": "profiles/stable.json", "substeps": 2}
```

### 3. 一处产品行为按这条格定下来

`new_project` 保留这一跑已经站着的物理形状（名字、子步、那一格），只有还没有文档的出生才问宿主的形状：命令行 `--profile none` 是这一跑的声明，一次 `new_project` 不该把它悄悄换回 `stable`（`app_session_load.cpp` 的 `start_the_project`）。出生仍然按宿主形状（离屏那一形 = 名字 `stable` + 那一格 off）。

## 五、没做完 / 拿不准

1. `switch_physics(on)` 在文档已经写着 on 时什么都不翻（"nothing changed"）。旧的"物理打开就回到这一跑默认档"（`RunMode::on_profile`）随那条设计一起删了，所以"从一个命名档 `switch_physics(on)`"不再换档——要换档走 `set_profile`。`test_413`/`test_414`/`test_415` 的红是这条的影子。
2. 判据里"物理关掉就是把档位名写成 none"这一族全红（`test_65`、`test_192`、`test_403`、`test_407`、`test_425`）：那个名字现在是那一格的事，不是名字的事。
3. `seed_preroll()`、`cache_size()`、`evaluations()` 今天零调用；不在这张票的死格清单上，留着。
4. `ProjectLayer::save_point_` 与 `project_path_` 按裁决四留在宿主面，本票没动。
5. `test_148` 的红是判据自己那段源码的签名，改它属于票 03 的"整批删/重写判据面"，我没有动。
6. `run_set_profile` 声明的是 `AnswerShape::Text` 却没有正文（一直如此，本轮要给它一条行为读数才发现）：现在它把两格交回去（`profile`、`physics`）。
