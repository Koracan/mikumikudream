# 08: 控制端口连拍不重建设备与静态几何

**What to build:** 离屏渲染的设备、目标与核心由会话宿主持有，按"设备 + 尺寸"判是否可复用；同一尺寸下连续要图不再重建设备、目标、管线，也不再重传静态几何。尺寸一变就重建目标与管线，静态几何与贴图表按身份留。退出前显式释放。

收益只对"一进程多次"成立：命令行一进程只跑一条算子，那一侧的离屏渲染永远是一次。

**Blocked by:** 无（可以立刻开工）

**Status:** resolved

- [x] 一进程连要五张同尺寸的图：设备与管线创建次数为 1，静态几何上传次数为 1（新两格读数）
- [x] 中间改一次尺寸再要图：目标与管线各重建一次，静态几何不重传
- [x] 进程退出时目标与设备被显式释放，退出过程不留下资源未释放的告警
- [x] 只有 CPU 渲染器的那一版程序里，这一条路径仍然是一次具名拒绝，不悄悄退回 CPU
- [x] 反证：注入"每次要图都新建设备"，第一条必红

## Report

### 做了什么（逐条对验收点）

1. 一个"离屏会话"所有者。`mmdm::gui::OffscreenFrame`（`src/gpu_render/offscreen_frame.h/.cpp`）持有设备
   （`QRhi`）、目标（颜色纹理 / 深度 / render pass / 渲染目标）、`RenderCore`、上一次的尺寸，以及那四格账
   （`cpu_render::RenderFacts`：devices / targets / pipelines / static_geometry_uploads，整台宿主的一生）。
   它住会话宿主：`mmdm::SessionHost`（`src/control/host.h/.cpp`）有一格
   `std::unique_ptr<mmdm::OffscreenSession>`，第一次有人要时才建（`SessionHost::offscreen()`）。类型本身以
   Qt-free 的抽象基类 `mmdm::OffscreenSession`（`src/session/offscreen_session.h`）声明，所以 `mmdm_control`
   与 `mmdm_session` 仍然不链 Qt；具体那一个由各自的前端交：有界面层的那一版是
   `gpu_render/offscreen_frame.cpp`，`mmdm.exe` 那一版是 `src/cli/offscreen_session.cpp`（交空）。
2. 按"设备 + 尺寸"判复用：`OffscreenFrame::the_device_and_the_target_for()` 是唯一一处比较 —— 同一块设备
   同一个尺寸就一个东西都不重建；设备换了整套重来；尺寸换了只重开目标（targets 加 1），下一步
   `core_.prepared_for()` 说管线不属于这个目标，于是 `prepare()` 重建设备那一层（pipelines 加 1）。
   `RenderCore::prepare()` 因此只放下与管线布局绑在一起的那一族（逐段材质的着色资源与它的 uniform 缓冲），
   顶点 / 索引 / 世界线 / 贴图表按身份留着 —— 这就是"静态几何不重传"。
3. 静态几何按身份留：`RenderInstanceView` 多一格 `asset_geometry_id`（`src/cpu_render/renderer.h`），
   `render/frame_image.cpp` 从装配那一批的 `ViewportInstanceData::geometry->id` 填它，离屏那一帧再把它交给
   `RenderCoreInstance`。索引流因此按资产身份命中（`created_index_buffers == 0`），
   `static_geometry_uploads` 只在真的又传了一次时才涨。世界线那一族的身份改成显示声明那三个开关
   （以前离屏那一帧从没填过它，于是"网格关掉"会留着旧的那一批线）。
4. 读数落在 `render_frame` 的答案行（`src/render/render_frame_declaration.cpp`）：既有九格之后追加
   `devices= targets= pipelines= static_geometry_uploads=`；无头那一路的答案 JSON
   （`render_frame_operator.cpp`）也带这四格。cpu 渲染器把它们留在 0 上（它确实一个也没建），
   所以这一行的形状不随渲染器变。
5. 身份表那一行：`offscreen_device` 改成 `has_a_reading=true`，`advanced_by` 是唯一那一处
   `OffscreenFrame::the_device_and_the_target_for()`，`read_by` 补上"答案行那四格"。
6. 退出前显式释放，两处各点名：`run_the_host`（`src/cli/session_host.cpp`，`port.stop()` 之前）与
   `runWindow`（`src/gui/window_launch.cpp`，`app.exec()` 之后）。两处都印产品自己那一行
   `[OK] offscreen session: released devices= targets= pipelines= static_geometry_uploads=`。
   第三处是 `~MainWindow`（`src/gui/shell.cpp`）：界面层有十二个入口各自造一个 `QApplication`，而宿主是
   进程级单例、比它们都活得久；窗口对象是唯一一个在所有窗口入口里都先于 QApplication 死掉的东西，
   所以同一个点名函数也在那里调一次（幂等：第二次数不到东西就不印）。靠栈序释放就是拿一块已经不在的
   设备去放资源。
7. 反证开关：`$MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME`（默认关；开时产品自己打一行 `[WARN] ... TEST
   INJECTION ...`）。开时每一张图先把手上的设备整套放下再建，于是四个数每张各涨一。
8. 门（只有 cpu 的那一版仍是具名拒绝）：`mmdm.exe` 那一版的渲染器表里没有 gpu 那一格
   （`src/cli/interface_layer_renderers.cpp`），`why_not_available` 那一句是 `renderer_registry.cpp` 的
   "这一版没有这个名字"，端口那一路与命令行那一路都是 rc=2、不留文件；`tests/test_295` 判端口那一路
   （命令行那一路由 `test_153` 判）。另外，`the_gpu_cannot_draw_now()` 不再每问一次就建一个 8x8 目标加一份
   核心再丢掉：它现在只保证"那一台要画图的设备建得起来"（建出来的就是常驻那一台，计在 devices 里），
   贴着图的管线建不建得起来由第一张图说出来（同一句具名理由）。"门之外不许先建"因此有了读数：
   一台拿不到 RHI 的宿主上，那一行说它建过的设备是 0。

### 读数长什么样（这一跑，真显示窗口，single-joint-pendulum 第 5 帧）

同一个尺寸连要五张图（每张的答案行都一样，五张 PNG 逐字节相同）：

`T293` picture #0: {'devices': 1, 'targets': 1, 'pipelines': 1, 'static_geometry_uploads': 1} size=(702, 529)
`T293` picture #1..4: 同一对数字；五张的 sha256 全是
5318a9a2c624e44d55b9ce82f36204943256d35a049b778ee28538b1e5b88070

改一次尺寸（divider: 视口 529 -> 494 px）再要图：

`T294` the picture size went (702, 529) -> (702, 494)
`T294` picture after the resize #0: {'devices': 1, 'targets': 2, 'pipelines': 2, 'static_geometry_uploads': 1}
`T294` picture after the resize #1: {'devices': 1, 'targets': 2, 'pipelines': 2, 'static_geometry_uploads': 1}
`T294` released: {'devices': 1, 'targets': 2, 'pipelines': 2, 'static_geometry_uploads': 1}
       (the last picture said the same), exit code 0

门那一台（离屏平台，选 gpu 被拒之后退出）：

`T295` the gate's host released: {'devices': 0, 'targets': 0, 'pipelines': 0,
       'static_geometry_uploads': 0}, exit code 0

### 反证（产品级注入，原始红）

`$MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME=1`，同一串请求（五张同尺寸 + 一次改尺寸 + 两张）：

`T295` the injected run: [{'devices': 2, 'targets': 1, 'pipelines': 1, 'static_geometry_uploads': 1},
       {'devices': 3, 'targets': 2, 'pipelines': 2, 'static_geometry_uploads': 2},
       {'devices': 4, 'targets': 3, 'pipelines': 3, 'static_geometry_uploads': 3},
       {'devices': 5, 'targets': 4, 'pipelines': 4, 'static_geometry_uploads': 4},
       {'devices': 6, 'targets': 5, 'pipelines': 5, 'static_geometry_uploads': 5}]
`T295` 293's judge, red: picture #0: the devices cell reads 2, expected 1 (the reading is {'devices': 2, ...})
`T295` 294's judge, red: the picture after the resize: the devices cell reads 7, expected 6 ...;
       the static_geometry_uploads cell reads 6, expected 5

293 与 294 的正控就是上面那两段读数（同一个判定函数在它们上面是绿的），所以红的不是判据本身。
同一跑里产品自己那一行（只印一次）：`[WARN] $MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME=1 is injected: every
offscreen picture builds a new device, target and pipeline (this is a TEST INJECTION, not a normal path)`。

改形前的红（这一票开工时必红、现在绿）：293 / 294 那行答案里没有那四格，读它的时候是
`the render_frame line carries no devices, targets, pipelines, static_geometry_uploads cell`。

### 改形的既有判据清单与理由

- `tests/test_289_the_identity_table.py`（票 01 的模块，唯一改形的既有判据）：删了"离屏设备那一行是唯一
  没有读数的那一行、并且不许有推进点"那一条（`no_reading_problems` 与 `NO_READING`），以及
  `advancing_problems` 里对应的那一支。理由：08 给了它出口 —— 它现在有读数（答案行那四格）、有一个推进点，
  票 01 那条判据判的事实已经不成立，留着就是一条会说谎的判据。四条里的第四条改成"摘要行那一格
  （`identities=<行数>`）与表自己的行数相同"（原来它与那条一起判，现在单独一条）。重新立的条件写在模块的
  docstring 里：哪一天这一段读数回到身份表里，那一条再按那一格写。
- `tests/window_ledger.py`：293 / 294 / 295 各登记一行窗口冷启预算（293 是 1，294 是 1，295 是 2）与宿主
  分布表的一行理由（三处都是 `[window-run]`：离屏的 gpu 只在有 RHI 的真显示窗口里画得出来）。295 的第三臂
  在 `mmdm.exe`（不链 Qt）上，不占窗口冷启。
- `tests/test_153` / `test_166` 一个字都没动（它们的期望原样成立：同一请求两次逐字节同图那一臂是 cpu 那一路）。
- 没有别的既有判据被改：答案行是加四格（既有九格与次序一个不差），`render_frame` 的参数表、两条路、拒绝的
  措辞都没有动。

### 验收读数（这一趟真跑的）

- `mise run build` -> [OK] build/mmdm.exe（exe-sha256=3a22c89563e9c282758689e908205f4983476d94b00be10441c02e635bdec37c）。
- `mise run test --tier fast --pattern 'test_29*' --no-build -j 5` -> cases=25 passed=25 green（293 / 294 / 295 与
  289 都在这一个 pattern 里）。
- `mise run test --tier fast --pattern 'test_29*|test_153*|test_166*' --no-build -j 5` -> cases=52 passed=52
  failed=0 errored=0 skipped=0 unknown=0 => green。
- `mise run test --tier fast -j 5`（整档快档）-> cases=2195 passed=2195 failed=0 errored=0 skipped=0
  unknown=0 => green（build/test-results/20261029T154206Z-fast-j5.txt）。
- @mise run test --tier self-test -j 5@（自检档：这一票改了 @tests/window_ledger.py@，那一半属于测试机器）-> cases=398 passed=398 failed=0 errored=0 skipped=0
  unknown=0 => green（里面有窗口冷启预算与宿主分布表那两张表的对账、
  源树格式、注释与判据不取钟那几条）。
- 同一天有一趟整档红过一条：`test_110_first_press_shows_the_session` 的 "the window holds nothing until a
  request names the appearance"（读的是窗口自己上交那一批的时机）。单独跑三趟都是绿的，票 01 的验收读数里
  也记过同一条在同一棵树上偶发红；它一格也不读本票的任何读数（它读的是窗口的上交时机），记在这里免得下一趟
  把这条红当成这一票的回退。

### 给后面票（10：`RenderCore` 上加蒙皮那一半）的契约

- 所有者与核心的边界：`OffscreenFrame` 只决定"哪块设备、哪个目标、要不要重开管线"，`RenderCore` 只回答
  prepare / upload / draw 三件事。加一族新的缓冲（骨矩阵流）不要进所有者：它挂在 `RenderCoreFrame` 上
  （`OffscreenFrame::the_frame_of()` 是唯一造它的地方），由 `RenderCore::upload()` 按自己的身份决定传不传。
- `RenderCore::prepare()` 只许放下与管线布局绑在一起的那一族（现在是逐段材质的着色资源与它的 uniform
  缓冲）。新加的缓冲如果是"数据"，要像顶点 / 索引 / 世界线那样在 prepare 之后留下 —— 尺寸一变不重传这条
  判据（`test_294`）就判它。
- 那四格账是 `RenderFacts` 的四个字段：加一族就加一格，不要改这四个的意思；`render_frame` 的答案行按名字读。
- 反证缝的名字：`$MMDM_OFFSCREEN_NEW_DEVICE_PER_FRAME=1`（一处读环境变量，开时产品自己打一行 `[WARN]`）。

## 判不了什么

不判两个渲染器之间的差异；不判窗口那条视口路径；不判同进程两套设备并存的真实代价（这一条要靠跑，本批不跑）。

- 判不了"释放发生在 Qt 收尾之前"这件事的次序：那一行只说明是产品自己点名放的，而不是栈序；次序只有产品自己的代码说得清。
- 判不了"没变的东西一个字节都没传"：本票只报"资产几何又传上去过几张"这一个数（索引流），顶点流每拍照旧整条传（它随帧变，这一批不改它）。
- 判不了"门之外没有人偷偷建过设备"的全部：第二臂只看得见这一台宿主自己报出来的那四个数。
- 判不了建一次设备要多久：没有一处取钟，也没有一处把时长交给超时参数。
