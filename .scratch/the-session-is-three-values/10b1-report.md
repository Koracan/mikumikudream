1	# 10b1 报告：视口装配搬进算子层，批字节逐字相同
2	
3	分支 `stageii/10b1-the-viewport-assembly`，基线 `da753c25`（已把 main 的两笔裁决票面并进来）。四个提交 + 这份报告：
4	
5	| 提交 | 内容 |
6	| --- | --- |
7	| `84e80055` | `viewport_scene.{h,cpp}` 搬进 `src/operators_next/`：两份文件原样、只有自己那一行 include 不同；另 15 个文件改 include；旧层加一条借用的链接边 |
8	| `d8b73c88` | 手里那一张画面的三份进 `src/host_next/app_picture.h` |
9	| `465d362c` | 装配那一槽进 `operators_next/derived_store.h`；编排按四站重写；相机那两格从四份合成一处 |
10	| `4ef563fe` | 没有调用点的那个装配器（数据那一路与它的 JSON dump）删掉 |
11	
12	## 一、搬了什么
13	
14	| 文件 | 搬前 | 搬后 | 差 |
15	| --- | --- | --- | --- |
16	| `viewport_scene.h` | 348（`src/session/`） | 326（`src/operators_next/`） | −22：死声明（数据那一路的请求结构、它的实例数常量、JSON dump、整批字节尺子、`AssetIdentity::text`、实例上两个从没写过的摘要格） |
17	| `viewport_scene.cpp` | 1153 | 729 | −424：搬过来原样 1153，编排重写换成 191 行（旧的`assemble_viewport_scene` 190 行），随后删掉数据那一路与它的 JSON dump 那一截 |
18	| 合计 | 1501 | 1055 | −446 |
19	
20	搬的那一步（`84e80055`）是纯搬家：两份文件的 diff 只有自己那一行 include，以及 `assemble_viewport_scene` 的调用点还没改（那一笔在第三个提交）。命名空间仍是 `mmdm::session`：搬的是"定义的家"，不是名字——名字那一件事归票 14，10a 搬三份值时也是这样。
21	
22	include 那一行在 16 个文件里各改一次：`src/gui` 3（`interface_reading_operators.cpp`、`the_beat.cpp`、`viewport.h`）、`src/operators` 2、`src/render` 1、`src/session` 9、搬走的那份文件自己 1。`git grep 'session/viewport_scene'` 全仓零命中，没有转发头。
23	
24	### 那一条借用边
25	
26	装配搬走了，可产品里造这一批的仍然是旧会话（`AppSession::assemble_the_view` 一处调用），于是 `mmdm_session → mmdm_operators_next` 这一条边今天必须有；而新层本来就借旧层那四处算法（`asset_of_the_model`、`scene_camera_at`、`bone_overlay_facts_of`、`the_timeline_end`），所以两条库互相点名，CMake 按强连通分量重复库名，链接通过：
27	
28	```
29	src\operators_next\mmdm_operators_next.lib
30	src\session\mmdm_session.lib
31	src\operators_next\mmdm_operators_next.lib
32	...
33	src\session\mmdm_session.lib
34	```
35	
36	两个方向都是临时的：这一票新加的那一条随 11 一起消失（旧层被删就没有人再借装配），旧层那条已经记在 11 的清单里。
37	
38	旧层碰到的落点一共五处，都只是"这一格现在住在别人家里"，与改前碰 `derived_.assembly` 的是同一批地方，一处不多：
39	
40	- `AppSession::assemble_the_view`：唯一装配点，改调新层那一个函数；
41	- `AppSession::swap_the_project`（新开一份工程）、`delete_model`（少一份模型）、`reload_with_profile`（换档位）：`forget_the_batch` / `forget_the_model`；
42	- `src/operators/session_rows.cpp` 的 `appearance` 读数：`vertex_buffer_*` 那三格读新层那一格里的池（旧的三条 `AppSession` accessor 与 `asset_geometry_slots` 一起删掉，它们只剩这一条读者）。
43	
44	## 二、装配那一槽的形状
45	
46	`operators_next/derived_store.h`：
47	
48	```
49	    session::ViewportAssembly assembly;
50	```
51	
52	- **`bytes()` 怎么算**：它就是 `ViewportAssembly::bytes()`，一行 `static_cast<long long>(resident_bytes())`；`resident_bytes()` 本来是装配那一份的尺子（资产几何 + 逐池缓冲 + 上一批实例 + 两条记录），这一票只给它换了一个返回类型，没有第二把尺子。账里那一行读的就是它：`CellAccount{"assembly", assembly.bytes(), dropped.assembly}`。
53	- **可丢，丢的是批那一半**：`let_it_go()` = `forget_the_batch()`（上一批实例、逐池的顶点流、那两条记录），没有批可丢时答 false。**资产几何留着**，理由不是"懒得写"：控件手里那一批持有的是同一批 `AssetGeometryRef`（共享所有权），存储这一份引用不是那份内存——删掉它一个字节也放不出来，只是让下一拍重建一次网格。代价写明：解析过资产之后这一格不会归零，所以 `settle()` 的循环靠 `let_it_go()` 答 false 停住，而不是靠它降到 0。
54	- **丢弃序里的位置**：`product_evidence` 之后、`rig` 之前。丢它要重写每份实例一条顶点流、再把这一拍的骨矩阵哈希一遍，而它所依据的那份姿态是另一格（丢姿态要一次求值），所以它比姿态便宜、比记账贵。
55	- **计数与版本**：`kDroppableCellCount` 10 → **11**，`kDerivedCellCount` 12 → **13**，账的 edition `kTheLedgerVersion` 7 → **8**。
56	
57	`derived_store` 那一条读数（器械 `step=24`，改前 / 改后各一行）：
58	
59	```
60	BASE step=24 ... text={"version":7,...,"held":{"gesture":0,"profile":0,"timeline_end":0,"parsed_graphs":0,"derived_graphs":0,"controller_graph":0,"row_model":0,"frames":0,"product_evidence":0,"rig":2366,"state":161,"world":8340},"dropped":{...,"rig":1,"state":0,"world":0},...}
61	NEW  step=24 ... text={"version":8,...,"held":{"gesture":0,...,"product_evidence":0,"assembly":0,"rig":2366,"state":161,"world":8340},"dropped":{...,"product_evidence":0,"assembly":0,"rig":1,"state":0,"world":0},...}
62	```
63	
64	器械里这一格是 0，因为器械没有一步装配视口批次（票面要求 `steps=442` 逐字不变，不许加步；装配的第一条算子在 10b4 才来）。这一格非 0 的证据在 `appearance` 那两格上——它们读的就是这一格里的池：
65	
66	```
67	vertex_buffer_writes=1 vertex_buffer_allocations=1 vertex_buffer_writes_on_a_held_buffer=0
68	```
(End of file - total 68 lines)
1	
2	## 三、编排：四站
3	
4	新签名（`operators_next/viewport_scene.h`）：
5	
6	```
7	ViewportScene assemble_viewport_scene(const SessionSceneRequest &request, const EditData &edit, const View &view);
8	```
9	
10	三份值里的两份 + 这一次调用的请求，派生存储按层内取用点拿（不上形参），交出去的一批落进存储那一格。四站与 `picture.cpp` 是同一条：
11	
12	1. **帧**：`operators::the_frame_this_session_stands_on(edit, view)`——游标压进时间线自己的区间；旧那份 `request.frame` 那一格与它那句"会话站着的是另一帧、拒绝装配"一起没了：帧不再由调用者点名，于是没有可以对不上的第二处。
13	2. **世界**：`operators::the_world_stands_on_the_frame(edit, the_world_view, frame)`。`the_world_view` 是 `request.world_start == StartFrame` 时把预览那一格写成 `export` 的那份视图（渲染帧那一条仍旧永远要导出那一套，其余两条与视图此刻的预览一致），于是"世界按哪一套走"仍然是请求说了算，而键（世界与姿态的键都读视图的预览格）由值说了算。
14	3. **姿态**：`the_derived_store().the_pose_at(edit, the_world_view, frame)`。
15	4. **相机**：`operators::the_camera_the_viewport_looks_through(edit, view, frame)`，相机矩阵摘要 `scene_camera_matrix_sha256(camera.camera, aspect)`（旧那一条经旧存储的一格备忘，算的是同一个函数，值相同）。
16	
17	装配自己不再推世界、不再自己求值、不再读会话：它读的那五处（帧、世界、姿态、相机、资产表）在新层都已经有家。相机那两格在 `operators_next` 里原本有四份（`gizmo_machine.cpp` 的定义、`rig_family.cpp` 的匿名命名空间、`picture.cpp` 的定义、`view_writes.cpp` 的调用点），这一票合成一处：`operators_next/values.{h,cpp}` 的 `the_scene_camera_at` 与 `the_camera_the_viewport_looks_through`（四份的定义逐字相同，删的是副本，不是三处行为）。
18	
19	旧存储那一格跟着消失：`session/derived_store` 的 `DerivedKind::assembly`、它的 `held_of` / `evict_one` 两支与那一格成员全部删掉，`kDerivedKindCount` 5 → 4，旧账 edition 3 → **4**（那一份读数自己说"这一版少了一类"）。`GizmoSession` 自己那一份常驻装配（`gesture_assembly_`）也删掉：它服务的上传证据那条路没有写者（`GizmoGesture::upload_evidence` 全仓零写者），而"两份常驻装配"正是"一处事实两处来源"。
20	
21	## 四、判据
22	
23	### 4.1 同一份值与视图装出的那一批
24	
25	同一份工程（`assets/fixtures/chain-hang.pmx`，0..30 帧），同一对像素（窗口控件那一对），两棵树各跑同一条脚本（`set_frame(10)` → `beat_viewport` → `appearance` → `set_frame(15)` → `beat_viewport` → `appearance`）；两棵树的 exe 都放在 `build/` 里跑（档位那一格按 exe 所在目录解析，换目录跑读数是另一份）。
26	
27	`[VIEWPORT]` 那一行（帧 10）：
28	
29	```
30	BASE [VIEWPORT] window op 1 viewport=756x543 viewport_at=256,17 session_frame=10 scene_frame=10 scene_upload=frame:10/start:0/preview:export/pose:1/edit:0524204364879edf1e996e7ef36d2eaa30d4f3fbc2405f8f85e30a7d43977b0e/instances:1/vertices:24/indices:72/poses:1=1 conclusion_frame=10 conclusion_upload=frame:10/start:0/preview:export/pose:1/edit:0524204364879edf1e996e7ef36d2eaa30d4f3fbc2405f8f85e30a7d43977b0e/instances:1/vertices:24/indices:72/poses:1=1 conclusion_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e aspect=1.3922652 camera=051f71c317e5e295b2f71b08aaba6a468f85725fbd802d161567bde9033ec9fc uploads=0 upload_identity=- upload_frame=0 upload_vertex_bytes=0 upload_bone_matrix_bytes=0 upload_bone_matrix_rows=0 upload_morph_weight_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
31	NEW  [VIEWPORT] window op 1 viewport=756x543 viewport_at=256,17 session_frame=10 scene_frame=10 scene_upload=frame:10/start:0/preview:export/pose:22/edit:0524204364879edf1e996e7ef36d2eaa30d4f3fbc2405f8f85e30a7d43977b0e/instances:1/vertices:24/indices:72/poses:1=22 conclusion_frame=10 conclusion_upload=frame:10/start:0/preview:export/pose:22/edit:0524204364879edf1e996e7ef36d2eaa30d4f3fbc2405f8f85e30a7d43977b0e/instances:1/vertices:24/indices:72/poses:1=22 conclusion_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e aspect=1.3922652 camera=051f71c317e5e295b2f71b08aaba6a468f85725fbd802d161567bde9033ec9fc uploads=0 upload_identity=- upload_frame=0 upload_vertex_bytes=0 upload_bone_matrix_bytes=0 upload_bone_matrix_rows=0 upload_morph_weight_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
32	```
33	
34	帧 15 那一对（`window op 4`）逐格同样，只有 `pose:1` → `pose:32`、`poses:1=1` → `poses:1=22` 两处不同，`conclusion_batch_sha256` 仍是 `eca1139f…`。
35	
36	`appearance` 的答案（`window op 5`，逐格读；十一条里只有第 1、8、9 条不同）：
37	
38	| 格 | BASE | NEW |
39	| --- | --- | --- |
40	| `batch_sha256` | `eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e` | 同左 |
41	| 顶点 + 索引 | `24 vertices + 72 indices` | 同左 |
42	| `identity` | `frame:15/…/pose:1/edit:0524…/instances:1/vertices:24/indices:72/poses:1=1` | 同左，只有 `pose:32` / `poses:1=22` |
43	| `camera_matrix_sha256` | `f76bc0ca916f9a811c051ad8875ff9701a781ace68a6f78d3012fcbcec5b26b9` | 同左 |
44	| 资产几何 | `asset_geometry_id=1 asset_geometry_reused=yes` | 同左 |
45	| 骨矩阵 / 形态 | `bone matrices 8 x 64 = 512 bytes and morph weights 16 bytes this beat` | 同左 |
46	| `skin_count` / `by_model` / `vertex_stream_writes` | `0` / `-` / `0` | 同左 |
47	| `instance_streams` | `hit` | 同左 |
48	| `instance_stream_whys` | `pose_held_and_version_held` | `version_held` |
49	| `version_read_bone_matrix_rows` | `0` | `8` |
50	| `vertex_buffer_*` | `1 / 1 / 0` | 同左 |
51	
52	帧 10 那一问（`window op 2`，那一批是这一趟第一次装配）逐格相同，只有 `identity` 的 `pose` 一格不同：`skin_count=1 skin_count_by_model=1 vertex_stream_writes=1`、`instance_streams=written instance_stream_whys=nothing_held`、`version_read_bone_matrix_rows=8`、`vertex_buffer_writes=1 vertex_buffer_allocations=1`。
53	
54	**两处不同都不是字节，是计数，而且同一根因**（见第六节第 1 条）：批身份的 `pose:` 那一格是"这台机器交出过几份姿态"的计数器，而两台机器走的帧数不同——旧那份只数它被点名求值的帧，新那份还数导出复演里走过的每一帧（物理写回折回姿态，于是每一帧都算"动过"）。它在帧 15 上把"姿态没动"那条便宜路关掉了，于是那一拍改用版本那条路认领同一批字节：`version_held`、读了 8 行骨矩阵的哈希。字节与它们的摘要一个字没变。
(End of file - total 54 lines)
1	
2	### 4.2 0 份模型照出一帧
3	
4	两棵树逐字相同（空工程，`beat_viewport`）：
5	
6	```
7	BASE [STEP] window op 0 beat_viewport ok=1 ... upload=frame:0/start:0/preview:export/pose:0/edit:0272465493950cd3a12dc782d83a92a8d2b1af8fb389edced2a8c99321e39aa3/instances:0/vertices:0/indices:0/poses:- ... upload_vertices=0 upload_indices=0 upload_frame=0 ...
8	NEW  [STEP] window op 0 beat_viewport ok=1 ... upload=frame:0/start:0/preview:export/pose:0/edit:0272465493950cd3a12dc782d83a92a8d2b1af8fb389edced2a8c99321e39aa3/instances:0/vertices:0/indices:0/poses:- ... upload_vertices=0 upload_indices=0 upload_frame=0 ...
9	```
10	
11	帧号、相机、身份都在，顶点与索引都是 0。
12	
13	### 4.3 装配不再自己推世界：删掉存储重放一遍
14	
15	新那一棵树，同一条脚本：`set_frame(10)` → `beat_viewport` → `derived_store_budget(bytes=1)`（把存储丢到预算以内）→ `beat_viewport`：
16	
17	```
18	BEFORE upload_identity=frame:10/start:0/preview:export/pose:22/edit:0524204364879edf1e996e7ef36d2eaa30d4f3fbc2405f8f85e30a7d43977b0e/instances:1/vertices:24/indices:72/poses:1=22
19	BEFORE upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e
20	AFTER  upload_identity=frame:10/start:0/preview:export/pose:22/edit:0524204364879edf1e996e7ef36d2eaa30d4f3fbc2405f8f85e30a7d43977b0e/instances:1/vertices:24/indices:72/poses:1=22
21	AFTER  upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e
22	```
23	
24	旧账那一侧同一次调用：`held 7551 of 268435456` → `held 907 of 1`、`evicted 8/2/48/0`（行模型 8、帧与记名 2、解析过的图 48；世界不动）。世界、姿态、相机三格都丢过一遍之后重装的这一批，字节一个不差。
25	
26	### 4.4 界面层那一半只读这一份
27	
28	```
29	$ grep -rn 'evaluation_model_sources_of\|build_skin_mesh' src/gui
30	(空)
31	$ grep -rn 'assemble_viewport_scene\|assemble_the_view\|the_picture_in_hand' src/gui
32	src/gui/the_beat.cpp:84:        const session::AppViewport &assembled = session.assemble_the_view(
33	src/gui/the_beat.cpp:113:    const session::AppViewport &held = session.the_picture_in_hand();
34	```
35	
36	`the_beat.cpp` 的交接与 `viewport.cpp` 的 `set_scene` / 上传账只搬字节（`the_catch_up_seam.cpp` 一行未动）：界面层里没有一处拼几何、没有一处建网格。
37	
38	## 五、六条读数
39	
40	| # | 命令 | 读数 |
41	| --- | --- | --- |
42	| 1 | `mise run build` | exit 0，`[OK] build/mmdm.exe`；warning 只有本仓既有的 `src/core/persistent_key_map.h:91` 那一条（改动过的 TU 0 条） |
43	| 1 | `mise run lint` | exit 0（`scripts/lint/source_hygiene.py --all` 零命中）；`clang-format --dry-run --Werror` 对改过的文件 0 处 |
44	| 2 | `./build/shadow_tree_runs.exe`（同一目录下换 exe 各跑一次） | 两边都是 1295 行、`instrument done steps=442 failures=0`；掩掉 `elapsed_ms` 之后只差 7 行，全部是 `derived_store` / `derived_store_budget` 那两族的账（edition 7 → 8，多一格 `assembly`） |
45	| 3 | `./build/mmdm.exe --api-json` | **72 条**，整份 JSON 与基线逐字节相同 |
46	| 3 | `./build/mmdm_gui.exe --api-json` | **111 条 = 72 + 39**，整份 JSON 与基线逐字节相同 |
47	| 4 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0，`dirty=no`、`stale=no`、`@4ef563fe` |
48	| 5 | `mise run test --tier full --no-build -j 6`（先 `mise run portable-build`，exit 0） | `cases=196 passed=196 failed=0 errored=0 skipped=0`，exit 0，`dirty=no`、`stale=no`、`exe-sha256=fe38ef09…`；结果文件 `build/test-results/20261113T041251Z-full-j6.txt` |
49	| 6 | 本文件 | — |
50	
51	## 六、与票面字面不同的四处
52	
53	### 6.1 批身份的 `pose:` 那一格：它是机器的计数器，不是值与视图的函数
54	
55	票面要求"比批身份"，而两边的身份只差这一格：`pose:1` 对 `pose:22`（帧 10）/ `pose:32`（帧 15），实例那一格 `poses:1=1` 对 `poses:1=22`。它不是这一票写坏的：那一格读的是"这台机器的姿态号"，旧那份是 `TimelineSession` 的求值器（只数被点名的帧），新那份是存储里的机器（还数导出复演走过的每一帧——物理写回折回姿态，每一帧都算"动过"）。
56	
57	两条读数说明这台计数器在两个方向上都已经不是值的函数（改前也是这样）：
58	
59	- 同一份值、同一帧、同一对像素，旧那一棵树上一趟走 5 帧与走 10 帧给出的 `pose:` 不同（它数的是走过的路），而字节一个字不差；
60	- 0 份模型那一问两边都是 `pose:0`——没有求值就没有计数，可见它是机器的账。
61	
62	这一票没有为了让这一格对齐去改身份的形状：改它就是改产品输出的一段（`[VIEWPORT]`、`state` 的 `upload_identity`、`appearance` 三处都印它），不该在自己验证不了"两棵树"的票里顺手定，所以把事实与两侧读数留在这里。收尾时这一格还是拿掉了：10b1 合并之后的那一笔 `d516821f` 把 `sequence` 与尾部的 `poses:` 一起从名字里删掉，理由、两个读者的改动与三条路的读数在第九节。
63	
64	### 6.2 借用不是"一处"
65	
66	票面写"旧层借新层的装配（`AppSession::assemble_the_view` 一处）"。装配点确实只有一处；但那**一格**另外还有四个旧层落点（新开工程、删模型、换档位各一次复位，`appearance` 读数读一次池）。它们与改前碰 `derived_.assembly` 的是同一批地方，没有一处是这一票新开的（反而少了 `GizmoSession` 那一份常驻装配与三条 `AppSession` accessor）。另外两层库互相点名，这是"旧层还活着"的必然，随 11 消失。
67	
68	### 6.3 旧层的 `derived_store` 账少了一类：edition 3 → 4
69	
70	那一格搬走之后，旧账从五类变四类（`assembly` 没了）。它是旧层的诊断读数、随 11 消失，但它确实是产品输出的一段，所以按"名字、数字、身份可以改，但要带版本"把 edition 推到 4。器械里那 7 行差异就是它（外加新层那份账的 edition 7 → 8）。
71	
72	### 6.4 删掉的那个装配器
73	
74	`build_viewport_scene`（三条文件路径 → 一批字节）与 `viewport_scene_json`（它的 dump）在全仓零调用点——读它们的那条 `viewport_dump` 算子早就没了。它是新层里的第二份装配实现，所以不随搬；连它自己的请求结构、四个 JSON 小工具、整批字节尺子、`AssetIdentity::text`、实例上两个从没写过的摘要格一起走。读数：`git grep 'build_viewport_scene\|viewport_scene_json\|ViewportSceneRequest' -- src tests tools` 为空。
75	
76	## 七、卫生
77	
78	- 改过的文件都在 1500 行以内：最大的 `viewport_scene.cpp` 729、`operators_next/derived_store.h` 659、`viewport_scene.h` 326、`host_next/app_picture.h` 51。
79	- 新增注释都是英文（新层的那一套），每一条只说"为什么必须在这里"：`ViewportAssembly::bytes` / `let_it_go`、账的丢弃序那一段里新加的一句、`values.h` 那两格相机的声明、`assemble_viewport_scene` 的签名与里面两处（世界那一格从哪来、姿态号怎么算）、新层那一格在存储里的说明。没有一条点名票号或文档，没有 TODO / 欠账。
80	- 没有为迁移留兼容口：旧的两份文件 `git mv` 走了（没有转发头）、旧签名不并存（`assemble_viewport_scene` 只有新那一副）、`build_viewport_scene_from_session`（旧那副的一次性外壳）与三份相机副本一起删掉。
81	- 字符串字面量全英文；CJK 只在既有注释里。
82	
83	## 八、下一票从这里接
84	
85	- **10b4**：`beat_viewport` 接到 `assemble_viewport_scene` 上时，那一条实现读的是三份值 + 存储那一格，`AppSession::assemble_the_view` 那一处借用同时消失。批身份的 `pose:` 那一格不在这一条里了：它在 10b1 收尾时已经拿掉（第九节）。
86	- **11**：`mmdm_session → mmdm_operators_next` 这一条边与旧层那四处落点随旧层一起消失；`GizmoSession` 的 `assemble_upload_scene` / `upload_evidence` 那条没有写者的路也在那时一起走（这一票只拿走了它那份常驻装配）。

## 九、批身份那一处：从机器的计数器换成这一批自己的名字

`d516821f` 是 10b1 合并之后的那一笔：它改了批身份，却没有留下理由与读数。这一节补上，并把判据放进器械。

### 9.1 原来那一格是什么

`ViewportBatchIdentity` 原来有一格 `sequence`，`identity_of` 用 `the_pose_sequence_of(poses)` 填它：把这一帧每个模型的
`ModelEvaluation::pose_serial` 加起来。它是求值器的账——这台机器交出过几份"动过的姿态"，每动一次加一
（`skeleton_evaluator.cpp` 里 `out->pose_serial += 1`）。同一件事的逐实例说法是尾部那一格 `poses:1=22`
（`模型号=姿态号`，由 `InstancePoseIdentity::text()` 拼出来）。

### 9.2 为什么那一格是「机器历史」，不是「这一批是什么」

名字只有一个读者：`MainWindow::the_window_already_holds`，它答的是"现在窗口里这一批就是刚装出来的那一批吗"。
计数器答不了这个问题，它答"这台机器到过哪儿"：

- 同一份值、同一帧、同一对像素，两台机器给出两个名字：4.1 的 `pose:1` 对 `pose:22`（帧 10）/ `pose:32`（帧 15），
  而两边的 `conclusion_batch_sha256` 都是同一个 `eca1139f…`；
- 同一台机器换一条路就给出第三个名字：9.5 的三条路里，同一批字节叫 `pose:67` / `pose:97` / `pose:129`；
- 它还会漏进"字节动没动"的判断：4.1 那张表里 `instance_stream_whys` 两边不同
  （`pose_held_and_version_held` 对 `version_held`），就是这一格把"姿态没动"那条便宜路关掉了。

0 份模型那一问两边都是 `pose:0`（没有求值就没有计数），说的也是同一件事：那是机器的账，不是这一批的事实。

### 9.3 改成什么

```
frame:15/start:0/preview:export/edit:8186bc30647cd7f5dbb897e2cdabaf68c33824af0c05a993d6fb950914720eb8/instances:1/vertices:24/indices:72
```

六格：帧、起始帧、预览、编辑版本（值自己的身份）与三个计数（实例、顶点、索引）。没有计数器，也没有摘要：名字答
"是不是刚装出来的这一批"，"这些字节是什么"是这一批自己的几格（`bone_matrix_sha256`、每份实例的 `beat.version`、
`camera_matrix_sha256`），读数里各自有格，不往名字里挤。

删掉的三处：`ViewportBatchIdentity::sequence`、`ViewportBatchIdentity::instance_poses`、`InstancePoseIdentity::text()`，
以及拼那个数的 `the_pose_sequence_of`。逐实例的姿态号没有消失：它是机器的私钥，答"这些字节动过没有"，装配仍靠它
走便宜那一半（`the_pose_is_the_ones_the_batch_holds`），它只是不再进名字。

名字里没有"姿态动过"这一格之后，这件事由姿态自己的摘要答：`the_window_already_holds`（`src/gui/shell.cpp`）
除了帧、身份、相机摘要与叠加层，现在也比 `bone_matrix_sha256`——姿态可以在帧、视图与编辑数据都不动的时候动
（实时预览带着它自己的世界史）。

### 9.4 tools/ 那两个读者

| 文件 | 跟着改了什么 |
| --- | --- |
| `tools/window_batch.py` | `IDENTITY_RE` 从九格收成六格：删掉 `/pose:` 那一格与尾部那一格 `/poses:`（空批写 `-`，否则 `号=号` 逗号相连）；那段 `#:` 注释改成"六格…一个摘要也没有"。模块 docstring 里"身份里有两个只增的序号（姿态序号 / 编辑版本号）"那一句同时改成同一条判据的说法：身份答"是不是刚装出来的那一批"，"这几个字节变没变"只读内容摘要 |
| `tools/check_portable_window.py` | 它的 `BATCH_IDENTITY_RE` 就是 `window_batch.IDENTITY_RE`，形状自动跟着走；判词那一句 note 的括号里删掉 `pose` 与 `per-instance pose numbers`。判词的原则一字未动——"这一格答'是不是刚交出去的那一批'，从不答'这些字节是什么'"——所以姿态是离开名字，不是换个位置进名字 |

### 9.5 判据：三条路，一份名字，一份字节

判据落在 `tests/probes/probe_the_batch.cpp`（一族一份文件，不往主文件里加），器械里是 `probe=batch`。同一份值
（`assets/fixtures/chain-hang.pmx`，0..30 帧）、同一份视图（`preview:export`）、同一帧（15）、同一对像素（64x64）：

- A：直接 `set_frame(15)`；
- B：先 `set_frame(1..14)` 再回到 15；
- C：先 `reset_physics` 让世界重建（在实时预览里做，`world_builds=2->3`），再回到 15。

三条路各装一次、各读一次名字与那批字节的摘要（原文）：

```
step=6 batch road=direct frame=15 identity=frame:15/start:0/preview:export/edit:8186bc30647cd7f5dbb897e2cdabaf68c33824af0c05a993d6fb950914720eb8/instances:1/vertices:24/indices:72 upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e ok=yes
step=7 batch when=walked-back frames=1..14 cursor=15 ok=yes
step=8 batch road=after-walking-back frame=15 identity=frame:15/start:0/preview:export/edit:8186bc30647cd7f5dbb897e2cdabaf68c33824af0c05a993d6fb950914720eb8/instances:1/vertices:24/indices:72 upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e ok=yes
step=14 batch when=the-world-was-built-again world_builds=2->3 preview=export
step=15 batch road=after-the-world-was-rebuilt frame=15 identity=frame:15/start:0/preview:export/edit:8186bc30647cd7f5dbb897e2cdabaf68c33824af0c05a993d6fb950914720eb8/instances:1/vertices:24/indices:72 upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e ok=yes
step=16 batch when=the-three-roads-compared same_identity=yes same_upload_batch_sha256=yes
probe=batch done steps=16 failures=0
instrument done steps=481 failures=0
```

红证：把那一格改回机器的计数器（`identity_of(...)` 后面追 `/pose:` 加各模型 `pose_serial` 之和），同一条判据（原文）：

```
step=6 batch road=direct frame=15 identity=frame:15/start:0/preview:export/edit:8186bc30647cd7f5dbb897e2cdabaf68c33824af0c05a993d6fb950914720eb8/instances:1/vertices:24/indices:72/pose:67 upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e ok=yes
step=8 batch road=after-walking-back frame=15 identity=frame:15/start:0/preview:export/edit:8186bc30647cd7f5dbb897e2cdabaf68c33824af0c05a993d6fb950914720eb8/instances:1/vertices:24/indices:72/pose:97 upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e ok=yes
step=15 batch road=after-the-world-was-rebuilt frame=15 identity=frame:15/start:0/preview:export/edit:8186bc30647cd7f5dbb897e2cdabaf68c33824af0c05a993d6fb950914720eb8/instances:1/vertices:24/indices:72/pose:129 upload_batch_sha256=eca1139faeeb2bb73bec33f33b972fbe21ab64bd71b3d1c9be2ad5bbdbe6cc8e ok=yes
step=16 batch when=the-three-roads-compared same_identity=no same_upload_batch_sha256=yes
[FAIL] one value, one view, one frame and one pixel pair name the batch the same three times: the name says where the batch stands, never how many poses the machine handed out on the way there
probe=batch done steps=16 failures=1
instrument done steps=481 failures=1
```

改回之后（原文）：

```
step=16 batch when=the-three-roads-compared same_identity=yes same_upload_batch_sha256=yes
[ ok ] the same three roads hand over the same bytes: which bytes these are is a question the batch's own cells answer, not the road that reached them
probe=batch done steps=16 failures=0
instrument done steps=481 failures=0
```

三条路读到的 `upload_batch_sha256` 都是 `eca1139f…`——它就是 `appearance` 的 `batch_sha256`，也是 `state` 的
`upload_batch_sha256` 那一格印的数（同一个函数 `viewport_scene_digest`，同一批字节）。

### 9.6 收尾复跑

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；这一次真正编的只有改过的 TU（其余都是缓存命中），0 条 warning |
| 1 | `mise run lint` | exit 0（`scripts/lint/source_hygiene.py --all` 零命中）；改过的 C++ 文件 `clang-format --dry-run --Werror` 零处 |
| 2 | `./build/shadow_tree_runs.exe` | `instrument done steps=481 failures=0`（加这一族之前 465；多出来的 16 步全在 `batch` 这一族） |
| 3 | `./build/mmdm.exe --api-json` / `./build/mmdm_gui.exe --api-json` | 72 / 111 条，与基线相同 |
| 4 | `mise run test --tier fast --no-build -j 4` | `cases=134 passed=134 failed=0 errored=0 skipped=0`，exit 0，`dirty=no`、`stale=no`；结果文件 `build/test-results/20261113T052426Z-fast-j4.txt` |
| 5 | `mise run test --tier full --no-build -j 4`（先 `mise run portable-build`，exit 0） | `cases=196 passed=196 failed=0 errored=0 skipped=0`，exit 0，`dirty=no`、`stale=no`；结果文件 `build/test-results/20261113T052823Z-full-j4.txt` |

(End of file - total 86 lines)