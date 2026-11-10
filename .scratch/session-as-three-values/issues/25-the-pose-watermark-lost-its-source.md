# 25: 那一格姿态水印没有来源了

**What to build:** 修掉这条回归：窗口的 `[PHYSICS] … pose=` 那一格现在是 `-`（`AppState::pose_sha256` 为空），于是 `test_65` 的 `test_the_preroll_really_reaches_the_window` 与 `test_66` 的 `test_orbit_turns_the_camera_and_keeps_the_object_still` 红。

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] 先确认二分结论：`a9dbb695`（"an edit does not move the cursor, and no door re-evaluates the frame it stands on"）删掉了 `AppSession::reevaluate_at_the_live_frame()`；它原来经 `go_to(...)` 让那一帧被求值并 `note_the_frame_as_reached(...)` 记进 `derived_.records`
- [ ] 今天 `TimelineSession::frame_state()` 只查缓存与 `derived_.records`，**不推导**；缓存空、记录空 → `present=false` → 水印空
- [ ] 修法只准一条方向：**不要**把"写完之后重新求值"加回来（那是这一轮拆掉的形状）；让**读者**拿到来源。两条候选：①`frame_state()` 在查不到时按三份值推导一次并记下（懒算，对外不可见）；②读状态那一处改为问 `pose_watermark()`。选哪条按实测（耗时、是否破坏派生存储的身份键）
- [ ] 两条判据（`test_65` 那条、`test_66` 那条）改回绿，并贴原文；`test_66` 若另有原因，单列
- [ ] 跑一次**整档** `--tier full`（1628 例）绿；三样绿；`--api-json` 两跑逐字节不变
- [ ] 不许为了让判据绿去改判据；不许加"临时求值"的开关或 accessor

## Comments

二分结论（215 个提交、每站清 `build` 重建、只要有 `failed=0` 即判绿）：`a9dbb695` 是第一个坏提交。11/06 的全绿点（`1b22e0c3`）上这两条是绿的，本轮主干上红；`4cf88d58`（票 18 之前）也红，所以与本轮 01–24 的改动无关——它在上一段 slug 的落地里。

NaN

