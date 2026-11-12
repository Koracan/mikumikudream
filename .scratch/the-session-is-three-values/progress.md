# 进度：73 条算子搬了多少

测量方式（可复算）：`mmdm.exe --api-json` 里的名字集，减去新层里 `"<name>", OperatorVisibility` 的注册集
（`push_checkpoint` 以常量 `kCheckpointOperatorName` 注册，grep 要认那个常量）。

| | 数 |
| --- | --- |
| 产品侧（今天） | 73 |
| 已在新层注册 | **26** |
| 还剩 | **47** |

## 已搬（26）

appearance cancel_export content_digest controller_value derived_store derived_store_budget digest dump_bones evidence export_baked_vmd export_camera export_progress generate_fixtures handles ik_graph model_usage phases properties push_checkpoint redo row_model save_project set_render_device state timeline undo

## 还剩（50），按票分

| 票 | 算子 |
| --- | --- |
| 06 视图写 | attach_view discard_candidate_pose move_view pick play_pause render_display select_bone select_key select_model select_row set_frame set_preview step_frame switch_panel |
| 07 编辑写 | add_model build_controllers build_ik_graph camera_set_key collapse_controllers delete_key delete_model edit_camera edit_morph edit_pose ik_takeover keypose motion_delete_camera_key motion_delete_key motion_restore_morph_record motion_restore_record motion_set_camera_key motion_set_key motion_set_morph_key move_model new_project open_camera open_motion open_project open_session render_frame set_controller_value set_key_curve set_profile switch_physics |
| 09a 机器 | reset_physics world_diagnostics |
| 10 前端搬家时删 | status（删掉后产品 72 条） |

注意：`status` 不是"要搬"，是"要没"。它那一句 status 与 message 由那一步的答案自己带。
