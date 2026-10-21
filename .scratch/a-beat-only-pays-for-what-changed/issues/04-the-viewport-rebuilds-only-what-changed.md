# 04: 视口只重建变了的那一半

**What to build:** 视口那一侧按身份分别决定重建什么：索引流、材质段、世界线没变就不重建、不重传；顶点流每拍照传、走可覆写的缓冲、容量不变就复用。可覆写只用在 Direct3D11 那一格，别的后端退回每拍新建，选路由产品里已有的后端判断给。

**为什么它是真事：** 今天每次上传都先把所有几何缓冲整批删掉再整批重建，索引与材质每拍白建一遍；两万多个顶点之外，用户为"没变的东西"付了每一拍的钱。

**Blocked by:** 03（要资产身份）、02（要计数）

**Status:** done

- [x] 索引流未变的下一拍：新建索引缓冲 = 0、上传索引字节 = 0（用 02 的格判）。
- [x] 材质段未变：材质那一族的资源重建 = 0；世界线未变：世界线缓冲 = 0。
- [x] 顶点流每拍照旧上传，且记账仍是整条流，不是被更新的那一段。
- [x] 反例臂：同一次跑里把后端判成不是 Direct3D11 的一格，新建数必须回到每拍 1（这条臂证明"退回"这条前提真的在起作用）。
- [x] 绘制仍然只经渲染核心那一处（那条判据不改）。
- [x] 撞到的既有判据在同一票里改期望并补反证。

## Report

### 视口那一侧现在按身份决定什么

上传那一段不再"整批删掉再整批重建"。四族各自带一份身份，身份没变就留着上一拍那一份缓冲：

- **索引流**：身份是这一份实例的**资产几何 id**（03 号票那个共享对象）。同一份资产几何 → 命中：不重建、不重传（新建 0、索引字节 0）。
- **材质段**：身份是**每一份实例的资产几何 id 那一列**（材质段住在同一份资产几何里）。全都没变 → 命中：那份 uniform 缓冲与逐段的着色资源留着不动（重建 0）。
- **世界线**（网格与坐标轴）：身份是**显示声明**（网格 / 坐标轴那两个开关）。没变 → 命中：那条线留着上一拍那一份（重建 0）。
- **顶点流**：每拍照传，**整条流**。缓冲是可覆写的，容量不变就复用（新建 0），容量变了才重建。

可覆写这一格的前提写在代码旁边（`src/gui/render_core.cpp`，`the_backend_name()` 旁边）：**只在 Direct3D11 那一格成立**，别的后端退回每拍新建。后端名由产品已有的判断给（`rhi_backend_name`，`src/gui/viewport_rhi.h`），没有新开关、没有新的一格路由。

### 改了什么（逐个文件）

- `src/gui/render_core.h`：`RenderCoreInstance` 多一格 `asset_geometry_id`（这一份实例的资产几何身份）；`RenderCoreFrame` 多一格 `world_line_identity`（世界线那一族的身份）；核心多留两样：`asset_geometry_ids_`（上一拍每一份实例用的身份）与 `world_line_identity_`。
- `src/gui/render_core.cpp`：`upload()` 不再第一句就 `drop_geometry()`，改成四族各自决定。顶点缓冲在 Direct3D11 那一格建成 `Dynamic`（可覆写），容量不变就 `updateDynamicBuffer` 覆写那一份（新建 0，字节照旧是整条流）；别的后端照旧每拍新建（`Immutable` + `uploadStaticBuffer`）。索引缓冲命中就留着上一拍那一份（不重建、不重传）。材质那一族命中就留着那份 uniform 缓冲与逐段着色资源。世界线命中就留着那条线。`drop_geometry()` 现在把身份一起放下（缓冲没了，"同一份"就无从说起）。新增 `the_backend_name()`：后端名由 `rhi_backend_name` 给，`MMDM_VIEWPORT_BACKEND_NAME` 只是让那一格报出别的名字的**反证注入**（默认空 = 不注入，报的就是这台设备自己的名字）。
- `src/gui/viewport.cpp`：`render_core_frame()` 把两样身份交给核心 —— 每一份实例的 `data.geometry->id`，与显示声明算出来的 `world_line_identity`（网格 / 坐标轴那两个开关）。
- `src/gui/viewport.h`：**没改**。`UploadRecord` 已经带着 02 号票那几格（`UploadFacts`），这一票只是让那几格答出真的数。
- `tests/test_176_the_viewport_rebuilds_only_what_changed.py`（新）：这一票的判据。
- `tests/test_62_viewport_timeline_binding.py`：撞到的那一条判据改了期望，并补了反证（见下）。
- `tests/window_ledger.py`：新模块起两次窗口（两条臂各一次：后端判断那一格一次报 D3D11、一次报别的名字），在窗口冷启动预算表与宿主分布表里各登记一行（理由写在表里）。

### 判据（tests/test_176_the_viewport_rebuilds_only_what_changed.py）

射程：上传账那条具名读数自己报的那几格（这一拍新建了几个缓冲、传了多少字节、凭什么跳过），加上批次身份文本里的那几个数与整条流的字节。**不读源码，不读墙钟**（这一条判据里没有一处取钟、没有一处等待、一个时长都没当判据）。接缝只有一条：真窗口上的那条上传账（无头那一份照旧具名拒绝：没有 RHI 就没有上传）。

- `test_the_index_stream_that_did_not_change_is_not_rebuilt_and_not_retransferred`：索引流没变的那一拍 → 新建索引缓冲 = 0、上传索引字节 = 0。
- `test_the_material_segments_that_did_not_change_are_not_rebuilt`：材质段没变 → 材质那一族的资源重建 = 0。
- `test_the_world_lines_that_did_not_change_are_not_rebuilt`：世界线没变 → 世界线缓冲 = 0。
- `test_the_vertex_stream_is_uploaded_every_beat_and_its_accounting_is_the_whole_stream`：顶点流每拍照旧上传，且那两格仍是**整条流**（768 字节 = 24 个顶点 × 32），不是被更新的那一段。
- `test_a_backend_that_is_not_direct3d11_creates_the_vertex_buffer_again_every_beat`（**反例臂**）：同一次跑里让后端判断那一格报出别的名字 → 新建数回到每拍 1（一条实例 = 1），而整条流照旧上传；同一次跑里的 Direct3D11 那一臂读到 0。两个臂各起一次窗口（后端判断每进程读一次，两个臂不能共用一个窗口）。
- `test_a_wrong_number_in_the_cells_is_red_and_names_the_number`：把那一格填成 7 之后判据必须红，并点名那个数。

判据自报射程：每一条都先判**前提** —— 这一跑至少上传了三次（`uploads=3`），所以上传账回答的那条记录不是"第一次拿到几何的那一拍"，而是它后面的一拍；前提不成立时红里点名它。

### 另外一条手工核对（不是判据）：世界线那一族"变了就重建"

上传账只答最后一条记录，所以"这一族重建过"那一头判据看不见。手工补一次：真窗口那一跑，先开着网格与坐标轴画一张整窗图，再在**已经上传过之后**把网格那个开关关掉画第二张；两张里视口那一片"比背景亮的中性灰"像素的个数：

```
all-on grey pixels in the viewport: 131896
grid-off grey pixels in the viewport: 71
```

（网格就是那十几万个灰像素；关掉之后只剩模型自己那几十个。开关是在第一次上传**之后**才翻的，所以那 71 个像素说明世界线那一族真的重建了，不是"命中"出来的旧图。这一条是手工核对，没有进判据：它判的是像素，那是 156 号模块那一族的地盘。）

### 反证一（票面点名的那一条）：让索引流每拍重建

做法：把索引那一族的命中判断短掉（`the_index_hits` 恒为假），于是每拍都新建一份索引缓冲并重传；重编，跑同一条判据。

红：

```
[RESULT] passed 5, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_176_the_viewport_rebuilds_only_what_changed.TheViewportRebuildsOnlyWhatChangedTest.test_the_index_stream_that_did_not_change_is_not_rebuilt_and_not_retransferred: AssertionError: 1 != 0 : the index stream did not change between the two beats, yet 1 index buffer(s) were created: the index stream was rebuilt for nothing
counts: cases=6 passed=5 failed=1 errored=0 skipped=0 unknown=0 => not green
```

（读数文件：`build/test-results/20261021T194157Z-pattern-j4.txt`。红里点了三样：判的是哪一条（索引流没变的那一拍）、期望什么（新建 0）、实际拿到什么（新建 1）。）

同一处破坏也把 62 号模块里撞到的那一条判据带红了（它答的是同一批格）：

```
[FAIL] test_62_viewport_timeline_binding.UploadLedgerCellsTest.test_the_ledger_answers_what_this_beat_rebuilt: ... this batch identity=frame:5/... created_vertex_buffers=0 created_index_buffers=1 created_material_buffers=0 created_world_line_buffers=0 uploaded_vertex_bytes=768 uploaded_index_bytes=288 skipped=...
```

（读数文件：`build/test-results/20261021T194259Z-pattern-j4.txt`。）

修好（把那行还原，重编）：

```
[RESULT] passed 6, failed 0, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
counts: cases=6 passed=6 failed=0 errored=0 skipped=0 unknown=0 => green
```

（读数文件：`build/test-results/20261021T194425Z-pattern-j4.txt`；62 号模块那一次绿（全量档那一档）是 `build/test-results/20261021T194032Z-pattern-j8.txt`。）

### 反证二：让"不是 Direct3D11 就退回"这条前提失效

做法：让那一格恒真（不再问后端名，于是每个后端都复用那一份顶点缓冲），重编，跑同一条判据。

红：

```
[RESULT] passed 5, failed 1, errored 0, skipped 0, unknown 0 (per-item reasons are in the result file)
[FAIL] test_176_the_viewport_rebuilds_only_what_changed.TheViewportRebuildsOnlyWhatChangedTest.test_a_backend_that_is_not_direct3d11_creates_the_vertex_buffer_again_every_beat: AssertionError: 0 != 1 : the backend judgment reported a backend that is not Direct3D11, so the vertex buffer has to be created again on every beat: the cells read 0, expected 1
counts: cases=6 passed=5 failed=1 errored=0 skipped=0 unknown=0 => not green
```

（读数文件：`build/test-results/20261021T194551Z-pattern-j4.txt`。红里点名了那条前提与实际拿到的数：期望 1、实际 0 —— "退回"这条前提没有在起作用。）

修好（还原那一行，重编）→ 上面的绿（`build/test-results/20261021T194718Z-pattern-j4.txt`）。

### 撞到的既有判据（62 号模块）与它的反证

`tests/test_62_viewport_timeline_binding.py` 里 02 号票加的那一条（`test_the_ledger_answers_what_this_beat_rebuilt`）原来期望"每一个实例一份顶点缓冲与一份索引缓冲、材质 1、世界线 1"。这一票之后那一拍是"几何没变的那一拍"，那几格该答的是 0 / 0 / 0 / 0（顶点流照旧上传整条流，索引一个字节也不再传），所以期望在这一票里改了：

```
#   改前："vertex_buffers": instances, "index_buffers": instances, "material_buffers": 1, "world_line_buffers": 1, "vertex_bytes": vertices * VERTEX_STRIDE, "index_bytes": indices * INDEX_STRIDE
#   改后："vertex_buffers": 0, "index_buffers": 0, "material_buffers": 0, "world_line_buffers": 0, "vertex_bytes": vertices * VERTEX_STRIDE, "index_bytes": 0
```

没有留豁免、没有登记"已知会红"。那条判据同时补了两样：

- **前提**：这一跑至少上传了三次，所以它回答的那条记录不是"第一次拿到几何的那一拍"（否则那几格答的是第一拍，判据就判错了对象）。
- **反证**：`test_a_wrong_cell_is_red_and_names_the_number_it_read` 现在也把索引那一格 doctored 过（把 `created_index_buffers` 填成 5）——填错要红，并点名那个数。

产品侧的反证在上面（反证一）：那一处破坏让 62 号模块那条判据也红了（`created_index_buffers=1`，期望 0）。

### 验收

- `mise run build` → OK。
- `mise run build` → OK。
- `mise run test -j 4 --pattern 'test_176*'` → 6 cases，0 failed；读数文件 `build/test-results/20261021T194718Z-pattern-j4.txt`。
- `mise run test --tier full --pattern 'test_62*'`（62 号模块是全量档专属的）→ 25 cases，0 failed；读数文件 `build/test-results/20261021T194032Z-pattern-j8.txt`。
- `mise run test -j 4`（快档）→ 3115 cases，0 failed / 0 errored / 0 skipped / 0 unknown；读数文件 `build/test-results/20261021T193755Z-fast-j4.txt`。
- 上面三行跑的是**格式化之后**的那一版源码（提交钩子的 clang-format 先跑过一遍，本地的格式化是同一支工具，结果逐字相同：`mise exec -- clang-format --dry-run -Werror` 干净）。两条反证的红与绿也都是那一版源码上跑的。
- 绘制仍然只经渲染核心那一处：那条判据（`tests/test_151_the_render_core_is_the_only_way_to_draw.py`）一个字没改，在快档里绿。
- 没有加任何取钟、等待与时长上界；新格里的数全是产品自己数出来的。

### 边界（做不了 / 想改但不在本票文件清单里的）

- **上传账那条读数只答最后一条记录**（`Viewport::uploads().back()`，那一条读数在 `src/gui/shell.cpp` 里，不在本票清单里）。于是"这一族**重建过**"那一头只能从"第一次拿到几何的那一拍"读到，而那一拍能不能正好是最后一条记录取决于这一跑上传了几次（布局落定会多交几遍画面）。本票的判据因此把射程写成"没变的那一拍"（命中方向），并用前提（上传次数）自报它判的是哪一拍；反例臂与 doctored 那一臂补上了"这一格能看见非零"那一头。要让上传账答任意一条记录，得改 `src/gui/shell.cpp`（清单外）。
- **顶点流仍是会话侧那块共享缓冲**（03 号票的代价）：视口拿到的是那块缓冲的句柄，下一拍原地覆写。`RenderCore::upload` 把当时的字节抄进 GPU 缓冲（`updateDynamicBuffer` 在调用处就拷走），所以抄走的是"抄的那一刻"的字节，而这一拍的身份是场景自己的身份。这条错配这一票没有引入、也没有绕过（改之前也是抄那一块共享缓冲的当下字节）；现在多出来的一处可见面是：缓冲被复用之后不再被"新建"重置，于是"GPU 里那一份"与"身份说的那一拍"的错配会一直留到下一次上传为止。真正要修的是源那一侧（会话不许写已经交出去的缓冲），那是后面那张票的事。
- `src/gui/gpu_frame.cpp`（离屏那一帧，CLI 的算子）也用渲染核心：它每帧新建一个核心，所以那里每一族都建一次，行为一个字没变；它没有资产几何身份（`asset_geometry_id` = 0），于是索引那一族永远不命中 —— 那正是那一族该有的样子（每帧一份新的）。
- `src/gui/viewport.h` **没改**（`UploadRecord` 已经带着 02 号票那几格）。
