# 16: 视图中余下的三格

**What to build:** `View` 今天只装了三格（游标、编辑器相机、视角附着）。余下三格仍住在别处：选择（`GizmoSession::selection_` 134 处；`GizmoSelection::model` 是位置而 `View::Selection::model_identity` 是号，需要一处按号查位置的转换）、手势覆盖（`GestureOverride` 与 `GestureValue` 两型并存 264 处，求值器读前者）、预览起点（与 `world_policy_` 同一处写）。搬进 `View` 并走 `take_the_view` 那处唯一落地点。

面板与显示开关不搬：面板属窗口，显示开关是机器层偏好。

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] `grep` 复核三项各只剩 `View` 自己那一格
- [ ] `GizmoSelection::model` 与 `View::Selection::model_identity` 只剩一处转换
- [ ] 手势覆盖只剩一种形状
- [ ] 画面与帧缓存的键随视图身份走，且来回擦帧仍热命中（给命中与失效计数）
- [ ] `mise run build` 绿、`mise run test --tier fast` 绿；被动判据逐条列出
