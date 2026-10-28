# 18: 第一份导入的模型在窗口里当场就要能画

**What to build:** 0 份模型的空工程里按 File 菜单那一行导入 PMX，那一批字节必须在同一条命令里交到控件上。今天它一条命令晚：op 0 交不出画面（[STEP] 的 upload=-、[VIEWPORT] 的 scene_upload=- / conclusion_batch_sha256=-），op 1（导入 VMD）才把 op 0 的那一批交出去。

**Blocked by:** 15（导入那一行改成 import_model 追加一份）

**Status:** resolved

- [x] 先红：打包窗口路径（净化环境、包外 cwd）复现出 op 0 没有批次，并把 op 0 自己报的那一格读出来
- [x] 产品修一句话、一处调用；不改空的场景规则、池的身份/移除/重排、动作导入那几条路
- [x] 快档判据：tests/test_281 加一条臂，读同一次跑已有的 [VIEWPORT] 行（不新起窗口、不动预算）
- [x] 打包判据：窗口路径那八步从红到绿，zip 产出
- [x] 窄跑（-j 4 / -j 8）先红后绿，两次原始输出贴在下面

## Comments

### 真的原因（一句话）

追加一份模型之后只涨了编辑版本、没有作废"站在这一帧"的那次求值：空工程站在第 0 帧、世界也停在第 0 帧，于是同一条命令里的 `reevaluate_after_edit` → `go_to(0)` 在 `seek_world` 那句"世界已经在这一帧且不脏"上直接返回，求值器手里仍是 0 份结果，而场景已经是 1 份 —— 装配按名拒绝（`[FAIL] viewport: the evaluated result does not line up with the scene instance (0 vs 1)`），答案里没有那一批字节，窗口也就没有东西可交、控件不变脏、没有可 flush 的上传。

读法：这一格是产品自己在 [STEP] 行上报的 `upload_error=`，不是从源码推的。

### 做了什么

- `src/session/app_session_load.cpp` 的 `do_add_model`：追加那一步之后补一句 `session_->refresh_after_edit(index)`，与 `delete_model` 那一处同一对调用（先记编辑，再作废这一帧的求值与帧缓存）。之后 `reevaluate_after_edit` 的那一次 `go_to` 真的重算，装配在同一条命令里拿到那一批。
- 这一处也覆盖"往已经有一份模型的场景里再加一份"：同一处、同一句拒绝，读数是 `1 vs 2`。
- 没有改：空的场景那几条规则、池的身份/移除/重排、动作导入（`do_open_motion`）、窗口那一侧的交接与 flush。

### 判据在哪

- 快档 `tests/test_281_the_import_appends_a_model.py` 新增 `test_the_first_import_hands_the_window_a_batch_within_that_step`：不新起窗口，读的是这个模块本来就有的那三跑里的 [VIEWPORT] 行 —— 0 份模型那一跑的导入那一步（第一份）与已有一份那一跑的导入那一步（第二份）。判的是三处同一批：[STEP] 的 `upload` 是一批的身份（instances 那一格是导入后的份数）、[VIEWPORT] 的 `conclusion_batch_sha256` 是 64 位摘要、控件手里那一份（`scene_upload`）与结论里那一份相同；同一份判词喂两条改坏的读数（scene_upload=-、摘要=-）必须红。
- 打包那条路 `tools/check_portable_window.py` 的 (0)/(1)/(3) 与 zip 产出：同一次窗口路径跑。
- 打包判据里有一格是旧的：导入那一行今天落在 `import_model`（15 那一票的决定，能力表与 test_281 都是这么读的），而 (1) 那条仍钉 `command == "open_model"`，于是无论如何"no zip is produced"。把那一格改成 `import_model`：这不是放宽（放宽是"旧名字也算"），是把期望值挪到产品今天报的那一个；同一份判据里"(1) 导入那一步的结论"那一条仍然要求 ok=1 / action / account_delta=1。

### 先红（基线的产品）

打包窗口路径（`python build_repro_window_path.py`，脚本与 `window_path_ops` 同一份；rc=0，判词见下）：

```
[STEP] window op 0 trigger_action action=mmdm_action_import_pmx ok=1 status=ok action=mmdm_action_import_pmx command=import_model account_delta=1 account_lines=1 record_delta=0 record_lines=0 upload=- viewport=- upload_vertices=0 upload_indices=0 upload_frame=0 state=has_session=1 has_model=1 has_motion=0 frame=0 start=0 end=0 load_end=0 undo_depth=1 undo_cursor=1 selected_bone=-1 selected_name='' bones=3 account_lines=1 model='単体落下' model_index=0 model_identity=#1 instances=1 from_project=0 project='' profile=stable profile_origin=builtin-default physics=on substeps=2 preview=export candidate_poses=0 candidate_morphs=0 dirty=1 upload_error=[FAIL] viewport: the evaluated result does not line up with the scene instance (0 vs 1): refuse to upload misaligned geometry message=adding model '...\single-body-drop.pmx': it is model 0 ('...\single-body-drop.pmx'), 3 bones; the scene now holds 1 model instance(s) and the current model is the added one (the models that were there keep their indices and their motion: nothing was removed, reordered or swapped); one undo step takes it back out
[VIEWPORT] window op 0 viewport=996x543 viewport_at=256,17 session_frame=0 scene_frame=0 scene_upload=- conclusion_frame=0 conclusion_upload=- conclusion_batch_sha256=- aspect=1.60000002 camera=- uploads=0 upload_identity=- upload_frame=0 upload_vertex_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
[STEP] window op 1 trigger_action action=mmdm_action_import_vmd ok=1 status=ok action=mmdm_action_import_vmd command=open_motion account_delta=1 account_lines=2 record_delta=0 record_lines=0 upload=frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 viewport=frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=1 frame=0 start=0 end=30 load_end=30 ... dirty=0 upload_error=- message=opening motion '...\single-body-drop.vmd': model 0 (#1, '...\single-body-drop.pmx') frame 0..30 (31 frames; the end frame is the LIVE range; the other 0 model instance(s) keep their own motion)
[VIEWPORT] window op 1 viewport=996x543 viewport_at=256,17 session_frame=0 scene_frame=0 scene_upload=frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 conclusion_frame=0 conclusion_upload=frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 conclusion_batch_sha256=1fc449c597f135a8fa7d93a3ce7fa9e0cad810b19ac3f57a787b45bedd55750e aspect=1.83425415 camera=e5337ea0d311fbe38d961628898bf6e2a1815006674e741df6f2a3ccf56049b4 uploads=0 upload_identity=- upload_frame=0 upload_vertex_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
[FAIL] (0) the probe printed no content digest for op(s) 0: ... cannot say anything without it
[FAIL] (0) op(s) 0: the batch cell is not an identity: op 0 upload='-' -- ...
[FAIL] (1) after the import there is **no** batch of bytes to draw (upload='frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72', conclusion_batch_sha256=-): the viewport is empty
[FAIL] (3) after going back to frame 0 the batch of bytes for that frame changed: conclusion_batch_sha256=1fc449c597f135a8fa7d93a3ce7fa9e0cad810b19ac3f57a787b45bedd55750e (frame 0) while the frame 0 batch at the start was - (frame 0) -- ...
[FAIL] a criterion did not hold => **no zip is produced** (a broken package is worse than no package)
```

（op 0 的字节摘要 `-` 是"没有那一批"，op 1 的摘要 `1fc449…` 正是 op 0 该交出去的那一批：一条命令晚。）

第二份（往已有一份的场景里再加一份）用同一个 exe 读出来是同一处拒绝：

```
[STEP] window op 2 trigger_action action=mmdm_action_import_pmx ok=1 ... upload=- viewport=- ... instances=2 ... upload_error=[FAIL] viewport: the evaluated result does not line up with the scene instance (1 vs 2): refuse to upload misaligned geometry
[VIEWPORT] window op 2 ... scene_upload=- conclusion_frame=0 conclusion_upload=- conclusion_batch_sha256=- aspect=1.60000002 camera=- uploads=0 ... dirty=1 ledger=unavailable(offscreen)
```

快档（把修复拿掉重编，跑本模块；1 条红、7 条绿）：

```
[FAIL] test_281_the_import_appends_a_model.TheImportRowAppendsTest.test_the_first_import_hands_the_window_a_batch_within_that_step: [VIEWPORT] window op 1 viewport=996x543 viewport_at=256,17 session_frame=0 scene_frame=0 scene_upload=- conclusion_frame=0 conclusion_upload=- conclusion_batch_sha256=- aspect=1.60000002 camera=- uploads=0 upload_identity=- upload_frame=0 upload_vertex_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
AssertionError: Lists differ: [...]
"the step reports no batch identity (upload='-'): the import left the session a model and nothing to draw"
"the window reports no content digest for this batch (conclusion_batch_sha256='-'): there is no batch of bytes to draw"
"the viewport widget holds no batch (scene_upload='-'): the window did not hand this frame over, so there is nothing it could upload"
```

### 后绿

打包窗口路径（同一条脚本，rc=0；判据 0 条 [FAIL]，zip 产出）：

```
[STEP] window op 0 trigger_action action=mmdm_action_import_pmx ok=1 status=ok action=mmdm_action_import_pmx command=import_model account_delta=1 account_lines=1 record_delta=0 record_lines=0 upload=frame:0/start:0/preview:start-frame/pose:1/edit:2/instances:1/vertices:24/indices:72 viewport=frame:0/start:0/preview:start-frame/pose:1/edit:2/instances:1/vertices:24/indices:72 upload_vertices=24 upload_indices=72 upload_frame=0 state=has_session=1 has_model=1 has_motion=0 frame=0 start=0 end=0 load_end=0 undo_depth=1 undo_cursor=1 selected_bone=-1 selected_name='' bones=3 account_lines=1 model='単体落下' model_index=0 model_identity=#1 instances=1 from_project=0 project='' profile=stable profile_origin=builtin-default physics=on substeps=2 preview=export candidate_poses=0 candidate_morphs=0 dirty=1 upload_error=- message=adding model '...\single-body-drop.pmx': it is model 0 ('...\single-body-drop.pmx'), 3 bones; ...
[VIEWPORT] window op 0 viewport=996x543 viewport_at=256,17 session_frame=0 scene_frame=0 scene_upload=frame:0/start:0/preview:start-frame/pose:1/edit:2/instances:1/vertices:24/indices:72 conclusion_frame=0 conclusion_upload=frame:0/start:0/preview:start-frame/pose:1/edit:2/instances:1/vertices:24/indices:72 conclusion_batch_sha256=1fc449c597f135a8fa7d93a3ce7fa9e0cad810b19ac3f57a787b45bedd55750e aspect=1.83425415 camera=94dee997a67f94227d9c43d19c9000bebd34ff6abe36bbecbb44c6961dd7fc32 uploads=0 upload_identity=- upload_frame=0 upload_vertex_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
[STEP] window op 1 trigger_action action=mmdm_action_import_vmd ok=1 status=ok action=mmdm_action_import_vmd command=open_motion account_delta=1 account_lines=2 record_delta=0 record_lines=0 upload=frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 ... dirty=0 upload_error=- message=opening motion '...\single-body-drop.vmd': model 0 (#1, '...\single-body-drop.pmx') frame 0..30 ...
[VIEWPORT] window op 1 viewport=996x543 viewport_at=256,17 session_frame=0 scene_frame=0 scene_upload=frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 conclusion_frame=0 conclusion_upload=frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 conclusion_batch_sha256=1fc449c597f135a8fa7d93a3ce7fa9e0cad810b19ac3f57a787b45bedd55750e aspect=1.83425415 camera=e5337ea0d311fbe38d961628898bf6e2a1815006674e741df6f2a3ccf56049b4 uploads=0 upload_identity=- upload_frame=0 upload_vertex_bytes=0 dirty=1 ledger=unavailable(offscreen) flushed=0
[OK] (0) every op reports the content digest of the batch it would upload: op 0=1fc449c5…, op 1=1fc449c5…, op 2=e56bfccf…, op 3=e56bfccf…, op 4=1fc449c5…, op 5=e56bfccf…, op 6=e56bfccf…, op 7=e3b0c442…
[OK] (0) on every op the batch a content digest belongs to is the batch the [STEP] row talks about (conclusion_frame == upload_frame)
[OK] (0) the batch cell of every op these checks read is an identity (...)
[OK] (1) import the PMX (...): ok=1 command=import_model account_delta=1
[OK] (1) after the import there is a batch to draw: identity frame:0/start:0/preview:start-frame/pose:1/edit:4/instances:1/vertices:24/indices:72 (24 vertices / 72 indices), and the probe computed the content digest of that batch itself: 1fc449c597f135a8fa7d93a3ce7fa9e0cad810b19ac3f57a787b45bedd55750e
[OK] (2) the bytes to upload changed after the scrub: 1fc449c5… (frame 0) -> e56bfccf… (frame 15)
[OK] (3) back at frame 0 the same frame is the same bytes: conclusion_batch_sha256 1fc449c5… == 1fc449c5… (frame 0)
[OK] (3) after save -> load the same frame is the same bytes: e56bfccf… == e56bfccf… (frame 15)
[OK] (5) exactly one accounting line per op: account_lines=8 + record_lines=0 (8 ops)
[OK] the zip is built: build/tmp/dist/MikuMikuDream-0.1.0-win64-portable.zip
```

第二份（同一个 exe）：

```
[STEP] window op 2 trigger_action action=mmdm_action_import_pmx ok=1 ... upload=frame:0/start:0/preview:start-frame/pose:3/edit:5/instances:2/vertices:48/indices:144 viewport=frame:0/.../instances:2/vertices:48/indices:144 ... instances=2 ... upload_error=-
[VIEWPORT] window op 2 ... scene_upload=frame:0/start:0/preview:start-frame/pose:3/edit:5/instances:2/vertices:48/indices:144 conclusion_frame=0 conclusion_upload=frame:0/.../instances:2/vertices:48/indices:144 conclusion_batch_sha256=330d067375f341f822792730bf8d86c026682a7eaf64664bed751f8102de052b aspect=1.83425415 camera=e5337ea0... uploads=0 ... dirty=1 ledger=unavailable(offscreen)
```

快档（修复在位）：

```
mise run test --no-build --pattern 'test_281*' -j 4
[RESULT] passed 8, failed 0, errored 0, skipped 0, unknown 0
```

邻域（同一构建，-j 8）：`test_248*|test_258*|test_268*|test_273*|test_277*|test_62_*|test_59_*|test_60_*` → 88 绿 1 红（红的是下面"判不了什么"里的那条真显示用例）；`test_106_*|test_107_*|test_117_*|test_193_*|test_246_*|test_175_*` → 55 全绿。

### 判不了什么

- `uploads>=1`（真 RHI 台账）在两条判据路上都读不到：打包窗口路径在净化环境里没有点名平台，产品自己落到 offscreen，台账那一格自报 `unavailable(offscreen)`，快档那三跑也是 offscreen。所以 before/after 两次的 `uploads` 都是 0 —— 原来报告里那句 uploads=0 本身不是缺陷（它读的是"没有真的吃到 RHI"），缺陷是控件手里根本没有那一批（`scene_upload=-` 与 `conclusion_batch_sha256=-`）。真台账只有真显示那几条读。
- `test_62_viewport_timeline_binding.RealWindowUploadTest.test_the_uploads_follow_the_scrub_and_clear_on_new_project` 在这台机器上红：把修复拿掉重编再跑，同样红（`'frame:0/start:0/preview:current-state/pose:0/edit:1/instances:0/vertices:0/indices:0' != '-'`），不是这一处改出来的；它判的是"新工程之后控件手里应当是空的"，真显示那一跑今天拿到的是空帧那一批。没有动它，留给它自己那一票。
- 像素：打包路径是 offscreen，"能画"读的是控件手里那一批的字节与摘要，不是颜色；第一帧真的画出像素这一条本模块一个字都不判。
- 没有跑全量档；打包判据那一步是 `pack_portable` 自己跑的（rc=0、0 条 [FAIL]、zip 产出），可以当作全量档里同名那一条的等价读数。
