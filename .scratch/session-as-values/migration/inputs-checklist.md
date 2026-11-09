# 输入的迁移清单

只用来勾进度：一行一处落点，指针指向那一行代码。为什么这么迁、否掉了什么在 `inputs.md` 里，这里不重复。勾选由落地者填；批状态只是指路，不是读数。

进度：02 0/101 · 03 0/101 · 04 0/43 · 05 0/29 · 07 0/48 · 08 0/32 · 09 0/25 · 10 0/18

## 批 02（0 / 101）

状态：进行中：B1/B2/装载语义/视图第一刀已落地；余手势机器（等票 18）与少量前端口

_批 02：会话层的两份输入与写门、撤销史、存盘点_

- [ ] src/session/timeline.h:920 scene_
- [ ] src/session/timeline.h:711 scene()
- [ ] src/session/timeline.h:748 scene_for_write_back()
- [ ] src/session/timeline_edit.cpp:400 TimelineSession::append_model
- [ ] src/session/timeline_edit.cpp:538 TimelineSession::remove_the_model
- [ ] src/session/timeline_edit.cpp:579 TimelineSession::restore_the_model
- [ ] src/session/timeline_edit.cpp:491 TimelineSession::move_the_model
- [ ] src/session/timeline_edit.cpp:453 TimelineSession::move_the_model_slot
- [ ] src/session/timeline_edit.cpp:426 TimelineSession::raise_the_identity_cursor
- [ ] src/session/timeline_edit.cpp:431 TimelineSession::allocate_model_identity
- [ ] src/session/timeline.h:925 identity_cursor_
- [ ] src/session/timeline.cpp:627 TimelineSession::load_the_model
- [ ] src/session/timeline.cpp:732 TimelineSession::load_motion_into
- [ ] src/session/timeline.cpp:824 TimelineSession::load_camera_track
- [ ] src/session/timeline.cpp:394 scene_.timeline.start/end/fps
- [ ] src/session/timeline_edit.cpp:755 TimelineSession::recompute_the_numbers
- [ ] src/session/timeline_edit.cpp:694 TimelineSession::recompute_the_range
- [ ] src/session/timeline.h:767 TimelineSession::refresh_after_edit
- [ ] src/session/timeline.h:928 ik_graphs_
- [ ] src/session/timeline_digest.cpp:456 TimelineSession::set_ik_graph_text
- [ ] src/session/timeline_digest.cpp:492 TimelineSession::clear_ik_graph
- [ ] src/session/timeline_digest.cpp:420 TimelineSession::slot_at
- [ ] src/session/timeline_digest.cpp:426 TimelineSession::slot_at
- [ ] src/session/timeline_digest.cpp:433 TimelineSession::ik_graph_of
- [ ] src/session/timeline_digest.cpp:442 TimelineSession::ik_graph_text
- [ ] src/session/timeline_digest.cpp:438 TimelineSession::ik_graph_source
- [ ] src/session/timeline_ik_graph.cpp:12 TimelineSession::build_ik_graph_from_model
- [ ] src/session/timeline_ik_graph.cpp:99 TimelineSession::derive_the_ik_graph_for
- [ ] src/session/timeline_controllers.cpp:38 TimelineSession::build_controllers_from_model
- [ ] src/session/timeline_collapse.cpp:174 TimelineSession::collapse_controllers_into_plain_fk
- [ ] src/session/timeline.h:548 TimelineSession::note_edit_data_may_have_changed
- [ ] src/session/timeline.h:556 TimelineSession::edit_version
- [ ] src/session/timeline.h:558 TimelineSession::edit_version_of
- [ ] src/session/timeline.h:562 TimelineSession::model_edit_versions
- [ ] src/session/timeline.h:929 undo_stack_
- [ ] src/session/timeline.h:750 TimelineSession::undo_stack()
- [ ] src/session/timeline.h:752 undo_depth
- [ ] src/session/timeline.h:754 undo_top_serialized
- [ ] src/session/undo.h:20 class EditStack : public EditJournal
- [ ] src/session/undo.cpp:170 EditStack::begin_gesture
- [ ] src/session/undo.cpp:187 EditStack::end_gesture
- [ ] src/session/undo.cpp:208 EditStack::record
- [ ] src/session/undo.cpp:242 EditStack::set_cursor
- [ ] src/session/timeline_edit.cpp:113 TimelineSession::redo_or_undo
- [ ] src/session/timeline.h:761 undo
- [ ] src/session/project_layer.h:57 ProjectLayer::save_point_edit_version
- [ ] src/session/project_layer.h:58 ProjectLayer::note_the_save_point
- [ ] src/session/app_session.cpp:706 AppSession::make_the_state
- [ ] src/session/timeline.h:916 request_
- [ ] src/session/timeline.h:695 TimelineSession::cache_enabled
- [ ] src/session/timeline.h:918 end_pinned_
- [ ] src/session/timeline.h:932 project_
- [ ] src/session/timeline.h:923 camera_source_
- [ ] src/session/timeline_edit.cpp:796 TimelineSession::fill_project_document
- [ ] src/session/timeline_edit.cpp:834 TimelineSession::save_project
- [ ] src/session/timeline_edit.cpp:907 TimelineSession::write_motion_bytes
- [ ] src/session/timeline_edit.cpp:945 TimelineSession::model_reference
- [ ] src/session/timeline.h:819 TimelineSession::from_project
- [ ] src/session/timeline.h:939 display_frame_
- [ ] src/session/timeline_gesture.cpp:60 TimelineSession::stand_on
- [ ] src/session/timeline.cpp:1033 TimelineSession::go_to
- [ ] src/session/timeline.h:980 gesture_
- [ ] src/session/timeline.h:983 gesture_version_
- [ ] src/session/timeline.h:661 has_gesture_override
- [ ] src/session/timeline.h:655 TimelineSession::set_gesture_override
- [ ] src/session/timeline.h:658 TimelineSession::clear_gesture_override
- [ ] src/session/timeline.h:874 drop_the_gesture
- [ ] src/session/timeline.h:903 put_the_gesture
- [ ] src/session/timeline.cpp:955 TimelineSession::camera_at
- [ ] src/session/timeline.h:926 editor_camera_
- [ ] src/session/timeline.h:728 TimelineSession::set_editor_camera
- [ ] src/session/timeline.cpp:965 TimelineSession::hand_the_view_back_to_the_editor_camera
- [ ] src/session/timeline.h:737 TimelineSession::scene_camera_only
- [ ] src/session/timeline.h:927 view_attachment_
- [ ] src/session/gizmo_session.h:550 selection_
- [ ] src/session/gizmo_session_ops.cpp:1157 GizmoSession::clear_selection
- [ ] src/session/gizmo_session_ops.cpp:1163 GizmoSession::stand_on_the_model
- [ ] src/session/gizmo_session.h:426 GizmoSession::the_current_model_moved_to
- [ ] src/session/gizmo_session.cpp:803 select_morph
- [ ] src/session/gizmo_session.cpp:779 GizmoSelection::apply
- [ ] src/session/gizmo_session.h:226 GizmoSelection
- [ ] src/session/app_session.cpp:556 AppSession::current_model
- [ ] src/session/app_session_edit.cpp:448 AppSession::stand_on_the_model
- [ ] src/session/app_session_edit.cpp:460 AppSession::select_model
- [ ] src/session/project_layer.h:16 AppSelectedKey
- [ ] src/session/edit_seam.cpp:173 apply_edit_request
- [ ] src/session/edit_seam.cpp:228 apply_restore_request
- [ ] src/session/edit_seam.cpp:278 apply_morph_edit_request
- [ ] src/session/edit_seam.cpp:324 apply_camera_delete_request
- [ ] src/session/edit_seam.cpp:429 apply_takeover_request
- [ ] src/session/timeline.h:577 TimelineSession::ik_graph_for_write_back
- [ ] src/session/session_borrow.cpp:12 borrow_session_for_operator
- [ ] src/session/timeline_edit.cpp:640 TimelineSession::write_the_asked_edit
- [ ] src/session/app_session.cpp:747 begin_an_edit_gesture
- [ ] src/session/timeline.h:638 TimelineSession::note_the_edit
- [ ] src/session/timeline.h:743 camera_keyframes
- [ ] src/session/timeline.h:777 motion_end
- [ ] src/session/timeline_edit.cpp:615 true_max_key_frame
- [ ] src/session/timeline.cpp:867 scene_bone_keys
- [ ] src/session/timeline_edit.cpp:483 model_order
- [ ] src/session/timeline_edit.cpp:682 TimelineSession::follow_the_current_model

## 批 03（0 / 101）

状态：进行中：101 行里已迁 44（第二遍），余 54

_批 03：算子层与前端_

- [ ] src/session/session_rows.cpp:69 run_state
- [ ] src/session/session_rows.cpp:281 run_set_frame
- [ ] src/session/session_rows.cpp:303 run_select_bone
- [ ] src/session/session_rows.cpp:644 run_undo
- [ ] src/session/session_rows.cpp:654 run_set_preview
- [ ] src/session/session_rows.cpp
- [ ] src/session/reading_operators.cpp:23 run_timeline
- [ ] src/session/app_session.h:840 views_
- [ ] src/session/app_session.h:843 display_
- [ ] src/session/app_session.h:828 render_device_
- [ ] src/session/app_session.h:834 nav_drag_
- [ ] src/session/gizmo_session.h:551 transform_
- [ ] src/session/gizmo_session.h:553 drag_start_
- [ ] src/session/gizmo_session.h:565 drag_spec_
- [ ] src/session/gizmo_session.h:564 gesture_group_
- [ ] src/session/gizmo_session.h:541 site_
- [ ] src/session/gizmo_session.h:539 request_
- [ ] src/session/gizmo_session.h:549 evaluated_frame_
- [ ] src/session/gizmo_session.h:543 the_operator_session_
- [ ] src/session/app_session.cpp:549 AppSession::begin
- [ ] src/session/gizmo_run.cpp
_与会话层账本的分工_

- [ ] src/operators/interaction_context.h:237 ReadingContext
- [ ] src/operators/interaction_context.h:257 InteractionContext
- [ ] src/operators/interaction_context.h:220 Session::note_what_this_call_did
- [ ] src/operators/interaction_context.h:227 Session::begin_an_edit_gesture / :228 end_an_edit_gesture
- [ ] src/operators/interaction_context.h:166 EditJournal / :153 EditDelta
- [ ] src/operators/interaction_context.h:207 ViewportSite
- [ ] src/operators/interaction_context.h:11 BoneSelection
- [ ] src/operators/registry.h:307 set_reads / :310 set_does
- [ ] src/operators/registry.h:301 rules_of_the_call / :302 rules_of_the_context
- [ ] src/operators/registry.h:253 SessionAccess::borrow_interaction_context
- [ ] src/operators/registry.h:410 OperatorDoor::call / :453
- [ ] src/operators/registry.cpp:645 run_the_call
- [ ] src/operators/registry.cpp:82 context_copy_at_frame / :88 context_copy_with_selection
- [ ] src/operators/registry.h:89 AnswerShape / :118 OperatorAnswer
- [ ] src/operators/registry.h:227 OperatorResult
- [ ] src/operators/registry.cpp:639 say_the_call
- [ ] src/session/session_decls.h:54 answer_shape
- [ ] src/session/session_operator_list.cpp:51 session_operators
- [ ] src/session/session_borrow.cpp:26 SessionBorrow::borrow
- [ ] 见 inputs-session.md：src/session/session_borrow.cpp:12 borrow_session_for_operator
- [ ] src/session/session_borrow.h:19 SessionBorrow
- [ ] src/session/session_rows.cpp:35 the_session（物理上在 src/session，本行只记下转那一条路）
- [ ] src/session/reading_operators.cpp:19 the_session_read（物理上在 src/session，本行只记下转那一条路）
- [ ] src/session/session_action_door_internal.h:15 SessionLibraryDoor
- [ ] src/gui/session_executor.h:49 WindowSessionAccess / :53 borrow_interaction_context
- [ ] src/gui/session_executor.cpp:486 WindowSessionAccess::borrow_interaction_context
- [ ] src/gui/session_executor.cpp:329 run_the_operator_call
- [ ] src/gui/session_executor.cpp:270 run_the_script_row
- [ ] src/gui/session_executor.cpp:387 the_row_is_checked / :413 the_row_can_act
- [ ] src/gui/session_executor.cpp:227 run_the_operator_row / :462 run_menu_action
- [ ] src/gui/interface_reading_operators.cpp:34 the_session_of
- [ ] src/gui/interface_reading_operators.cpp:39 the_session_this_call_reads
- [ ] src/gui/interface_reading_operators.cpp:570 the_display_switches_answer / :578 the_panel_switches_answer / :598 the_playback_answer
- [ ] src/gui/interface_reading_operators.cpp:65 the_reading_answer
- [ ] src/gui/interface_reading_operators.cpp:515 the_time_view
- [ ] src/gui/the_catch_up_seam.cpp:96 refresh_the_widgets
- [ ] src/gui/the_catch_up_seam.cpp:37 attach_the_time_view / :52 the_playback_running / :58 the_export_job_is_running
- [ ] src/gui/shell.cpp:517 retranslate_ui / :621 build_menus
- [ ] src/gui/shell.cpp:288 console line-entered / :409 language button / :447 cancel button
- [ ] src/gui/shell.cpp:314 set_frame_move_callback / :317
- [ ] src/gui/shell.cpp:323 set_key_callback / :326
- [ ] src/gui/shell.cpp:342 set_cell_clicked / :348 set_delete_pressed
- [ ] src/gui/shell.cpp:365 set_row_clicked / :369
- [ ] src/gui/shell.cpp:372 the_row_menu provider / :378 the_row_menu item
- [ ] src/gui/shell.cpp:613 console toggle / :617
- [ ] src/gui/shell.cpp:660 run_the_session_operator
- [ ] src/gui/shell.cpp:692 close_the_window_now
- [ ] src/gui/shell.cpp:206 land_the_refusal / :216 note_what_this_call_did
- [ ] src/gui/interface_action_operators.cpp:48 run_the_close_window / :186 run_the_help / :198 run_a_console_scrap
- [ ] src/gui/interface_action_operators.cpp:102 a_gesture_is_in_the_way
- [ ] src/gui/interface_input_operators.cpp:262 run_the_window_key
- [ ] src/gui/interface_input_operators.cpp:389 run_the_structure_row / :516 run_the_time_cell / :554 run_the_time_key / :585 run_the_time_frame / :689 run_the_properties_field
- [ ] src/gui/structure_menu.cpp:92 run_the_row_menu_item / :123 run_the_structure_menu
- [ ] src/gui/interface_viewport_input_operators.cpp:305 run_the_view_mouse
- [ ] src/gui/interface_viewport_input_operators.cpp:346 run_the_gizmo_mouse
- [ ] src/gui/interface_viewport_input_operators.cpp:410 run_the_viewport_key
- [ ] src/gui/shell.cpp:933 the_viewport_pixels_moved
- [ ] src/gui/interface_input_operators.cpp:346 run_the_window_focus / :480 run_the_structure_display / :606 run_the_time_display / :649 run_the_divider
- [ ] src/cli/session_host.cpp:598 run_the_host
- [ ] src/cli/temporary_session.cpp:41 run_a_script_in_a_temporary_session
- [ ] src/cli/embedded_python_module.cpp:351 py_invoke_operator
- [ ] src/cli/embedded_python_module.cpp:278 make_result_dict
- [ ] src/control/host.cpp:33 borrow_a_ticket / :37 SessionHost::call
- [ ] src/control/host.cpp:17 SessionHost::SessionHost
- [ ] src/control/host_session_access.cpp:5 HostSessionAccess::borrow_interaction_context
- [ ] src/control/control_port.cpp:95 use_the_session / :97 use_the_session_access / :109 session_for_cancel
- [ ] src/control/control_port_dispatch.cpp:178 run_the_code_request
- [ ] src/control/control_port_dispatch.cpp:59 clear_the_running_one_and_the_queue
- [ ] src/python_scripts/close_window.py:11 invoke_operator
- [ ] src/python_scripts/save_project.py:5 invoke_operator
- [ ] src/python_scripts/gizmo_probe.py:11 select_bone / :12 pixel_of / :13 gizmo_mouse
- [ ] src/python_scripts/gizmo_window.py:11 select_bone / :13 gizmo_mouse / :17 flush
- [ ] src/python_scripts/timeline_probe.py:12 set_frame / :15 play_pause / :16 play
- [ ] mcp/mmdm-mcp.py:355 run
- [ ] tools/door.py:19 door_codes / :28 door_lines / :35 wait_for_the_export
- [ ] tools/check_portable_host.py:96 ask_one / :100 STATE_CODE / :485 set_frame 与 state
- [ ] tools/per_command_baseline.py:78 select_bone
- [ ] tools/saba_harness/fidelity.py:84 set_frame 与 dump_bones
- [ ] tools/check_portable_window.py:199 trigger_action / :203 set_frame
- [ ] src/gui/shell.cpp:281 OperatorDoor::instance().listen(*this)

## 批 04（0 / 43）

状态：已 resolved（派生存储与作用域收尾）

_批 04：派生键与作用域收尾_

- [ ] src/session/timeline.h:936 frame_cache_
- [ ] src/session/timeline.h:937 frames_
- [ ] src/session/timeline.h:947 cache_
- [ ] src/session/session_cache.h:31 SessionCache
- [ ] src/session/session_cache.h:75 the_state_still_answers
- [ ] src/session/app_state.h:80 AppStateStamp
- [ ] src/session/app_session.cpp:606 the_state_stamp
- [ ] src/session/app_session_rows.cpp:12 the_row_model_slot
- [ ] src/session/row_model.cpp:454 build_row_model
- [ ] src/session/timeline.h:935 evaluator_
- [ ] src/session/timeline.h:977 resident_edit_version_
- [ ] src/session/timeline_world.cpp:350 same_frame_conditions
- [ ] src/session/timeline_frame_cache.cpp:14 the_frame_cache_beat_key
- [ ] src/session/timeline_digest.cpp:412 edit_digest_key
- [ ] src/session/edit_seam.cpp:139 product_evidence_key
- [ ] src/session/timeline.cpp:976 camera_matrix_sha256
- [ ] src/session/timeline_digest.cpp:447 ik_graph_sha256
- [ ] src/session/timeline_digest.cpp:534 frame_identity
- [ ] src/session/timeline.h:922 assets_
- [ ] src/session/timeline.h:930 carrier_
- [ ] src/session/project_layer.cpp:19 note_the_generation_moved
- [ ] src/session/timeline.h:541 session_sequence_
- [ ] src/session/gizmo_session.h:582 gesture_assembly_
- [ ] src/session/app_session_view.cpp:111 assemble_the_scene
- [ ] src/session/viewport_scene.h:272 ViewportAssembly
- [ ] src/session/app_session_view.cpp:73 the_picture_request
- [ ] src/session/timeline.h:623 frame_state
_与会话层账本的分工_

- [ ] src/operators/interaction_context.h:232 Session::note_the_scope_closed
- [ ] src/operators/interaction_context.h:225 Session::session_generation
- [ ] src/operators/interaction_context.h:192 DigestSources
- [ ] src/operators/registry.h:387 OperatorScopeReport
- [ ] src/operators/registry.cpp:599 open_the_scope
- [ ] src/operators/registry.cpp:689 / :709 OperatorDoor::call
- [ ] src/operators/registry.cpp:707 the_scope_.session_written
- [ ] src/operators/registry.h:444 the_scope_of_this_call
- [ ] src/gui/the_catch_up_seam.cpp:86 note_the_scope_closed
- [ ] src/gui/shell.h:165 writing_calls_since_the_refresh / :174 the_widget_refreshes
- [ ] src/gui/time_view.h:168 attach_session(rows, rows_version, ..., generation)
- [ ] src/gui/time_view.cpp:592 set_rows(rows, state.changes, ...)
- [ ] src/gui/structure_view.cpp:374 the_state_.state()->changes != state->changes
- [ ] src/gui/shell.cpp:1084 the_window_title / :1091 the_title_follows_the_save_point
- [ ] src/gui/shell.cpp:1071 write_the_session_status_line
- [ ] src/control/resident_beat.cpp:40 session_.session_generation() != the_generation_

## 批 05（0 / 29）

状态：已 resolved（世界成为资源）

_批 05：世界成为资源_

- [ ] src/session/timeline.h:933 owned_stepper_
- [ ] src/session/timeline.h:934 world_profile_
- [ ] src/session/timeline.h:951 world_policy_
- [ ] src/session/timeline.h:940 world_frame_
- [ ] src/session/timeline.h:941 world_results_stale_
- [ ] src/session/timeline.h:944 the_channel_is_behind_the_picture_
- [ ] src/session/timeline.h:629 wanted_world_inputs_digest
- [ ] src/session/timeline.h:630 advance_world_policy
- [ ] src/session/timeline.h:837 seek_world
- [ ] src/session/timeline.h:840 put_the_world_back
- [ ] src/session/timeline.h:842 apply_world_snapshots
- [ ] src/session/timeline.h:847 note_the_replayed_frame
- [ ] src/session/timeline.h:872 apply_seed_preroll
- [ ] src/session/timeline.h:963 world_from_a_snapshot_
- [ ] src/session/timeline.h:649 TimelineSession::switch_preview
- [ ] src/session/timeline.h:650 TimelineSession::reset_physics
- [ ] src/session/timeline.h:626 world_frame()
- [ ] src/session/timeline.h:960 the_edit_being_refreshed_
- [ ] src/session/timeline.h:986 scratch_
- [ ] src/session/timeline_world.cpp:33 world_start_point_for
- [ ] src/session/timeline.h:692 standing_of
_与会话层账本的分工_

- [ ] src/operators/interaction_context.h:230 Session::note_the_camera_track_edit
- [ ] src/operators/registry.h:449 the_one_of_this_call_is_taken / :450 note_the_one_of_this_call_is_taken
- [ ] src/control/resident_beat.cpp:49 session_.resident_world_beat()
- [ ] src/control/resident_beat.cpp:51 session_.the_picture_is_the_one_in_hand(site)
- [ ] src/control/resident_beat.cpp:73 session_.assemble_the_view(site)
- [ ] src/gui/shell.cpp:975 the_window_already_holds
- [ ] src/gui/interface_reading_operators.cpp:394 the_pair_is_the_assemblys / AppAppearance::is_the_session_version
- [ ] src/gui/window_script.cpp:145 print_viewport_evidence 的 scene_frame

## 批 07（0 / 48）

状态：进行中（票 07 正在把这 91 行换成 writes）

_批 07：按算子组改成 writes_

- [ ] src/session/session_decls.h
- [ ] src/session/session_decls.cpp:44-152
- [ ] src/session/session_decls.cpp:292-329
- [ ] src/session/session_decls.cpp:156-288
- [ ] src/session/session_decls.cpp:396-547
- [ ] src/session/session_decls.cpp:333-390
- [ ] src/session/session_decls.cpp:567
- [ ] src/session/session_decls.cpp:605
- [ ] src/session/session_decls.cpp:594
- [ ] src/session/session_decls.cpp:551
- [ ] src/session/session_decls.cpp:581
_与会话层账本的分工_

- [ ] src/operators/registry.h:283 OperatorDeclaration
- [ ] src/operators/registry.h:314 readonly()
- [ ] src/operators/registry.h:374 OperatorCallEvent / :377 bool readonly
- [ ] src/session/session_decls.h:47 readonly
- [ ] src/session/session_decls.h:37 SessionDeclImpl::run(ReadingContext&, ...)
- [ ] src/session/session_decls.cpp:43 table
- [ ] src/session/session_decls.cpp:44 / :61 / :74 / :84 / :95 / :123 / :134（state / evidence / appearance / model_usage / digest / ik_graph / controller_value）
- [ ] src/session/session_decls.cpp:156 / :217 / :223 / :247 / :260 / :276 / :284（new_project / add_model / move_model / open_motion / open_camera / open_project / save_project）
- [ ] src/session/session_decls.cpp:380 / :396 / :411 / :452 / :477 / :494 / :521 / :430（delete_model / edit_pose / edit_morph / edit_camera / keypose / set_controller_value / set_key_curve / camera_set_key）
- [ ] src/session/session_decls.cpp:333 / :341 / :353 / :371 / :728 / :750 / :781（set_frame / select_bone / pick / select_model / select_row / select_key / step_frame）
- [ ] src/session/session_decls.cpp:567 set_preview
- [ ] src/session/session_decls.cpp:581 set_render_device
- [ ] src/session/session_decls.cpp:594 reset_physics
- [ ] src/session/session_decls.cpp:605 switch_physics
- [ ] src/session/session_decls.cpp:622 move_view
- [ ] src/session/session_decls.cpp:656 attach_view
- [ ] src/session/session_decls.cpp:676 switch_panel
- [ ] src/session/session_decls.cpp:694 render_display
- [ ] src/session/session_decls.cpp:551 / :559 / :805（undo / redo / discard_candidate_pose）
- [ ] src/session/session_decls.cpp:164 / :182 / :202（build_ik_graph / build_controllers / collapse_controllers）
- [ ] src/session/session_decls.cpp:292 / :303 / :313（export_baked_vmd / export_camera / dump_bones）
- [ ] src/session/session_decls.cpp:794 cancel_export
- [ ] src/session/session_operator_list.cpp:30 make_the_row_operator
- [ ] src/session/session_operator_list.cpp:17 invoke_the_session_row
- [ ] src/session/session_operator_list.cpp:21 the_session_row_context_rule
- [ ] src/registration/registration.cpp:17 check_the_installed_declaration / :80 operator_modules（物理上在 src/registration，算子装配）
- [ ] src/gui/interface_reading_operators.cpp:773 make_the_reading / :784 make_the_writing_reading
- [ ] src/gui/interface_reading_operators.cpp:608 the_display_switches / :619 the_panel_switches / :630 the_playback
- [ ] src/gui/interface_layer_operators.cpp:329 make_a_window_operator / :338 make_a_window_reading
- [ ] src/cli/api_json.cpp:103 readonly
- [ ] tools/api_doc.py:387 readonly_cell
- [ ] src/gui/interface_reading_operators.cpp:94 the_bone_pixel（pixel_of）的声明
- [ ] src/gui/interface_reading_operators.cpp:845 make_the_writing_reading(kFlushOperatorName, ...)
- [ ] src/gui/interface_reading_operators.cpp:860 make_the_reading(kRefreshWidgetsOperatorName, ...)
- [ ] src/gui/interface_layer_operators.cpp:375 make_the_windows_own_operator（window / screenshot / set_language）
- [ ] src/gui/interface_input_operators.cpp:779 view_mouse / :803 gizmo_mouse / :822 viewport_key / :834 trigger_action / :848 structure_row / :870 structure_menu / :923 properties_field / :948 window_key / :981 time_cell / :1001 time_key / :1016 time_frame
- [ ] src/cli/interface_layer_operators.cpp:5 interface_layer_operators

## 批 08（0 / 32）

状态：已 resolved（实时预览拍化）；本批剩下的行多是已删除的名字，勾选时按代码核一遍

_批 08：实时预览拍化_

- [ ] src/session/timeline.h:667 TimelineSession::beat_the_gesture
- [ ] src/session/timeline.h:660 TimelineSession::republish_the_frame
- [ ] src/session/timeline.h:622 TimelineSession::advance
- [ ] src/session/app_session_view.cpp:59 AppSession::resident_world_beat
- [ ] src/session/app_session_view.cpp:291 AppSession::the_playback_walks_a_beat
- [ ] src/session/project_layer.h:66 playing
- [ ] src/session/gizmo_session.h:376 GizmoSession::set_the_playback_runs
- [ ] src/session/gizmo_session_ops.cpp:673 GizmoSession::hold_the_candidate_pose
- [ ] src/session/timeline_world.cpp:381 TimelineSession::continue_the_world_one_beat
_与会话层账本的分工_

- [ ] src/control/resident_beat.h:44 ResidentBeat / :17 kBeatOperatorName / :20 kTheBeatSurface
- [ ] src/control/resident_beat.cpp:38 the_beat_arrived
- [ ] src/control/resident_beat.cpp:62 open_the_playback_call
- [ ] src/control/resident_beat.cpp:72 hand_the_picture_over
- [ ] src/control/resident_beat.cpp:84 advance_the_schedule
- [ ] src/control/host.h:21 HostView / :33 take_the_batch / :35 the_beat_was_skipped
- [ ] src/control/host.h:70 the_beat_arrived / :72 use_the_beat_clock
- [ ] src/gui/window_beat_clock.cpp:6 WindowBeatClock
- [ ] src/gui/interface_action_operators.cpp:159 run_the_beat
- [ ] src/gui/interface_action_operators.cpp:58 the_playback_walks_a_beat
- [ ] src/gui/interface_action_operators.cpp:65 run_the_play
- [ ] src/gui/interface_action_operators.cpp:122 run_the_play_pause
- [ ] src/gui/interface_reading_operators.cpp:377 the_catch_up（flush）
- [ ] src/gui/interface_reading_operators.cpp:795 pump_the_beat_once
- [ ] src/gui/the_catch_up_seam.cpp:152 pump_the_beat / :162 kick_the_beat
- [ ] src/gui/the_catch_up_seam.cpp:167 take_the_batch / :182 the_beat_was_skipped
- [ ] src/gui/shell.cpp:496 host_.attach_the_view(this) / :497 use_the_beat_clock
- [ ] src/gui/shell.h:159 kick_the_beat / :161 pump_the_beat
- [ ] mcp/mmdm-mcp.py:363 shot_code
- [ ] tools/check_portable_window.py:208 flush
- [ ] src/python_scripts/gizmo_window.py:17 / :20 / :23 flush
- [ ] src/python_scripts/timeline_probe.py:16 play(ticks=2)
- [ ] src/gui/the_catch_up_seam.cpp:64 note_the_call

## 批 09（0 / 25）

状态：进行中（票 09）

_批 09：渲染帧与诊断_

- [ ] src/session/timeline.h:617 named_frame_digest
- [ ] src/session/timeline_digest.cpp:643 TimelineSession::digest_frame
- [ ] src/session/timeline_digest.cpp:564 TimelineSession::pose_watermark
- [ ] src/session/timeline.h:718 TimelineSession::skin_for_render
- [ ] src/session/timeline.h:919 meta_
- [ ] src/session/timeline.h:938 log_
- [ ] src/session/timeline.h:952 evaluations_
- [ ] src/session/timeline.h:961 replayed_after_snapshot_
- [ ] src/session/timeline.h:968 last_error_
- [ ] src/session/timeline.h:601 ik_half
- [ ] src/session/timeline.h:714 physics_report
- [ ] src/session/timeline.h:700 cache_hits
- [ ] src/session/timeline_frame_cache.cpp:95 count_the_models_the_cache_invalidated
- [ ] src/session/phase_ledger.cpp
- [ ] src/session/content_digest.cpp
- [ ] src/session/session_state.cpp
- [ ] src/session/timeline.h:696 cache_size
_与会话层账本的分工_

- [ ] src/operators/registry.cpp:718 the_call.elapsed_ms
- [ ] src/render/render_frame_session_operator.cpp:29 make_render_frame_session_operator（物理上在 src/render）
- [ ] src/gui/interface_reading_operators.cpp:831 the_upload_ledger（viewport_ledger）
- [ ] src/gui/interface_reading_operators.cpp:76 the_beat_cells_json
- [ ] src/gui/interface_reading_operators.cpp:196 the_empty_ledger_is_not_green / :398 the_pair_is_the_assemblys
- [ ] src/gui/window_script.cpp:331 physical.pose_sha256
- [ ] src/gui/screenshot.cpp:capture_a_shot（经 MainWindow::capture_a_shot）
- [ ] src/gui/interface_reading_operators.cpp:96 the_bone_pixel 里的 session.gizmo().project_bone_pixel

## 批 10（0 / 18）

状态：未开工（等票 07 与 09）

_批 10：删旧路_

- [ ] src/session/app_session.cpp:775 AppSession::note_the_scope_closed
- [ ] src/session/app_session_edit.cpp:219 AppSession::reevaluate_at_the_live_frame
- [ ] src/session/app_session_edit.cpp:244 AppSession::refresh_after_edit
- [ ] src/session/timeline.h:694 TimelineSession::the_world_and_the_cursor_text
- [ ] src/session/timeline.h:624 set_named_frame_checks
- [ ] src/session/timeline.h:970 the_load_is_finished_
- [ ] src/session/timeline.h:948 inject_world_input_mode_
- [ ] src/session/app_session_view.cpp:106 hand_the_batch_in
- [ ] src/session/app_session_view.cpp:95 the_picture_is_the_one_in_hand
- [ ] src/session/app_session_view.cpp:159 assemble_the_view
_与会话层账本的分工_

- [ ] src/session/session_decls.cpp:53 log（kCountFaceNote，SessionDeclKind::Count）
- [ ] src/gui/the_catch_up_seam.cpp:66 if (the_call.name == kFlushOperatorName) return
- [ ] src/gui/the_catch_up_seam.cpp:79 if (the_call.name == kBeatOperatorName) return
- [ ] src/gui/shell.h:329 the_catch_up_is_running / :331 writing_calls_since_the_refresh
- [ ] src/gui/interface_reading_operators.cpp:56 kFlushOperatorName = "flush"
- [ ] src/gui/session_executor.cpp:370 the write-back 六格 / :353 carried evidence 九格
- [ ] src/gui/shell.cpp:1122 show_help_payload 里的 help_display 账
- [ ] src/control/host.cpp:44 the_beat_arrived / :48 beat_hand_overs / :50 beat_count / :52 schedule_lag_ms
