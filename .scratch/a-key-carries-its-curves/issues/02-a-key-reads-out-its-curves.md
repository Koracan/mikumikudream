# 02: 一条键读得出它的曲线

**What to build:** 四个读：`motion_key`、`motion_keys`、`camera_key`、`camera_keys`。一条骨键给出帧、平移、旋转、逐通道曲线，以及这条键是否还带着文件自己的插值块；一条相机键给出帧、注视点、旋转、距离、视场、投影与六条曲线。一条键的读数只在那一帧正好一条记录时给值字段，`records` 说出站在那里有几条；范围读一条记录一条、按规范序，省略范围即整条轨。字段名与将来写进去的参数名一致，读到的东西要能原样写回去。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 夹具 VMD 里骨键 `rotation` 一条 `(30,10,200,90)`，导入后读回同样四个数
- [ ] 相机键的六条曲线与投影开关读得出来
- [ ] `motion_keys` / `camera_keys` 不给范围时给出整条轨，按帧升序，每条带那一帧的记录数
- [ ] 帧上没有键时 `found` 为假、没有值字段；同一帧两条记录时 `records` 为 2、没有值字段
- [ ] 曲线被写过的键 `interpolation_from_file` 为假，只改过值的键仍为真
- [ ] `--api-json` 里这四个名字带着这份 data 声明
