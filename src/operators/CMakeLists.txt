add_library(mmdm_operators STATIC
  registry.cpp
  version_operator.cpp
  physics_selftest_operator.cpp
  # 摘要算子：它的作用域取值表（content_digest.cpp）与它自己（content_digest_operator.cpp）
  # 都住在这里 —— cli 的会话命令声明表与 gui 的实现读的是同一份符号（见 content_digest.h）。
  content_digest.cpp
  content_digest_operator.cpp
)

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_operators PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

# physics_selftest 现在会解析 --profile（常量与 profile 不一致时点名拒绝）：那一份解析器
# （resolve_physics_profile）住在 mmdm_physics，所以这一条边是必需的。它不引入环：
# mmdm_physics -> {mmdm_core, mmdm_io, bullet276}，没有一条指回 mmdm_operators。
target_link_libraries(mmdm_operators PUBLIC bullet276 mmdm_core mmdm_physics)

add_executable(motion_edit_invoke_identity_test "${CMAKE_SOURCE_DIR}/tests/test_32_invoke_identity.cpp")
mmdm_apply_common_settings(motion_edit_invoke_identity_test)
set(MMDM_T32_IDENTITY_LIBS mmdm_operators mmdm_eval)
target_link_libraries(motion_edit_invoke_identity_test PRIVATE ${MMDM_T32_IDENTITY_LIBS})
if(MSVC)
  foreach(lib IN LISTS MMDM_T32_IDENTITY_LIBS)
    target_link_options(motion_edit_invoke_identity_test PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

# 为什么不是加一个 *_test.exe：tests/run_all.py 的 SOURCE_DIR_OWNERS 要求每个
# build/*.exe 都在那张表里登记，而 ik_takeover_probe 住在已经登记过的
# mmdm.exe 的构建图里 —— 不新增二进制、也就不必改那份登记表。
