# 可写面的迁移清单

只用来勾进度：一行一条算子，带可写面、批次与调用点指针。账本与裁定在 `writes.md` 里。勾选由落地者填。

进度：05 0/1 · 07 0/91 · 08 0/4 · 09 0/13 · 10 0/1

## 批 05（0 / 1）

状态：已 resolved（世界成为资源）

**G13 世界成为资源（空集，05）**

- [ ] reset_physics · `{}` · src/session/session_decls.cpp:595 / src/session/session_rows.cpp:667

## 批 07（0 / 91）

状态：进行中（票 07 正在把这 91 行换成 writes）

**G1 编辑数据与视图的读数（空集，07）**

- [ ] appearance · `{}` · src/session/session_decls.cpp:74 / src/session/session_rows.cpp:92
- [ ] camera_gizmo † · `{}` · src/gui/interface_reading_operators.cpp:825
- [ ] content_digest · `{}` · src/session/content_digest_operator.cpp:173
- [ ] controller_value · `{}` · src/session/session_decls.cpp:134 / src/session/session_rows.cpp:157
- [ ] digest · `{}` · src/session/session_decls.cpp:95 / src/session/session_rows.cpp:129
- [ ] display_switches † · `{}` · src/gui/interface_reading_operators.cpp:891
- [ ] evidence · `{}` · src/session/session_decls.cpp:61 / src/session/session_rows.cpp:85
- [ ] handles · `{}` · src/session/reading_operators.cpp:152
- [ ] ik_graph · `{}` · src/session/session_decls.cpp:123 / src/session/session_rows.cpp:143
- [ ] model_usage · `{}` · src/session/session_decls.cpp:84 / src/session/session_rows.cpp:107
- [ ] panel_switches † · `{}` · src/gui/interface_reading_operators.cpp:896
- [ ] pixel_of † · `{}` · src/gui/interface_reading_operators.cpp:819
- [ ] playback † · `{}` · src/gui/interface_reading_operators.cpp:900
- [ ] properties · `{}` · src/session/reading_operators.cpp:161
- [ ] row_model · `{}` · src/session/row_model_operator.cpp:59
- [ ] state · `{}` · src/session/session_decls.cpp:44 / src/session/session_rows.cpp:69
- [ ] timeline · `{}` · src/session/reading_operators.cpp:138
**G3 窗口自己的格子与问答（空集，07）**

- [ ] ask_choice † · `{}` · src/gui/interface_layer_operators.cpp:398
- [ ] ask_path † · `{}` · src/gui/interface_layer_operators.cpp:382
- [ ] close_window † · `{}` · src/gui/interface_action_operators.cpp:275
- [ ] console † · `{}` · src/gui/interface_action_operators.cpp:262
- [ ] divider † · `{}` · src/gui/interface_input_operators.cpp:1054
- [ ] help_about † · `{}` · src/gui/interface_action_operators.cpp:251
- [ ] help_usage † · `{}` · src/gui/interface_action_operators.cpp:240
- [ ] set_language † · `{}` · src/gui/interface_layer_operators.cpp:423
- [ ] set_render_device · `{}` · src/session/session_decls.cpp:582 / src/session/session_rows.cpp:661
- [ ] structure_display † · `{}` · src/gui/interface_input_operators.cpp:906
- [ ] switch_panel · `{}` · src/session/session_decls.cpp:677 / src/session/session_rows.cpp:814
- [ ] time_display † · `{}` · src/gui/interface_input_operators.cpp:1030
- [ ] window † · `{}` · src/gui/interface_layer_operators.cpp:375
- [ ] window_focus † · `{}` · src/gui/interface_input_operators.cpp:964
**G8 出口：读输入、写外部字节（空集，07）**

- [ ] dump_bones · `{}` · src/session/session_decls.cpp:314 / src/session/session_rows.cpp:265
- [ ] export_baked_vmd · `{}` · src/session/session_decls.cpp:293 / src/session/session_rows.cpp:233
- [ ] export_camera · `{}` · src/session/session_decls.cpp:304 / src/session/session_rows.cpp:248
- [ ] generate_fixtures · `{}` · src/fixtures/fixtures_operator.cpp:20
- [ ] save_project · `{}` · src/session/session_decls.cpp:285 / src/session/session_rows.cpp:227
**G4 视图的写（{view}，07）**

- [ ] attach_view · `{view}` · src/session/session_decls.cpp:657 / src/session/session_rows.cpp:786
- [ ] discard_candidate_pose · `{view}` · src/session/session_decls.cpp:806 / src/session/session_rows.cpp:696
- [ ] move_view · `{view}` · src/session/session_decls.cpp:623 / src/session/session_rows.cpp:755
- [ ] pick · `{view}` · src/session/session_decls.cpp:354 / src/session/session_rows.cpp:326
- [ ] render_display · `{view}` · src/session/session_decls.cpp:695 / src/session/session_rows.cpp:904
- [ ] select_bone · `{view}` · src/session/session_decls.cpp:342 / src/session/session_rows.cpp:302
- [ ] select_key · `{view}` · src/session/session_decls.cpp:751 / src/session/session_rows.cpp:976
- [ ] select_model · `{view}` · src/session/session_decls.cpp:372 / src/session/session_rows.cpp:337
- [ ] select_row · `{view}` · src/session/session_decls.cpp:729 / src/session/session_rows.cpp:940
- [ ] set_frame · `{view}` · src/session/session_decls.cpp:334 / src/session/session_rows.cpp:280
- [ ] set_preview · `{view}` · src/session/session_decls.cpp:568 / src/session/session_rows.cpp:653
- [ ] step_frame · `{view}` · src/session/session_decls.cpp:782 / src/session/session_rows.cpp:1004
**G11 输入算子：一次点击或一次按键（07）**

- [ ] gizmo_mouse † · `{document, view}` · src/gui/interface_input_operators.cpp:803
- [ ] properties_field † · `{document, view}` · src/gui/interface_input_operators.cpp:923
- [ ] structure_key † · `{}` · src/gui/interface_input_operators.cpp:893
- [ ] structure_menu † · `{}` · src/gui/interface_input_operators.cpp:870
- [ ] structure_row † · `{view}` · src/gui/interface_input_operators.cpp:848
- [ ] time_cell † · `{view}` · src/gui/interface_input_operators.cpp:981
- [ ] time_frame † · `{view}` · src/gui/interface_input_operators.cpp:1016
- [ ] time_key † · `{}` · src/gui/interface_input_operators.cpp:1001
- [ ] trigger_action † · `{}` · src/gui/interface_input_operators.cpp:834
- [ ] view_mouse † · `{view}` · src/gui/interface_input_operators.cpp:779
- [ ] viewport_key † · `{document, view}` · src/gui/interface_input_operators.cpp:822
- [ ] window_key † · `{}` · src/gui/interface_input_operators.cpp:948
**G5 写编辑数据：动作叶、形态叶、镜头轨、控制器轨、顺序与身份（{document}，07）**

- [ ] add_model · `{document}` · src/session/session_decls.cpp:217 / src/session/session_rows.cpp:174
- [ ] build_controllers · `{document}` · src/session/session_decls.cpp:182 / src/session/session_rows.cpp:860
- [ ] build_ik_graph · `{document}` · src/session/session_decls.cpp:164 / src/session/session_rows.cpp:836
- [ ] camera_set_key · `{document}` · src/session/session_decls.cpp:431 / src/session/session_rows.cpp:489
- [ ] collapse_controllers · `{document}` · src/session/session_decls.cpp:202 / src/session/session_rows.cpp:876
- [ ] delete_key · `{document}` · src/session/session_decls.cpp:770 / src/session/session_rows.cpp:987
- [ ] delete_model · `{document}` · src/session/session_decls.cpp:381 / src/session/session_rows.cpp:955
- [ ] edit_camera · `{document, view}` · src/session/session_decls.cpp:453 / src/session/session_rows.cpp:400
- [ ] edit_morph · `{document, view}` · src/session/session_decls.cpp:412 / src/session/session_rows.cpp:378
- [ ] edit_pose · `{document, view}` · src/session/session_decls.cpp:397 / src/session/session_rows.cpp:350
- [ ] ik_takeover · `{document}` · src/eval/ik_takeover_operator.cpp:237
- [ ] keypose · `{document}` · src/session/session_decls.cpp:478 / src/session/session_rows.cpp:421
- [ ] motion_delete_camera_key · `{document}` · src/eval/camera_key_edit.cpp:148
- [ ] motion_delete_key · `{document}` · src/eval/motion_edit_operator.cpp:274
- [ ] motion_restore_morph_record · `{document}` · src/eval/motion_edit_operator.cpp:440
- [ ] motion_restore_record · `{document}` · src/eval/motion_edit_operator.cpp:458
- [ ] motion_set_camera_key · `{document}` · src/eval/camera_edit.cpp:287
- [ ] motion_set_key · `{document}` · src/eval/motion_edit_operator.cpp:258
- [ ] motion_set_morph_key · `{document}` · src/eval/motion_edit_operator.cpp:421
- [ ] move_model · `{document}` · src/session/session_decls.cpp:223 / src/session/session_rows.cpp:186
- [ ] new_project · `{document}` · src/session/session_decls.cpp:156 / src/session/session_rows.cpp:169
- [ ] open_camera · `{document}` · src/session/session_decls.cpp:261 / src/session/session_rows.cpp:212
- [ ] open_motion · `{document}` · src/session/session_decls.cpp:247 / src/session/session_rows.cpp:198
- [ ] open_project · `{document}` · src/session/session_decls.cpp:277 / src/session/session_rows.cpp:221
- [ ] set_controller_value · `{document}` · src/session/session_decls.cpp:495 / src/session/session_rows.cpp:629
- [ ] set_key_curve · `{document}` · src/session/session_decls.cpp:522 / src/session/session_rows.cpp:554
- [ ] switch_physics · `{document}` · src/session/session_decls.cpp:606 / src/session/session_rows.cpp:680
**G6 撤销与重做（{document, view}，07）**

- [ ] redo · `{document, view}` · src/session/session_decls.cpp:560 / src/session/session_rows.cpp:648
- [ ] undo · `{document, view}` · src/session/session_decls.cpp:552 / src/session/session_rows.cpp:643
**G7 会话那一份值本身（{document}，07）**

- [ ] open_session · `{document}` · src/session/session_open_operator.cpp:127
- [ ] set_profile · `{document}` · src/session/session_open_operator.cpp:141

## 批 08（0 / 4）

状态：已 resolved（实时预览拍化）；本批剩下的行多是已删除的名字，勾选时按代码核一遍

**G10 一拍一次（08）**

- [ ] beat † · `{view}` · src/gui/interface_action_operators.cpp:311
- [ ] play † · `{view}` · src/gui/interface_action_operators.cpp:286
- [ ] play_pause † · `{view}` · src/gui/interface_action_operators.cpp:300
- [ ] refresh_widgets † · `{}` · src/gui/interface_reading_operators.cpp:860

## 批 09（0 / 13）

状态：进行中（票 09）

**G2 一次跑的诊断账（空集，09）**

- [ ] cancel_export · `{}` · src/session/session_decls.cpp:795 / src/session/session_rows.cpp:691
- [ ] capability_table † · `{}` · src/gui/interface_reading_operators.cpp:879
- [ ] export_progress · `{}` · src/session/reading_operators.cpp:144
- [ ] keymap † · `{}` · src/gui/interface_reading_operators.cpp:886
- [ ] phases · `{}` · src/session/phases_operator.cpp:14
- [ ] status · `{}` · src/session/reading_operators.cpp:167
- [ ] structure_view † · `{}` · src/gui/interface_reading_operators.cpp:872
- [ ] time_view † · `{}` · src/gui/interface_reading_operators.cpp:865
- [ ] viewport_ledger † · `{}` · src/gui/interface_reading_operators.cpp:831
- [ ] widgets † · `{}` · src/gui/interface_reading_operators.cpp:839
- [ ] world_diagnostics · `{}` · src/session/world_diagnostics_operator.cpp:26
**G9 可复现的图（空集，09）**

- [ ] render_frame · `{}` · src/render/render_frame_session_operator.cpp:35
- [ ] screenshot † · `{}` · src/gui/interface_layer_operators.cpp:378

## 批 10（0 / 1）

状态：未开工（等票 07 与 09）

**G12 删旧路（1 行）**

- [ ] flush † · `删除` · src/gui/interface_reading_operators.cpp:845
