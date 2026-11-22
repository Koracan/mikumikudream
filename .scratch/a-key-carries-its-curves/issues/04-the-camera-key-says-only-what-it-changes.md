# 04: 相机键只说这次改的那几个数

**What to build:** `camera_set_key` 只有 `frame` 必填，其余省略即保持这一帧已有的读数（键在就是键的，键不在就是镜头轨在这一帧的采样）。曲线随键写；替换时没列出的曲线保持文件里的那条；`perspective` 不再默认为透视。相机键的写仍然只有一处实现，`keypose` 的相机行与它共用。

**Blocked by:** 02, 03

**Status:** ready-for-agent

- [ ] 一条带非线性 `rotation` 曲线与正交投影的相机键，只给 `distance`：读回曲线仍是文件那条、投影仍是正交
- [ ] 帧上没有相机键时只给 `fov`：读回 `look_at`、`rotation`、`distance` 等于镜头轨在这一帧的采样
- [ ] `interpolation` 给一条通道：其余五条保持
- [ ] 同帧两条记录仍被拒
- [ ] 导出的相机 VMD 里六条曲线与读数一致
- [ ] `keypose` 写相机行的结果与 `camera_set_key` 给全六个数时的结果相同
