# 05: 转视角不再重蒙皮

**What to build:** 姿态身份（帧、编辑版本、世界推进到哪）没变时不蒙皮、不重写顶点流，只换相机与叠加层；姿态一变立刻回到整趟。显示开关单独变化时同理，只重建世界线。

**为什么它是真事：** 转一下鼠标，几何一个字节都没变，现在却要重新蒙皮八万顶点、重写 2.5 MB 顶点流，再整份上传。这是编辑时最常见的手感路径，也是最容易被用户说成"拖不动"的地方。

**Blocked by:** 02、03（不依赖 04：这一票的验收读的是「顶点字节 = 0、蒙皮次数 = 0」与 02 的格，与 04 的缓冲重建没有直接关系）

**Status:** done

- [x] 转视角之后的一拍：上传账里顶点字节 = 0、蒙皮次数 = 0，而相机摘要真的变了（画面确实重画了）。
- [x] 开关网格只重建世界线，顶点与索引都不动。
- [x] 姿态一变（下一帧、撤销之后；物理推进走的是同一格，见 Report 里的射程说明）立刻回到整趟，且画面正确。
- [x] 反证：把姿态身份恒等成"没变"，画面必须停住；这条反证要能红并点名。

## Report

### 现在是什么规则

装配那一侧多了一个**姿态身份**：帧、编辑版本、世界推进到哪（内容序号）三格。相机不在里面 —— 转视角不改姿态，所以那一格不动。

- 姿态身份与上一批一样 → 装配**不蒙皮、不重写顶点流**，交出去的仍是上一批那一份顶点流（那些字节已经在设备上），只换相机与叠加层。
- 姿态身份变了 → 立刻回到整趟：蒙皮、重写顶点流。

视口那一侧跟着改了一句话（这是 04 号票那句话的两面，读法是同一句）：

- 04 号票的形状是"顶点流每拍照传"。这一票把它改成**"顶点流在批次身份变了的那一拍才重传"**。正常的一拍里批次身份是变的（内容序号前进），所以顶点流照旧每拍都传 —— 04 号票那条判据仍然为真；只有相机动的那一拍（身份没变、字节没变）才一个字节也不传。
- 索引流、材质段、世界线三族仍是 04 号票自己的按身份命中的规则，这一票没有重写它们。

蒙皮次数那一格（产品自报）：装配自己数这一批蒙了几次，随这一批走（场景 → 渲染核心那一帧 → 上传账），上传账那句话里答成 `skin_count=N`。姿态没变时它是 0。

### 改了什么（逐个文件）

- `src/session/viewport_scene.h`：`ViewportScene` 多一格 `skin_count`（这一批蒙了几次）；`ViewportAssembly` 多三样 —— `resident_instances`（上一批交出去的那些实例）、`pose_identity`（上一批的姿态身份）、`skin_count`（最近这一批蒙了几次）；多一个函数 `viewport_pose_identity()`（姿态身份那一格只有这一处算法）。
- `src/session/viewport_scene.cpp`：`assemble_viewport_scene()` 先把每一份实例的资产几何取出来（换了资产就是另一份），再比姿态身份；一样就整批复用上一批的实例（不蒙皮、不写顶点流，`skin_count` 停在 0），不一样就照旧蒙皮并重写（`skin_count` 前进）。新增 `viewport_pose_identity()`：读会话那三格；`$MMDM_VIEWPORT_POSE_IDENTITY=stuck` 是**反证注入**（默认空 = 不注入，报的是这一份姿态自己的身份），它把姿态身份恒等成"没变"，装配就一直跳过蒙皮，画面会停住。
- `src/gui/render_core.h`：`RenderCoreFrame` 多两格 —— `batch_identity`（这一批的身份，顶点流按它决定重传还是命中）与 `skin_count`（装配那一半数出来的那一格，这一格只是把它带到上传账里）；核心多留一样 `last_batch_identity_`。
- `src/gui/render_core.cpp`：`upload()` 里顶点流那一族改成"批次身份变了才重传"：身份没变且那一份缓冲还在 → 一个字节也不传，理由写进"凭什么跳过"那一格（"the vertex stream hit (the batch identity did not change: the pose did not change, the vertex bytes are already on the device)"）；身份变了 → 照旧整条流重传（Direct3D11 那一格容量不变就复用那一份缓冲，别的后端照旧每拍新建）。索引流、材质段、世界线三族一个字没动。
- `src/gui/viewport.cpp`：`render_core_frame()` 把这一批的身份与蒙皮次数交给核心。
- `src/session/app_session.h`：`UploadFacts` 多一格 `skin_count`。
- `src/session/app_session_view.cpp`：上传账那句话多答一格 `skin_count=N`（放在 "this batch identity=" 之前，02 号票那条正则照旧读得到后面那几格）。
- `src/gui/shell.cpp`：**只改了一句注释**（"重建一整批 GPU 缓冲"这句已经不真了：04 号票之后是按身份重建该重建的那几族）。相机那条路与交画面那条路一个字没改 —— 相机一动，`hand_over_session_scene()` 看见相机摘要变了就重新交一批，核心按批次身份决定重传还是命中。
- `tests/test_178_the_camera_move_does_not_skin.py`（新）：这一票的判据。
- `tests/test_175_the_batch_shares_the_asset_geometry.py`：撞到的那一条判据改了期望并补了反证（见下）。
- `tests/test_177_the_viewport_rebuilds_only_what_changed.py`：04 号票那条判据的**措辞**改成新规则（"顶点流在批次身份变了的那一拍才重传"），期望的数一个字没动（它那个场景里身份每拍都变，所以照旧是整条流）。
- `tests/window_ledger.py`：新模块起两次真窗口（普通那一臂与"姿态身份恒等"那一臂），在窗口冷启动预算表与宿主分布表里各登记一行。

### 判据（tests/test_178_the_camera_move_does_not_skin.py）

射程：真窗口上那条上传账自己报的几格（新建了几个缓冲、传了多少顶点字节、蒙皮几次、凭什么跳过），加上那一批的字节摘要与相机摘要。**不读源码、不读墙钟**（这一条判据里没有一处取钟、没有一处等待、没有一处把时长当判据）。接缝只有一条：真窗口上的那条上传账（无头那一份照旧具名拒绝）。

那一串 op（一次转视角、一次开关网格、一次换帧、一次改姿态加撤销，每一步后面跟一次上传账）：

- `test_the_camera_move_neither_skins_nor_retransfers_the_vertex_stream`：转视角之后那一拍 → 顶点字节 0、蒙皮次数 0、新建顶点缓冲 0；而相机摘要真的变了、上传次数真的长了（画面确实重画了）。
- `test_toggling_the_grid_rebuilds_only_the_world_lines`：开关网格 → 只有世界线那一族重建（新建 1），顶点与索引那一侧都不动（新建 0、字节 0），蒙皮次数 0。
- `test_a_pose_change_goes_straight_back_to_the_full_pass`：换帧 → 顶点字节是整条流（768 字节 = 24 顶点 × 32）、蒙皮次数大于 0、字节摘要真的变了。
- `test_an_undo_goes_straight_back_to_the_full_pass_and_restores_the_picture`：撤销（编辑版本动了）→ 整条流照旧上传、蒙皮次数大于 0，而且撤销之后的字节摘要与改姿态之前那一批逐字相同（画面回到了撤销前）。
- `test_the_stuck_pose_identity_freezes_the_picture_and_names_what_it_judged`（**反证臂**）：`$MMDM_VIEWPORT_POSE_IDENTITY=stuck` 那一跑里，上面那一条判据必须红，红里点名它判的是哪一格（蒙皮次数与字节摘要）。
- `test_a_wrong_skin_count_is_red_and_names_the_number`：把读数里的 `skin_count=0` doctored 成 3，判据必须红并点名那个数（不另起窗口，判据自己算）。

"0" 不是天生的 0：换帧那一臂读到的是整条流与大于 0 的蒙皮次数，索引那一族的命中读数也在同一本账上（04 号票那条判据）。

### 反证（票面点名的那一条）：把姿态身份恒等成"没变"

做法：把 `viewport_pose_identity()` 改成恒返回同一个字符串（连那三格都不看），于是装配每一拍都以为姿态没变、一直跳过蒙皮，重编，跑同一条判据。

红：

```
[RESULT] passed 4, failed 2, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_178_the_camera_move_does_not_skin.TheCameraMoveDoesNotSkinTest.test_a_pose_change_goes_straight_back_to_the_full_pass: [STEP] window op 8 ledger ok=1 status=ok action=upload_ledger command=upload_ledger ... message=upload ledger (Viewport::uploads(), platform=windows): really uploaded 7 times; ... skin_count=0 (how many times the assembly skinned this beat); this batch identity=frame:9/... uploaded_vertex_bytes=768 ...
AssertionError: Lists differ: ['the skin count reads 0, expected more th[232 chars]ose'] != []
First list contains 2 additional elements.
First extra element 0:
'the skin count reads 0, expected more than 0: the pose changed, so the assembly has to skin it again'
- ['the skin count reads 0, expected more than 0: the pose changed, so the '
-  'assembly has to skin it again',
-  'the batch digest did not change '
-  'after the frame change): the picture is frozen on the old pose'] : the skin count reads 0, expected more than 0: the pose changed, so the assembly has to skin it again
the batch digest did not change (194c00b263fe75f313a6106ba18f537fd0c047ac2bd80e6c2fd4377d3fa97eb0 before and after the frame change): the picture is frozen on the old pose
[FAIL] test_178_the_camera_move_does_not_skin.TheCameraMoveDoesNotSkinTest.test_an_undo_goes_straight_back_to_the_full_pass_and_restores_the_picture: [STEP] window op 12 ledger ok=1 status=ok action=upload_ledger command=upload_ledger ... skin_count=0 (how many times the assembly skinned this beat); this batch identity=frame:9/start:0/preview:current-state/sequence:8/edit:3/instances:1/vertices:24/indices:72 created_vertex_buffers=0 ... uploaded_vertex_bytes=768 uploaded_index_bytes=0 ...
AssertionError: Lists differ: ['the skin count reads 0, expected more th[57 chars]ain'] != []
'the skin count reads 0, expected more than 0: the pose changed, so the assembly has to skin it again'
counts: cases=6 passed=4 failed=2 errored=0 skipped=0 unknown=0 => not green
```

（读数文件：`build/test-results/20261021T204126Z-pattern-j4.txt`。红里点了三样：判的是哪一条（换帧之后必须回到整趟）、期望什么（蒙皮次数大于 0、字节摘要必须变）、实际拿到什么（蒙皮次数 0、字节摘要一模一样 —— 画面停在旧姿态上）。）

修好（把那一行还原，重编）：

```
[RESULT] passed 6, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
```

（读数文件：`build/test-results/20261021T204300Z-pattern-j4.txt`。）

产品侧还有一条常驻的反证注入：`$MMDM_VIEWPORT_POSE_IDENTITY=stuck`（装配那一侧，默认空 = 不注入）。反证臂那一跑用的就是它：那一跑里画面停住，上面那条判据红并点名 —— 判据能看见"画面停住"这件事，不是靠人眼。

### 撞到的既有判据（03 号票那条池子判据）与它的反证

`tests/test_175_the_batch_shares_the_asset_geometry.py` 里 `test_the_pool_stays_warm_while_the_beats_go_on` 原来用"装配次数往前走"（`vertex_buffer_writes` 变大）当前提：那一拍每一拍都要重写顶点流，所以四连的 `assemble` 读数里写次数是 2→3→4→5。这一票之后，姿态没变的那一拍**不写**顶点流（那正是这一票要的），写次数停在 2 —— 前提不成立，那条判据红了：

```
[FAIL] test_175_the_batch_shares_the_asset_geometry.TheSessionNeverRewritesAHandedOutBufferTest.test_the_pool_stays_warm_while_the_beats_go_on: AssertionError: 2 not greater than 2 : the assembles did not go on (writes 2 -> 2): the criterion would spin on nothing
```

这一票里改期望（没有留豁免、没有登记"已知会红"）：

- **前提换成真的**：op 串改成每一拍装配之前先换一帧（`frame:5, assemble, frame:6, assemble, frame:7, assemble, frame:8, assemble`）—— 顶点流只在姿态变了的那一拍才写，所以"写次数往前走"这件事要靠真的换帧来造出来。改后写次数是 2→3→4→5（前提成立），而新分配的块数一直是 2（池子还是热的，这一票要保的东西没变）。
- **判据改成一条判函数 + 一条反证**：`pool_problems()` 判两件事（写次数真的往前走、新分配的块数不许变多），`test_the_pool_stays_warm_while_the_beats_go_on` 判它为空；新增 `test_a_pool_that_allocates_again_is_red_and_names_the_number`：把读数 doctored 成"多要了一块"（allocations + 1），判据必须红并点名那个数（不另起窗口）。

### 验收

- `mise run build` → OK。
- `mise run test -j 4 --pattern test_178_the_camera_move_does_not_skin.py` → 6 cases，0 failed；读数文件 `build/test-results/20261021T204300Z-pattern-j4.txt`。
- `mise run test -j 4 --pattern test_175_the_batch_shares_the_asset_geometry.py` → 10 cases，0 failed；读数文件 `build/test-results/20261021T204535Z-pattern-j4.txt`。
- `mise run test -j 4 --pattern test_177_the_viewport_rebuilds_only_what_changed.py` → 6 cases，0 failed；读数文件 `build/test-results/20261021T204614Z-pattern-j4.txt`。
- `mise run test -j 4`（快档）→ 3133 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T205257Z-fast-j4.txt`。
- `mise run test --tier self-test -j 4`（改了 tests/ 里的登记表，跑一次自检档）→ 442 cases，0 failed；读数文件 `build/test-results/20261021T205714Z-self-test-j4.txt`。
- 全量档没有跑（留给收尾那一趟）。
- 上面几行跑的是**格式化之后**的那一版源码（`clang-format --dry-run --Werror` 干净；提交钩子会再跑同一支工具）。
- 没有加任何取钟、等待与时长上界；新格里的数全是产品自己数出来的。

### 每一条注释为什么必须写在那里

- `src/session/viewport_scene.h`：三格新成员的说明（`skin_count`、`resident_instances`、`pose_identity`）与 `viewport_pose_identity()` 的那句"相机不在里面" —— 相机摘要明明是这一拍变的，为什么它不进姿态身份，不写出来下一个人会把它加进去。
- `src/session/viewport_scene.cpp`：注入那一行旁边（`$MMDM_VIEWPORT_POSE_IDENTITY` 是反证注入，默认空 = 不注入，读代码的人必须知道那不是正常路径）；"蒙皮次数从这一拍重新数"（为什么在函数最前面清零：失败的装配也得答 0）；"这一份资产几何"（为什么先把几何取出来：换了资产就不是同一份，那两族要重建）；"姿态没变 = 顶点字节没变"（跳过的那一段为什么是对的）。
- `src/gui/render_core.h` / `render_core.cpp`：`batch_identity` 与 `skin_count` 两格的来路（渲染核心自己不数蒙皮，那一格只是搬运，所以必须写明）；顶点流那一族的规则从"每拍照传"改成"身份变了才重传"，理由写在分支上。
- `src/gui/viewport.cpp`：那一行注释说明核心按什么决定、账上记什么。
- `src/session/app_session.h` / `app_session_view.cpp`：`skin_count` 那一格的含义与它的来源（装配自己数的）。
- `src/gui/shell.cpp`：改的那一句是因为原句已经不真了（04 号票之后不是"整批重建"）。

### 边界（做不了 / 想改但不在本票文件清单里的）

- **"物理推进之后"那一头没有单独的判据臂**：物理推进走的是内容序号那一格，与换帧、撤销同一路机制（那一格动了 → 回到整趟）。真窗口里让物理自己推进的读数在常驻那一拍那一族（114 号模块）与控制端口那一族里，那两个模块不在本票清单里，也没有一条能顺手把这一票的判据挂上去；这一票的判据自报的射程是"换帧"与"撤销"两种姿态变化。
- **上传账那条读数只答最后一条记录**（`Viewport::uploads().back()`）：所以"这一族重建过"那一头（世界线重建过 1 次）只能靠"开关网格之后紧接着读账"这一种次序读到 —— 这一票的判据就是这么排的 op 串。
- **`src/gui/gpu_frame.cpp`（离屏那一帧，CLI 的算子）也用渲染核心**：它每帧新建一个核心，每一族都建一次，行为一个字没变；它没有批次身份（空），所以顶点流那一族永远走"重传"那一路（那正是那一族该有的样子：每帧一份新的）。
- **`src/gui/viewport.h` 不用改**：`UploadRecord` 已经带着 `UploadFacts`，这一票只是让那几格多答一个数。
- **相机摘要不进批次身份**（这是 02 号票定下的八格文本，一个字没改）：所以"转视角"对核心来说就是"同一批"—— 核心靠它跳过顶点流的重传。相机一变，画面仍然重画（相机 uniform 每一帧都传），这一点由判据里"相机摘要真的变了 + 上传次数真的长了"看着。
