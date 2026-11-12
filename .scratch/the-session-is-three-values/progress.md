# 进度：73 条算子搬了多少

测量方式（可复算，别再手数）：对产品侧 `mmdm.exe --api-json` 的每个名字，看它在 `src/operators_next` 里是否有同名串（注册处的字面量或常量定义都算；还没提交的文件用 `git grep --cached`）：

```bash
./build/mmdm.exe --api-json | python -c "import json,sys;print('\n'.join(o['name'] for o in json.load(sys.stdin)['operators']))" | tr -d '\r' | while read -r n; do git grep --cached -q "\"$n\"" -- src/operators_next && echo "yes $n" || echo "no  $n"; done | sort | uniq -c -w3
```

| | 数 |
| --- | --- |
| 产品侧（今天） | 73 |
| 已在新层注册 | **45** |
| 还剩 | **28** |

## 已搬（45）

add_model appearance cancel_export content_digest controller_value delete_key delete_model derived_store derived_store_budget digest dump_bones evidence export_baked_vmd export_camera export_progress generate_fixtures handles ik_graph keypose model_usage move_model motion_delete_camera_key motion_delete_key motion_restore_morph_record motion_restore_record motion_set_camera_key motion_set_key motion_set_morph_key new_project open_project open_session phases properties push_checkpoint redo row_model save_project set_controller_value set_key_curve set_profile set_render_device state switch_physics timeline undo

## 还剩（28），按票分

| 票 | 算子 |
| --- | --- |
| 06a 值级视图写 | attach_view discard_candidate_pose move_view play_pause select_bone select_key select_model select_row set_preview switch_panel |
| 06b 要机器 | pick render_display set_frame step_frame |
| 07c 要机器 | build_controllers build_ik_graph camera_set_key collapse_controllers edit_camera edit_morph edit_pose ik_takeover render_frame |
| 09a1 世界 | reset_physics world_diagnostics |
| 07a 的另一半 | open_motion open_camera（要 add_model 之后才跑得起来） |
| 10 前端搬家时删 | status（删掉后产品 72 条） |
