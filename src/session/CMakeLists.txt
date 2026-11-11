file(GLOB MMDM_SESSION_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_session STATIC ${MMDM_SESSION_SOURCES})

mmdm_apply_common_settings(mmdm_session)

target_include_directories(mmdm_session PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_session PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

target_compile_definitions(mmdm_session PRIVATE MMDM_SESSION_LIBRARY)

# 票 03 起还链 mmdm_cpu_render：这一跑用哪个渲染器落下去之前要问"这一版兑现得了吗 / 它此刻起得来吗"，
# 那件事的唯一答复是渲染器表（cpu_render/renderer_registry.h）。会话问的是名字，不是像素；那边是叶子。
target_link_libraries(mmdm_session PUBLIC mmdm_operators mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report
  mmdm_bake mmdm_cpu_render)

mmdm_register_module(session)

#  会话里还没搬走的发起人（折叠复演、键姿态）叫的是算子层那四条写回缝：它们上移之前，
#  会走到那四条的器械要连算子层一起链。
set(MMDM_SESSION_HARNESS_LIBS mmdm_session mmdm_operator_implementations)

#  器械：驱动会话自己的那一拍，把「这一拍跑了什么」自报成机读行（判据是
#  tests/test_176_the_same_frame_beat.py）。它不进包，也不进任何一档的产品面。
add_executable(same_frame_beat_test "${CMAKE_SOURCE_DIR}/tests/test_176_the_same_frame_beat.cpp")
mmdm_apply_common_settings(same_frame_beat_test)
target_link_libraries(same_frame_beat_test PRIVATE ${MMDM_SESSION_HARNESS_LIBS})

#  器械：同一份会话走三种"这一拍"，把「这一拍重建了什么、蒙了几个顶点、交出去的是哪一批」自报成
#  机读行（判据是 tests/test_265_the_beat_keeps_its_state.py）。它不进包，也不进任何一档的产品面。
add_executable(beat_keeps_its_state_test "${CMAKE_SOURCE_DIR}/tests/test_265_the_beat_keeps_its_state.cpp")
mmdm_apply_common_settings(beat_keeps_its_state_test)
target_link_libraries(beat_keeps_its_state_test PRIVATE ${MMDM_SESSION_HARNESS_LIBS})

#  器械：两条预览各走一遍"同一帧上编辑一根宿主骨"，把这一次世界重建的理由与 rewinds 自报成机读行
#  （判据是 tests/test_351_the_same_frame_rerun_belongs_to_export.py）。它不进包，也不进任何一档的产品面。
add_executable(same_frame_rerun_test "${CMAKE_SOURCE_DIR}/tests/test_351_the_same_frame_rerun_belongs_to_export.cpp")
mmdm_apply_common_settings(same_frame_rerun_test)
target_link_libraries(same_frame_rerun_test PRIVATE ${MMDM_SESSION_HARNESS_LIBS})

#  器械：把两份输入底下那个不可变 32 叉向量按边界尺寸走一遍，自报每一份的内容、身份，以及一次写重算了
#  几个元素的字节（判据是 tests/test_408_the_persistent_vector_keeps_its_paths.py）。它不进包。
#  器械：把一条骨键的写门当成函数走一遍（同一份旧值同一笔编辑造出同一份新值、旧值一个字节不变、同帧多条
#  记录写一条留规范序、拒绝文本逐字不变），自报成机读行（判据是 tests/test_410_*.py）。它不进包。
add_executable(bone_key_door_test "${CMAKE_SOURCE_DIR}/tests/test_410_the_bone_key_door_is_a_function.cpp")
mmdm_apply_common_settings(bone_key_door_test)
target_link_libraries(bone_key_door_test PRIVATE mmdm_session)

add_executable(persistent_vector_paths_test "${CMAKE_SOURCE_DIR}/tests/test_408_the_persistent_vector_keeps_its_paths.cpp")
mmdm_apply_common_settings(persistent_vector_paths_test)
target_link_libraries(persistent_vector_paths_test PRIVATE mmdm_session)

#  器械：把产品的求值器按帧走一遍（两个模型、每帧每模型都 FK 与蒙皮），把交出去的字节写成盘上的产物，
#  并自报这一趟的线程、轮次、逐模型计数与警告序列（判据是 tests/test_311..313）。它不进包。
add_executable(model_arms_test "${CMAKE_SOURCE_DIR}/tests/test_311_the_model_arms_hand_over_the_same_bytes.cpp")
mmdm_apply_common_settings(model_arms_test)
target_link_libraries(model_arms_test PRIVATE mmdm_eval)

#  器械：把游标在相邻两帧之间来回擦，并在同一帧上换一次选择、握一份候选，自报每一步的视图身份、视图那把
#  帧键、画面键与命中、失准、失效计数（判据是 tests/test_418_the_frame_keys_follow_the_view.py）。它不进包。
add_executable(frame_keys_follow_the_view_test
               "${CMAKE_SOURCE_DIR}/tests/test_418_the_frame_keys_follow_the_view.cpp")
mmdm_apply_common_settings(frame_keys_follow_the_view_test)
target_link_libraries(frame_keys_follow_the_view_test PRIVATE ${MMDM_SESSION_HARNESS_LIBS})
