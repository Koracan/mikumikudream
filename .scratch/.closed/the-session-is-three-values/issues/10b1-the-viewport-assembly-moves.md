# 10b1: 视口装配搬进新层，批字节逐字相同

**What to build:** 视口装配——"这一份值与视图在这一对像素上装出来的一批字节"——搬进新层。算法搬：`src/session/viewport_scene.{h,cpp}` 那一份（`ViewportScene`、`ViewportSceneRequest`、`SessionSceneRequest`、`ViewportAssembly`、`VertexStream`/`IndexStream`/`MaterialSegments`/`AssetGeometryCache`/`VertexStreamPool`、实例姿态身份与批身份、上传账那几格）进算子层，装配那一槽（旧 `session/derived_store.h` 的 `mutable ViewportAssembly assembly`）进 `operators_next/derived_store.h`（连同它自己的 `bytes()` 与丢弃序，账的版本号 +1）。"手里那一张画面"那三份（`AppViewport`、`AppPictureVersion`、`AppPictureInHand`）进宿主层：它是宿主那一格，不是派生量。编排按新会话重写：今天 `assemble_viewport_scene(request, TimelineSession &, ViewportAssembly *)` 自己 `session.go_to(...)` 再读 `session.evaluator().results()`、`session.model_at()`、`session.edit()`、`session.assets()`；新的取法是「三份值 + 存储」四站——帧来自 `the_frame_this_session_stands_on(edit, view)`，世界来自 `the_world_stands_on_the_frame(edit, view, frame)`，姿态来自存储的 `RigSlot`（`the_derived_store().the_pose_at(...)`），相机来自 `the_camera_the_viewport_looks_through(edit, view, frame)`（与 `picture.cpp` 已经走通的那一条同一条）。屏幕那一半（`set_scene`、`arm_beat_present`、`the_window_already_holds`、上传账的读者）仍归界面层。

**Blocked by:** 10b

**Status:** ready-for-agent

- [ ] `src/session/viewport_scene.{h,cpp}` 的定义在新层有家（贴搬前 / 搬后的行数；旧的两份删掉，不留转发头）
- [ ] 装配那一槽进 `operators_next/derived_store.h`：它的 `bytes()`、它在丢弃序里的位置、`kDroppableCellCount`/`kDerivedCellCount` 与账的版本号（+1），贴 `derived_store` 那一条读数
- [ ] 手里那一张画面（`AppViewport` / `AppPictureVersion` / `AppPictureInHand`）住 `src/host_next/`；界面的读者只读它，不另存一份版本
- [ ] **同一份值与视图装配出的那一批逐字相同**：同一份工程、同一帧、同一对像素，两棵树各装一次，比批身份与 `sha256`、实例数、顶点 / 索引字节、每模型 `skin` 计数、`written_instances`、`asset_geometry_hits`、`bone_matrix_rows` / `bone_matrix_bytes` / `morph_weight_bytes`、以及那一批的 `ViewportScene::ok`（贴两边的 `[VIEWPORT]` 行与 `appearance` 答案）
- [ ] 0 份模型照出一帧（帧号、相机、身份都在，顶点与索引都是 0）
- [ ] 装配不再自己推世界：它读存储里世界那一格；删掉存储重放一遍，批字节不变（贴读数）
- [ ] 界面层那一半只读这一份：`the_beat.cpp` 的交接与 `viewport.cpp` 的 `set_scene` / 上传账不另拼一份几何（读数：`grep -rn 'evaluation_model_sources_of\|build_skin_mesh' src/gui` 为空）
- [ ] 器械 `instrument done steps=442 failures=0` 逐字不变；fast 134 绿；full 196 绿（先 `mise run portable-build`）
- [ ] 没有为迁移留兼容口（别名、转发、兼容 accessor、临时打包结构、旧签名并存）

## Comments

为什么在 10b4 之前：39 条里 `beat_viewport` 的答案要交一批字节给控件，`camera_gizmo` 与 `pixel_of` 要同一对像素上的几何；没有这一票，那几条只能继续住在旧层。裁决（2026-11-13）：它们留在旧层，到 10b4 才换形状，不为凑数先换签名。

为什么画面归宿主层而不是算子层：`AppPictureInHand` 的三格里有一格是"这张交到控件手里了没有"——一份预算删不掉它，换一份文档才清它；派生量跟着算它的那一层，运行现场跟着宿主。

一处代价：装配读的四站里有三站（世界、姿态、相机）在新层已经是 `picture.cpp` 用熟的那三处，于是"画一张 PNG"与"装一批给视口"在这一票之后是同一份取法的两个读者；这正是一条事实一处来源，代价是装配的编排要按新形状重写一遍（算法一行不改）。

临时边：旧层借新层的装配（`AppSession::assemble_the_view` 一处），与 10a 记下的方向相同，随 11 消失。
