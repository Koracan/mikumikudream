# 07: 写编辑数据在新树上重写

**What to build:** 写编辑数据的那一族在新树上重写；写门只交新值与增量，不再就地落；落地在口上发生。写完删掉旧树上那一段。

**Blocked by:** 06

**Status:** ready-for-agent

- [ ] 写编辑数据的算子不收会话（读数）
- [ ] 写门只交值不落地（读数：写门里没有落地点调用）
- [ ] 旧树上写编辑数据那一段已删（贴文件与行数）
- [ ] 临时目标仍编得过；没有为迁移留下任何兼容口

## Comments

这一族是“编辑是写、结果是值”的落点。它会拽出折叠复演那一小块编排——那一段按新会话重写，算法本身不动。

## 技负责重切（2026-11-13，按"要不要机器"）

| 票 | 算子 | 要什么 |
| --- | --- | --- |
| **07a** 装载与保存 | new_project、open_project、open_session、open_motion、open_camera | io 库 + 编辑数据的写门。**这一票最该早做**：影子树今天没有装载器，器械只能手写空会话，`evidence` 必然拒绝；装上之后器械就能跑真工程，票 10 的风险提前暴露 |
| **07b** 值级编辑 | add_model、delete_model、move_model、delete_key、keypose、motion_delete_camera_key、motion_delete_key、motion_restore_morph_record、motion_restore_record、motion_set_camera_key、motion_set_key、motion_set_morph_key、set_key_curve、set_controller_value、set_profile、switch_physics | 编辑数据的写门（纯） |
| **07c** 要机器 | build_controllers、build_ik_graph、collapse_controllers、ik_takeover、edit_camera、edit_morph、edit_pose、camera_set_key、render_frame | 时间线机器与手柄机器（09a/09b 之后） |

顺序：07a → 08（史）→ 09a（机器）→ 06a/06b/07b/07c。
