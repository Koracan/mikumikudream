# 15: 场景相机的来源标签

**What to build:** 场景相机带着一个自由文本的来源标签（来自轨、来自编辑器相机、来自候选、带路径的几种）。其中只有"是不是候选"被当成判据。改成：来源是 enum，"候选"成为它自己的一格；带路径的两种把路径单独存一格，不拼进标签。标签文本在答案出口由名字函数写。

**Blocked by:** 01

**Status:** resolved

- [x] 来源在内部是 enum，"是不是候选"不再靠字符串比较
- [x] 答案里的来源字段仍然是同一批名字
- [x] 带路径的那两种来源仍然点得出那个路径
- [x] 来源加一格时没答的渲染处编译不过

## Comments

- b05912cf the source is a closed set in src/operators/scene_camera.h with a names table and a static_assert, the label is parsed once at the entry and written at the exit by scene_camera_source_label, and the two file sources keep their path in SceneCamera::source_path. The one judgement at key_writes.cpp compares the enum. The properties, handles and attach_view answer cells are byte-identical to the pre-change binary for the project load, the camera-track load, editor-camera, candidate and vmd-key-defaults. Adding a source without answering its rendering fails the static assert.

- 3d8aa06c finished the job the ticket asks for at rest: the label is no longer text anywhere in the edit data. The closed set moved to src/core/edit_values.h, next to the fact it describes, and CameraTrackValue and CameraTrackWrite carry a SceneCameraOrigin (source plus path). The producers set the pair, scene_camera_at takes it, and scene_camera_source_label is the only place label text is composed. scene_camera_source_from had no reader left and is gone. Six names plus both judgement values probed byte identical against the pre-change binary, and the project file own sha256 did not move.
