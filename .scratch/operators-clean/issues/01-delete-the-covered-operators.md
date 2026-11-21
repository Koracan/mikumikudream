# 01: 删掉被完全覆盖的算子

**What to build:** 表的 visible 部分里，九个"同一件事的第二个名字"消失：`content_digest`、`motion_set_camera_key`、`camera_gizmo`、`viewport_picture_shot`、`time_display`、`play`、`view_mouse`、`gizmo_mouse`、`viewport_key`。用户改用留下的那一条：`digest`、`camera_set_key`、`handles`、`screenshot`、`time_view`、`step_frame`、`viewport_pointer`、`window_key`。表版本号加一，包内 PYTHON-API 由表重新渲染。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `--api-json` 里不再有这九个名字；调其中一个得到"没有这个名字"（退出码 3），而不是旧的答复
- [ ] `digest`、`camera_set_key`、`handles`、`screenshot`、`time_view`、`step_frame`、`viewport_pointer`、`window_key` 的答复与参数一字未变
- [ ] 镜头键写入仍只有一份实现：`camera_set_key` 的答复形状（frame / look_at / angle / distance / fov / perspective / action / max_key_frame / no_op）与今天一致
- [ ] 仓库内引用这九个名字的地方全部改掉（含逐命令基线脚本与时间轴那个探针脚本，后者今天在调 `play` 与不带参的 `play_pause`）
- [ ] 算子表版本号已加一；包内 PYTHON-API 重新渲染，没有手改的散文
