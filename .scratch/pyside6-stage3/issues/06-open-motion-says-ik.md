# 06: open_motion 说出它装的 IK 键

**What to build:** `open_motion` 早就在装 IK 键，摘要却只说骨骼与表情，答复的 data 也没有计数。把摘要改成三种键，并在 data 里加 `ik_keys`，与 `bone_keys` / `morph_keys` 并列。行为不动，只把已经发生的事说出来。

**Blocked by:** 05

**Status:** done

- [x] 一份只有一条 IK 记录（帧 100）的 VMD，`open_motion` 的答复里 `ik_keys` 是 1
- [x] 同一份文件里骨骼键与表情键的计数不变
- [x] 摘要与文档都写明 IK 键会落地
- [x] `--api-json` 的 data 声明含 `ik_keys`

## 落地

- 提交：本条提交（分支 `stage3/06-ik`，父提交 `e6b7e229`）。
- 读数那一侧：`Motion`（`src/core/model_asset.h`，文件读出来那一份）与 `MotionValue`（`src/core/edit_values.h/.cpp`）各加一条 `ik_keyframe_count()`，与 `bone_keyframe_count()` / `morph_keyframe_count()` 同形——数的都是轨自己已知的键数，与 max_frame 一样只按轨走、不走键。`motion_this_call_names` 读的是 `read.motion` 那一份，所以两处都要有：一边是调用点要用的，一边是同一族四轨的第三个计数，缺它 MotionValue 就只剩两个种类。
- 答复：`write_loaded_motion_data` 在 `bone_keys` / `morph_keys` 之后写 `ik_keys`，值来自 `read.motion.ik_keyframe_count()`；`declares_data` 用同一个 writer 走一遍（`ik_keys=0`），所以声明与真答复不会各自长一份。
- 摘要与参数：`open_motion` 的第一句改成 "bone, morph and IK keys"，data 那句改成 "bone_keys, morph_keys and ik_keys for the keys this import brought"，参数的 help 同样点三种键。`--api-json` 与包内 `docs/PYTHON-API.md` 都由这两处渲染，所以文档里那一行 `data:` 也带着 `ik_keys:int`。
- `MMDM_API_VERSION`：不动，仍是 05 加到的 26。
- 判据：新增 `tests/test_119_the_motion_answer_counts_its_ik_keys.py`（6 例，一条无窗口脚本 + CLI 的 `--api-json`）。脚本自己手拼一份最小 VMD：30 字节签名、20 字节模型名、1 个第 0 帧的骨键、0 个表情键、0 个镜头键、0 个光照键、0 个自阴影键、1 条第 100 帧的 IK 记录（一条 enable，名字是夹具模型真有的 "棒"），然后 `new_project` → `add_model` → `select_row` → `set_frame(0)` → `open_motion`。追加的模块只加一条判据、不新增算子，所以 `test_100_the_visibility_sweep_turns_sixteen_names.py` 的 visible 全集不动。
- 决定（判据这一侧）：IK 键"落地"不另读工程文件——答复自己的 `max_key_frame` 就是落地文档的读数，文件里唯一的第 100 帧键就是那条 IK 记录，所以它若是 100 就说明 IK 键真的进了动作，而不只是被数了一下。摘要那一条只判三件事实：三种键的词都在、`ik_keys` 在摘要里、`ik_keys` 在 data 声明里；不钉整句散文。
- 没做的：包内那份 `docs/PYTHON-API.md` 要便携构建加打包才看得见，归收口票；全量档留给 lead。

读数：

- `mise run build` -> `[OK] build\mmdm.exe`（354 个目标，ccache 341 请求 198 命中）。
- `build/mmdm.exe --api-json` -> `schema = "mmdm.api/26"`；`open_motion` 的 `data.fields` 依次 `path, model, identity, bone_keys, morph_keys, ik_keys, shift_frames, skipped_camera_keys, warnings, start_frame, max_key_frame, instances`；摘要第一句是 "load a VMD's bone, morph and IK keys into the current model"，data 那句是 "bone_keys, morph_keys and ik_keys for the keys this import brought"；参数 help 是 "the VMD whose bone, morph and IK keys land on the model this scene is on"。
- 包内文档那半：把 `build/mmdm.exe --api-json` 交给 `tools/api_doc.py` 的 `api_doc_text` -> `### open_motion` 一节渲染出来，`writes: {document}`，`data: {path:string, model:int, identity:string, bone_keys:int, morph_keys:int, ik_keys:int, shift_frames:int, skipped_camera_keys:int, warnings:[{code:string, message:string}], start_frame:int, max_key_frame:int, instances:int}`。
- `mise run test --tier fast -j 7 --no-build --pattern 'test_119_*|test_83_*|test_82_*|test_98_*|test_49_*|test_51_*|test_18_*'` -> `passed 52, failed 0, errored 0, skipped 0, unknown 0 => green`；`test_119` 6 例，`test_18` 4、`test_49` 9、`test_51` 1、`test_82` 13、`test_83` 14、`test_98` 5。
- 判据自己打出来的数：答复 `bone_keys=1`、`morph_keys=0`、`ik_keys=1`、`max_key_frame=100`、`shift_frames=0`、`start_frame=0`、`instances=1`，一条 `vmd.bone_tracks_not_in_model` 警告（第 0 帧那个骨键的名字 "center" 不是夹具模型的骨，轨照旧留着）。表里 `open_motion` 的字段就是上面那 12 格。
- `mise run lint` -> 源码卫生与 QML 调用两段都过（`81 backend call(s) under src/gui/qml, all of them callable`）。
- 反证（都红）：答复 `ik_keys=0`、答复 `max_key_frame=0`（数了但没落地）、表里少 `ik_keys` 那一格、摘要里去掉 `IK` 与 `ik_keys`。
