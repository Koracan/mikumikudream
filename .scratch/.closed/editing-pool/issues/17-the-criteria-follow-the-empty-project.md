# 17: 判据跟上"空工程"这个新的起跑线

**What to build:** 04 那一条把"起跑线上没有会话"换成了"起跑线上是一份 0 份模型的空工程"（has_session=1 / instances=0 / has_model=0），新工程也留着那一份会话。写在旧次序上的判据要按新的次序重新立：判的是同一件坏事，读的是新的那几格。凡是产品真的坏了（不是判据旧了）就修产品，不软化判据。

**Blocked by:** 04（空工程那一档）, 15（导入是追加）

**Status:** resolved

- [x] 十五份判据逐条定下"这是判据旧了，还是产品坏了"，每一条在 Comments 里写清本意是什么、今天判什么
- [x] 判据旧了的：按新次序重新立，不删用例、不把"按名拒绝"放宽成"随便"，不拿源码文本替代产品读数
- [x] 产品坏了的：先红后绿，修产品（三处：交出去的那一批、--shot 的拒绝、状态行那一格的两个写手）
- [x] 窄跑（`-j 4`）从红到全绿，红的与绿的两次原始输出都贴在下面

## Comments

### 这一批把次序换成了什么

产品今天的样子（手驱一遍读出来的，不是从源码文本猜的）：

- 刚起来的无窗口宿主 `state`：`has_session=1 has_model=0 has_motion=0 instances=0 bones=0 frame=0 preview=export surface=control_port`
- 窗口里 `new_project` 之后：`has_session=1 has_model=0 instances=0 undo_depth=0 selected_bone=-1`；
  时间视图 `has_session=1 rows=0 frame=0 cursor=0 start=end=0`、`[TIME-VIEW-LIVE] no_session=0 range=0..0`；
  结构视图只剩工程那一行（`rows=1 row_model_rows=1 identities_match=1 has_selection=0`）；属性面板 `has_bone=0` 且八格全 0
- 空工程上 `set_frame(10)` 仍然按名拒绝（`frame 10 is not in [start, end] = [0, 0]`）；`pick`、`build_controllers`、`undo`、`redo` 也各按自己的规则拒绝
- 空工程上 `set_preview` 与 `orbit / pan / zoom / align` 是**真命令**（会话站得住，它们跑得动）

### 十五份判据，逐条

| 用例 | 结论 |
| --- | --- |
| `test_59.FailurePathsTest.test_a_request_that_cannot_run_is_refused_by_name_and_moves_nothing` | 判据重立：本意"跑不动的请求按名拒绝且什么都没动"不变；"跑不动"从"没有会话"（has_session=0）改成"空工程"（has_session=1 / has_model=0 / instances=0），并补上"游标没动"（frame=0） |
| `test_59.FileDialogInjectionTest.test_the_dialog_only_ever_runs_off_an_injected_answer` | 判据重立：空答案队列那次拒绝之后读的那几格从 has_session=0 换成 has_session=1 / has_model=0 / instances=0 |
| `test_59.TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest.test_the_verdict_is_the_operators_own_refusal` | 判据重立：本意"一条按不动的菜单行，判词是那个算子自己的具名拒绝，而且什么都没动"不变；空工程里按不动的那一行从 set_preview（今天它跑得动）换成 undo（栈是空的），"什么都没动"读 undo_depth / undo_cursor 仍为 0 |
| `test_64.FailurePathTest.test_picking_without_a_session_is_refused_by_name` | 判据重立并改名 `test_picking_with_no_model_is_refused_by_name`：拒绝本身还在（ok=0 / status=refused / 点名 pick）；时间视图那一格从 has_session=0 换成 1，并补上 has_model=0 / instances=0 |
| `test_64.NewProjectResetTest.test_the_timeline_control_shows_no_session_after_new_project` | 判据重立并改名 `..._shows_the_empty_project_after_new_project`：本意"新工程之后时间视图不保留上一个模型那一段"不变；读数从"没有会话"换成"空工程"（has_session=1、rows=0、live no_session=0、区间 0..0、游标 0） |
| `test_64.NewProjectResetTest.test_the_panels_go_back_to_no_session` | 判据重立并改名 `test_the_panels_go_back_to_the_empty_project`：本意"面板不再挂着上一个模型"不变；结构视图那一格从 rows=0 换成"与空工程自己的行模型逐行相同"（identities_match=1、rows==row_model_rows）且没有选择 |
| `test_64.WindowShotTest.test_the_shot_without_a_session_is_refused_by_name` | 判据重立（改名 `test_the_shot_of_an_empty_project_is_refused_by_name`）**加产品修 #2** |
| `test_138.TheScriptRunsAndDrivesThisHostsSessionTest.test_the_script_really_ran_and_read_this_hosts_own_session` | 判据重立：起跑线那一条从"has_session 是假的"换成"has_model 是假的、instances 与 bones 是 0"（脚本跑之前的会话是空工程） |
| `test_138.TheScriptRunsAndDrivesThisHostsSessionTest.test_the_session_starts_in_the_export_preview` | 判据重立：同一个前提（这一份读数是不是空工程给的）从 has_session 换成 has_model + instances=0 |
| `test_141.TheWholeChainTest.test_the_host_started_and_its_session_is_empty` | 判据重立并改名 `test_the_host_started_on_an_empty_project`：本意"刚起来的宿主手上什么都没有"不变；读的是 has_session=true / has_model=false / instances=0 / bones=0 / surface 那一格 |
| `test_181.TheShotEntryDrawsTheFrameTest.test_the_shot_holds_the_model` | 产品修 #1（判据一个字没改） |
| `test_181.TheShotEntryDrawsTheFrameTest.test_the_model_takes_the_same_share_of_the_viewport_as_in_the_window` | 产品修 #1（判据一个字没改） |
| `test_67.TheUsageTextHasOneSourceTest.test_the_usage_payload_is_byte_identical_to_the_command_line_help` | 产品修 #3（判据一个字没改） |
| `test_67.TheAboutTextCarriesEveryRequiredItemTest.test_every_required_item_is_reachable_and_will_really_be_packaged` | 产品修 #3（判据一个字没改） |
| `test_66_viewport_navigation.FailurePathTest.test_navigating_without_a_session_is_refused_by_name` | 判据重立并改名 `test_a_camera_gesture_on_an_empty_project_is_a_real_command`（第十五条，只在全量档的模块里，快档看不见） |

### 三处产品修

#### 修 1：交出去的那一批被悄悄换成会话自己的空装配

- 判据：`test_181_the_shot_entry_draws_the_frame` 的 `test_the_shot_holds_the_model` 与 `test_the_model_takes_the_same_share_of_the_viewport_as_in_the_window`（一个字没改）。
- 产品做错了什么（一句话）：`src/session/app_session_view.cpp` 的 `AppSession::assemble_viewport()` 只在 `session_ == nullptr` 时才把"外面装配好、已经交进来的那一批"原样交回去；04 之后会话总是有一份，于是 `viewport_render --model` 装配好的那一批被会话自己重装配出来的空场景盖掉。
- 改了什么：把 `has_handed_batch_` 那一段挪到最前，与它上面那句注释本来写的话一致（"外面装配好的那一批已经在会话里了：交出去的就是它"）。
- 先红：同一跑里两个读数互相矛盾 —— `[INFO] viewport: model 'material-facts' (32 vertices, 1 bones) x 2 instances` 对 `uploaded_identity=…/instances:0/vertices:0/indices:0`；盘上那张 PNG `colors=6`（只有网格）。判据那一句：`AssertionError: [] is not true : the shot and the same shot with the model moved behind the camera are the very same picture: there is no model in the one the entry wrote`。
- 后绿：`instances=2 vertices=64`、PNG `bytes=40173 colors=59`，判据两条绿。

#### 修 2：--shot 的拒绝成了死分支

- 判据：`test_64_window_input_parity.WindowShotTest`（重立并改名 `test_the_shot_of_an_empty_project_is_refused_by_name`）。
- 产品做错了什么（一句话）：`src/gui/window_probe.cpp` 的 `runWindowScript` 里 --shot 那条拒绝问的是 `!window.session().has_session()`，今天永远不成立，于是"没有东西可拍"变成"拍一张空场景的图并报 rc=0"。
- 改了什么：改成问 `window.session().state().instances == 0`（空工程），拒绝里点名 --shot 与"这一份会话 0 份模型"。
- 先红：`AssertionError: 0 != 1` —— 盘上留下 103784 字节、`colors=373 nonblank=true` 的 1280x800 空窗口图。
- 后绿：rc=1、`[FAIL] --shot: this session holds NO MODEL …`、盘上没有文件；判据补上"这一跑的前提真的是空工程"（has_model=0 / instances=0）。

#### 修 3：状态行那一格的两个写手不一致

- 判据：`test_67_help_is_visible` 的两条（一个字没改）。
- 产品做错了什么（一句话）：`src/gui/shell.cpp` 里 `write_the_status_line` 写的是 `session:…; Help -> usage:<载荷>`，而算子返回之后补写一次的 `write_the_session_status_line` 只写 `session:…`；04 之前起跑线上没有会话，`sync_the_widgets_now()` 里那句 `if (session_.has_session())` 不成立，所以后写的那个没跑，今天它每次都跑，帮助载荷在同一个算子里刚写就被抹掉。
- 改了什么：末尾那一段抽成 `MainWindow::the_help_status_suffix()`（`shell.h` 里一个 `std::string status_help_suffix_` 记住它），两个写手共用它；下一句不带帮助的判词把它清掉。按那句注释"写在这里一处"。
- 先红：`AssertionError: '0' != '1' : the payload cannot be read in that status-bar line`（两条各一次），状态行读回来是 `session:undo_depth=0 undo_cursor=0 physics=on preview=export candidate_poses=0`，没有 `; Help -> …` 那一段。
- 后绿：`statusbar_has_payload=1`、`[STATUS] … statusbar=session:…; Help -> usage:usage: / …`。

### 第十五条（全量档里那一条）

- 判据：`test_66_viewport_navigation.FailurePathTest.test_navigating_without_a_session_is_refused_by_name` → `test_a_camera_gesture_on_an_empty_project_is_a_real_command`。
- 本意：一条相机手势跑不动时要按名拒绝，而不是悄悄当没发生。
- 今天判什么：空工程上相机转得动，所以同一件坏事的另一半 —— 这一下必须是一条真命令。一次冷启里
  `save_project → orbit → pan → zoom → align → save_project`：四次手势 rc=0、active=1、source=editor-camera
  （align 那一下把编辑器相机交还回去，所以它读 active=0、source 是会话相机那一侧）；三次手势的 `assembly` 那一格
  各不相同（编辑器相机真的转了），而 `session` 那一格（会话相机的矩阵摘要）与 `digest` 那一格（编辑摘要）一步都没动；
  两次存盘的工程文件逐字节相同（416 字节，`"models": []`、`"camera_keys": []`）；undo_depth / dirty 不动。
- 它仍然转不动的那一半不丢：同一个类里 `test_a_zero_viewport_is_refused_by_name` 照旧判 0x0 视口的按名拒绝。
- 为什么没退役它：退役会让空工程的相机那一条路只剩"它没崩"。

### 先红后绿

先红（基线的产品与基线的判据，14 条）：

```
mise run test --no-build --pattern 'test_59_*|test_60_*|test_64_*|test_138_*|test_141_*|test_181_*|test_67_*' -j 4
[RESULT] passed 123, failed 14, errored 0, skipped 0, unknown 0
counts: cases=137 passed=123 failed=14 errored=0 skipped=0 unknown=0 => not green
```

各自的红（逐条引用产品/判据自己吐出来的那一句）：

```
test_59.FailurePathsTest.test_a_request_that_cannot_run_is_refused_by_name_and_moves_nothing:
  [FAIL] gui window probe: one of the ones named above did not hold (rc=2)
  （底下那一条是 assertEqual(has_session, "0")：产品读 has_session=1）
test_59.FileDialogInjectionTest.test_the_dialog_only_ever_runs_off_an_injected_answer:
  [FAIL] gui window probe: one of the ones named above did not hold (rc=2)  （同上，has_session "1" != "0"）
test_59.TheRowLandsOnTheOperatorAndNotOnTheSessionItselfTest.test_the_verdict_is_the_operators_own_refusal:
  + ('1', 'ok') : with no session this row has to end as a NAMED refusal ...
test_64.FailurePathTest.test_picking_without_a_session_is_refused_by_name:
  '1' != '0' : [TIME-VIEW] window op 0 cursor=0 frame=0 session_frame=0 matched=1 start=0 end=0 load_end=0 playing=0 has_session=1 rows=0 ...
test_64.NewProjectResetTest.test_the_panels_go_back_to_no_session:
  '1' != '0' : [STRUCTURE] window op 4 rows=1 row_model_rows=1 identities_match=1 has_selection=0 ...
test_64.NewProjectResetTest.test_the_timeline_control_shows_no_session_after_new_project:
  '1' != '0' : [TIME-VIEW] window op 4 cursor=0 frame=0 session_frame=0 matched=1 start=0 end=0 load_end=0 playing=0 has_session=1 rows=0 ...
test_64.WindowShotTest.test_the_shot_without_a_session_is_refused_by_name:
  AssertionError: 0 != 1  （窗口上传的是空场景，rc=0，盘上留下 103784 字节的 PNG）
test_138...test_the_script_really_ran_and_read_this_hosts_own_session:
  the session already had a model before this script ran (has_session=True bones=0): the loading reading above judges nothing
test_138...test_the_session_starts_in_the_export_preview:
  AssertionError: True is not false : this reading is of a session that already had a model: it cannot say what the initial preview was
test_141.TheWholeChainTest.test_the_host_started_and_its_session_is_empty:
  AssertionError: True is not false : the session of a host that has just started is not empty: {"has_session": true, "has_model": false, "instances": 0, ...}
test_181...test_the_shot_holds_the_model:
  AssertionError: [] is not true : the shot and the same shot with the model moved behind the camera are the very same picture: there is no model in the one the entry wrote
test_181...test_the_model_takes_the_same_share_of_the_viewport_as_in_the_window:
  the shot holds no model pixels at all: the picture the entry wrote is the empty scene (the model is not in it), so it is not the frame that was drawn
test_67...test_the_usage_payload_is_byte_identical_to_the_command_line_help:
  AssertionError: '0' != '1' : the payload cannot be read in that status-bar line: [HELP] window op 0 kind=usage ...
test_67...test_every_required_item_is_reachable_and_will_really_be_packaged:
  AssertionError: '0' != '1' : the payload cannot be read in that status-bar line: [HELP] window op 0 kind=about ...
```

第十五条（`test_66`，全量档模块，快档那 14 条里看不见；跑我碰到的缝时撞出来的）：

```
[FAIL] test_66_viewport_navigation.FailurePathTest.test_navigating_without_a_session_is_refused_by_name: …
FAIL: test_navigating_without_a_session_is_refused_by_name
  self.assertNotEqual(proc.returncode, 0, blob)
  AssertionError: 0 == 0 : [INFO] gui window probe: platform=offscreen …
```

修好之后（同一条命令）：

```
mise run test --no-build --pattern 'test_59_*|test_60_*|test_64_*|test_138_*|test_141_*|test_181_*|test_67_*' -j 4
[RESULT] passed 137, failed 0, errored 0, skipped 0, unknown 0
#20261028T150549Z-pattern-j4 ...@13b1c94f ... (dirty=no, branch=p17-criteria-follow-the-empty-project, stale=no)
counts: cases=137 passed=137 failed=0 errored=0 skipped=0 unknown=0 => green
```

`test_66`（重立之后）：

```
mise run test --no-build --pattern 'test_66_*' -j 2
[MODULE] module=test_66_viewport_navigation cases=28 blocks=1 window_cold_starts=16 window_cold_start_budget=23
[CASE] ...FailurePathTest.test_a_camera_gesture_on_an_empty_project_is_a_real_command status=pass
counts: cases=28 passed=28 failed=0 errored=0 skipped=0 unknown=0 => green
```

产品那三处各自的正面读数（手驱）：

```
viewport_render --model material-facts.pmx --motion material-facts.vmd --shot …   （真窗口）
  [OK] gui viewport: … instances=2 vertices=6 …
  [OK] gui viewport render: … uploaded_identity=frame:0/start:0/preview:data-path/pose:0/edit:0/instances:2/vertices:64/indices:96 …
  [OK] gui viewport shot: … bytes=40173 … colors=59 nonblank=true
python --script <new_project> --shot …   （真窗口，空工程）
  rc=1，[FAIL] --shot: this session holds NO MODEL …，盘上没有文件
帮助那一跑（offscreen）
  [HELP] … payload_sha256=228bcd81… panel_text_matches_payload=1 statusbar_has_payload=1
  [STATUS] … statusbar=session:undo_depth=0 undo_cursor=0 physics=on preview=export candidate_poses=0; Help -> usage:usage: / …
空工程上的相机（offscreen，一次冷启、四次手势、两次存盘）
  op0 save_project      [NAV] active=0 source=vmd-key-defaults session=94dee997… assembly=94dee997… digest=903cc6f4… dirty=0
  op1 orbit             [NAV] active=1 source=editor-camera    session=94dee997… assembly=d98d62dc… digest=903cc6f4… dirty=0
  op2 pan               [NAV] active=1 source=editor-camera    session=94dee997… assembly=c3e7c0f8… digest=903cc6f4… dirty=0
  op3 zoom              [NAV] active=1 source=editor-camera    session=94dee997… assembly=2542b368… digest=903cc6f4… dirty=0
  op4 align             [NAV] active=0 source=vmd-key-defaults session=94dee997… assembly=94dee997… digest=903cc6f4… dirty=0
  op5 save_project      两份工程逐字节相同（416 字节，"models": []，"camera_keys": []）
```

### 我碰到或跑过的模块（给全量档那一趟）

判据改过的模块：`test_59_window_wiring`、`test_64_window_input_parity`、`test_66_viewport_navigation`（全量档）、
`test_67_help_is_visible`、`test_138_run_script_really_runs_on_a_windowless_host`、`test_141_a_run_keeps_no_window`。

产品改过、因此把射程内的模块都跑了一遍（窄跑 `-j 4`）：`test_13`、`test_14`、`test_60`（全量档）、`test_63`（全量档）、
`test_65`（全量档）、`test_66`（全量档）、`test_88`、`test_89`、`test_92`、`test_112`、`test_126`、`test_152`、
`test_156`、`test_188`、`test_210`（状态行那一族，产品修 #3 的直接射程）、`test_274`。

```
mise run test --no-build --pattern 'test_13_*|test_14_*|test_60_*|test_63_*|test_65_*|test_66_*|test_88_*|test_89_*|test_92_*|test_112_*|test_126_*|test_152_*|test_156_*|test_188_*|test_210_*|test_274_*' -j 4
[RESULT] passed 260, failed 0, errored 0, skipped 0, unknown 0
#20261028T150658Z-pattern-j4 ...@13b1c94f ... (dirty=no, branch=p17-criteria-follow-the-empty-project, stale=no)
counts: cases=260 passed=260 failed=0 errored=0 skipped=0 unknown=0 => green
（上面两跑都在 13b1c94f 上；之后只改过这份记录，产品与判据一个字节没动。）
```

（重立之前这一条命令是 `passed 259, failed 1`，那 1 条就是上面第十五条；重立之后 `test_66` 单独跑是绿的。全量档那一趟要把上表全跑一遍，
另外 `test_61_the_structure_view_and_properties` 本票没碰、按判不了处理。）

### 判不了什么

- **产品里还留着一批"there is no session yet"的拒绝词**（`app_session_edit.cpp`、`app_session_view.cpp` 等处）：
  它们今天只在 `session_ == nullptr` 时可达，而那一档本版驱动不出来，所以句子是死文本。
  比如空工程上 `pick` 拒的是 "viewport pick (10, 10): there is no session yet (first new project / import a model)"——
  句子已经不真（会话在，只是没有模型）。这些是措辞，判据按纪律不判措辞，本票没有改它们；要改是另一条产品票。
- `test_66` 那条重立之后，"会话相机一个字节没动"读的是 `[NAV]` 的 `session=` 那一格（会话相机的矩阵摘要）与
  两次存盘之间盘上的字节；相机键本身没有单独的读数，`session=` 是它编出来的那一份。
- `test_61_the_structure_view_and_properties` 只在全量档，且在这台机器上本来就红（窗口/渲染器探针），按判不了处理，没跑。
- 全量档没有跑（本票只窄跑）。
