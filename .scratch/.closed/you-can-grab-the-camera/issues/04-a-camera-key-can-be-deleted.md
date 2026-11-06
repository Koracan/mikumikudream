# 04: 删一条镜头键

**What to build:** 时间视图里点相机那一行的菱形跳帧并选中那条键，Delete 删掉它，一条键一条撤销；那句"镜头键没有写者"的拒绝退休。

**Blocked by:** 03

**Status:** resolved

- [x] 点菱形之后删除只删那一条键，前后帧不受影响
- [x] 一条键一条撤销，撤销之后那条键回来且数值逐位相同
- [x] 相机键不再被拒绝，那句措辞也不在了

## Comments

Implemented and merged: commit 2ef9bb1f, cc599850 (merge 2dcbad59). motion_delete_camera_key + one CameraKeyDelta (with the track index, so undo restores the byte-identical order) + one note_the_camera_track_edit for all four paths; criterion test_391.
