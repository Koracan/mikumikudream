file(GLOB MMDM_HOST_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_host_next STATIC ${MMDM_HOST_NEXT_SOURCES})

mmdm_apply_common_settings(mmdm_host_next)

target_include_directories(mmdm_host_next PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_host_next PUBLIC
  mmdm_operators_next
  mmdm_session_next
)

#   影子树跑一次的器械：一支 exe 链新层这三个目标。它写在这一层的 CMakeLists 里，因为顶层最后才加进来这一层
#   ——写在下面那两层时 mmdm_host_next 还不是一个 target。它不是一条层边：没有任何层链这支 exe。
add_executable(shadow_tree_runs
  "${CMAKE_SOURCE_DIR}/tests/the_shadow_tree_runs.cpp"
  "${CMAKE_SOURCE_DIR}/tests/the_gizmo_probe.cpp"
  "${CMAKE_SOURCE_DIR}/tests/the_graphs_probe.cpp"
  "${CMAKE_SOURCE_DIR}/tests/the_gesture_writes_probe.cpp"
  "${CMAKE_SOURCE_DIR}/tests/the_edit_writes_probe.cpp"
)
mmdm_apply_common_settings(shadow_tree_runs)
target_link_libraries(shadow_tree_runs PRIVATE
  mmdm_host_next
  mmdm_operators_next
  mmdm_session_next
)
