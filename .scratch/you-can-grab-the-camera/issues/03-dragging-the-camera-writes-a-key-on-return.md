# 03: 拖相机，回车才落键

**What to build:** `g` 与 `r` 以场景相机为目标：拖动只持候选，图形跟着候选走（附着时画面也跟着走），回车把候选写成当前帧的一条镜头键，Esc 丢掉；没有候选时回车把这一帧的插值结果原样写成键。一条回车一条撤销，存盘再打开之后同一帧采样回来逐位相同。

**Blocked by:** 02

**Status:** resolved

- [x] 拖相机时视锥跟着候选走，松手不写任何东西、撤销栈不动
- [x] 回车写一条镜头键：同帧已有键则整条替换，一条撤销能把它撤掉
- [x] 没有候选时回车把这一帧的取景原样写成键，画面一个字节不动
- [x] Esc 丢掉候选，画面回到键给出的取景
- [x] 存盘再打开，同一帧采样回来的相机逐位相同

## Comments

Implemented and merged: commit 8d20a1dc (merge 6ae90bc6). g/r drag the camera through a GestureOverrideCamera candidate that wins in scene_camera_only, Return writes one whole camera key through camera_set_key/motion_set_camera_key; criteria test_389, test_390.
